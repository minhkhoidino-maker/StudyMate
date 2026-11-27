import { Trash2, Upload } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import {
  useCreateSlot,
  useDeleteSlot,
  useFreeSlots,
  useReplaceWeeklySlots,
  type FreeSlot,
} from '../../api/hooks/planner'
import { useCourses, type Course } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { DateInput } from '../../components/ui/DateInput'
import { Field } from '../../components/ui/Field'
import { Segmented, Select } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { TimeInput24 } from '../../components/ui/TimeInput'
import {
  addDays,
  formatTime,
  formatTimeRange,
  fromMinutes,
  isoDate,
  shortDate,
  startOfWeek,
  toMinutes,
  useTimeFormat,
} from '../../lib/dates'
import { markPlanChanged } from '../../lib/replan'

type Kind = 'class' | 'busy'
type Paint = Kind | 'erase'
type Cell = { kind: Kind; course_id: number | null; label: string | null } | null
const START = 6 * 60
const END = 24 * 60
const STEP = 30 // grid cell = 30 minutes (slots < 30 min are ignored by the planner)
const ROWS = (END - START) / STEP

/** Grid of cells: grid[weekday][row]. null represents free time. */
type Grid = Cell[][]

function sameCell(a: Cell, b: Cell): boolean {
  return (
    (a?.kind ?? 'free') === (b?.kind ?? 'free') &&
    (a?.course_id ?? null) === (b?.course_id ?? null) &&
    (a?.label ?? null) === (b?.label ?? null)
  )
}

function toGrid(slots: FreeSlot[]): Grid {
  const grid: Grid = Array.from({ length: 7 }, () => Array<Cell>(ROWS).fill(null))
  // only populate class and busy; unpainted (null) is treated as free time
  const order: Kind[] = ['busy', 'class']
  for (const kind of order) {
    for (const s of slots) {
      if (s.weekday == null || s.kind !== kind) continue
      const cell: Cell = {
        kind,
        course_id: kind === 'class' ? (s.course_id ?? null) : null,
        label: s.label ?? null,
      }
      for (
        let m = Math.max(toMinutes(s.start), START);
        m < Math.min(toMinutes(s.end), END);
        m += STEP
      ) {
        grid[s.weekday][Math.floor((m - START) / STEP)] = cell
      }
    }
  }
  return grid
}

function fromGrid(grid: Grid): Model<'FreeSlotCreate'>[] {
  const out: Model<'FreeSlotCreate'>[] = []
  grid.forEach((rows, weekday) => {
    let row = 0
    while (row < ROWS) {
      const cell = rows[row]
      const first = row
      while (row < ROWS && sameCell(rows[row], cell)) row++
      out.push({
        kind: cell?.kind ?? 'free',
        weekday,
        on_date: null,
        start: fromMinutes(START + first * STEP),
        end: fromMinutes(Math.min(START + row * STEP, 23 * 60 + 59)),
        course_id: cell?.kind === 'class' ? cell.course_id : null,
        label: cell ? cell.label : null,
      })
    }
  })
  return out
}

function slotDisplayText(
  cell: { kind: Kind; course_id?: number | null; label?: string | null },
  courses: Course[],
  fallback: string,
): string {
  if (cell.kind === 'class') {
    const course =
      cell.course_id != null ? courses.find((c) => c.id === cell.course_id) : undefined
    const parts = [course?.code ?? course?.name, cell.label].filter(Boolean)
    return parts.length > 0 ? parts.join(' · ') : fallback
  }
  return cell.label || fallback
}

/** Paint weekly class/busy time, add one-off exceptions, import a timetable (SCH-03, SCH-13). */
export function FreeTimeEditor() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const slots = useFreeSlots()
  const { data: courses = [] } = useCourses()
  const replace = useReplaceWeeklySlots()
  const [grid, setGrid] = useState<Grid | null>(null)
  const [paint, setPaint] = useState<Paint>('busy')
  const [paintCourseId, setPaintCourseId] = useState<number | null>(null)
  const [paintLabel, setPaintLabel] = useState('')
  const [dirty, setDirty] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const painting = useRef(false)

  const activeCourses = courses.filter((c) => !c.archived)

  useEffect(() => {
    if (slots.data && !dirty) setGrid(toGrid(slots.data))
  }, [slots.data, dirty])

  useEffect(() => {
    const stop = () => (painting.current = false)
    window.addEventListener('pointerup', stop)
    return () => window.removeEventListener('pointerup', stop)
  }, [])

  function apply(day: number, row: number) {
    setGrid((prev) => {
      if (!prev) return prev
      const next = prev.map((r) => [...r])
      if (paint === 'erase') {
        next[day][row] = null
      } else {
        next[day][row] = {
          kind: paint,
          course_id: paint === 'class' ? paintCourseId : null,
          label: paintLabel.trim() || null,
        }
      }
      return next
    })
    setDirty(true)
  }

  async function save() {
    if (!grid) return
    setMessage(null)
    try {
      await replace.mutateAsync(fromGrid(grid))
      setDirty(false)
      markPlanChanged()
      setMessage({ ok: true, text: t('freeTime.saved') })
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : t('common.error') })
    }
  }

  if (slots.isLoading || !grid) return <Loading />
  if (slots.isError) return <ErrorState onRetry={() => void slots.refetch()} />

  const monday = startOfWeek(new Date())

  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="weekly-h" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="weekly-h" className="text-lg font-semibold">
            {t('freeTime.weekly')}
          </h2>
          <Segmented<Paint>
            label={t('freeTime.paintWith')}
            value={paint}
            onChange={(next) => {
              setPaint(next)
              setPaintLabel('')
            }}
            options={[
              { value: 'busy', label: t('freeTime.kinds.busy') },
              { value: 'class', label: t('freeTime.kinds.class') },
              { value: 'erase', label: t('freeTime.erase') },
            ]}
          />
        </div>
        {paint !== 'erase' && (
          <div className="flex flex-wrap items-end gap-3 rounded-md bg-surface-2 p-3">
            {paint === 'class' && (
              <Select
                label={t('freeTime.course')}
                value={paintCourseId ?? ''}
                onChange={(e) =>
                  setPaintCourseId(e.target.value ? Number(e.target.value) : null)
                }
              >
                <option value="">{t('freeTime.courseGeneric')}</option>
                {activeCourses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.name}
                  </option>
                ))}
              </Select>
            )}
            <Field
              label={t('freeTime.label')}
              placeholder={
                paint === 'class'
                  ? t('freeTime.classLabelPlaceholder')
                  : t('freeTime.busyLabelPlaceholder')
              }
              maxLength={120}
              value={paintLabel}
              onChange={(e) => setPaintLabel(e.target.value)}
              className="min-w-52 flex-1"
            />
          </div>
        )}
        <p className="text-sm text-muted">{t('freeTime.help')}</p>
        <div className="overflow-x-auto">
          <div
            className="grid min-w-[36rem] touch-none select-none gap-x-1"
            style={{ gridTemplateColumns: '3rem repeat(7, 1fr)' }}
          >
            <div />
            {grid.map((_, d) => (
              <div key={d} className="pb-1 text-center text-xs text-muted">
                {addDays(monday, d).toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
                  weekday: 'short',
                })}
              </div>
            ))}
            {Array.from({ length: ROWS }, (_, row) => (
              <div key={row} className="contents">
                <div className="pr-2 text-right text-xs leading-4 text-muted tabular-nums">
                  {row % 2 === 0 ? formatTime(fromMinutes(START + row * STEP), timeFormat) : ''}
                </div>
                {grid.map((rows, d) => {
                  const cell = rows[row]
                  const rowTime = formatTime(fromMinutes(START + row * STEP), timeFormat)
                  const isBlockStart = cell !== null && (row === 0 || !sameCell(rows[row - 1], cell))
                  const course =
                    cell?.kind === 'class' && cell.course_id != null
                      ? courses.find((c) => c.id === cell.course_id)
                      : undefined
                  const labelText = cell
                    ? slotDisplayText(cell, courses, t(`freeTime.kinds.${cell.kind}`))
                    : t('freeTime.kinds.free')
                  const cellStyle =
                    cell?.kind === 'class' && course
                      ? {
                          background: `color-mix(in srgb, ${course.color} 22%, var(--color-surface-3))`,
                          borderLeft: `3px solid ${course.color}`,
                        }
                      : undefined
                  return (
                    <button
                      key={d}
                      type="button"
                      aria-label={`${addDays(monday, d).toLocaleDateString(
                        i18n.language === 'vi' ? 'vi-VN' : 'en-GB',
                        { weekday: 'long' },
                      )} ${rowTime} ${labelText}`}
                      title={`${rowTime} - ${labelText}`}
                      onPointerDown={() => {
                        painting.current = true
                        apply(d, row)
                      }}
                      onPointerEnter={() => painting.current && apply(d, row)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          apply(d, row)
                        }
                      }}
                      style={cellStyle}
                      className={`h-4 overflow-hidden rounded-[3px] text-left ${
                        cell
                          ? cell.kind === 'busy'
                            ? 'bg-warn-soft'
                            : course
                              ? ''
                              : 'bg-surface-3'
                          : 'bg-surface-2/50 hover:bg-surface-2'
                      }`}
                    >
                      {isBlockStart && (
                        <span className="block truncate px-1 text-[10px] leading-4 text-ink/80">
                          {labelText}
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={save} disabled={!dirty || replace.isPending}>
            {t('freeTime.save')}
          </Button>
          {dirty && (
            <Button variant="ghost" onClick={() => setDirty(false)}>
              {t('freeTime.discard')}
            </Button>
          )}
          {message && (
            <p role="status" className={`text-sm ${message.ok ? 'text-ok' : 'text-danger'}`}>
              {message.text}
            </p>
          )}
        </div>
      </section>

      <Exceptions
        slots={(slots.data ?? []).filter((s) => s.on_date)}
        courses={courses}
        lang={i18n.language}
      />
      <TimetableImport courses={courses} />
    </div>
  )
}

/** One-off changes by date, e.g. "free on Saturday 8 Nov 8–12" (SCH-03). */
function Exceptions({
  slots,
  courses,
  lang,
}: {
  slots: FreeSlot[]
  courses: Course[]
  lang: string
}) {
  const { t } = useTranslation()
  const timeFormat = useTimeFormat()
  const create = useCreateSlot()
  const remove = useDeleteSlot()
  const activeCourses = courses.filter((c) => !c.archived)
  const [form, setForm] = useState({
    on_date: isoDate(addDays(new Date(), 1)),
    start: '08:00',
    end: '11:00',
    kind: 'busy' as Kind,
    course_id: '',
    label: '',
  })
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      await create.mutateAsync({
        on_date: form.on_date,
        weekday: null,
        kind: form.kind,
        start: `${form.start}:00`,
        end: `${form.end}:00`,
        course_id: form.kind === 'class' && form.course_id ? Number(form.course_id) : null,
        label: form.label.trim() || null,
      })
      setForm((prev) => ({ ...prev, label: '' }))
      markPlanChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : t('common.error'))
    }
  }

  return (
    <section aria-labelledby="exc-h" className="flex flex-col gap-3">
      <h2 id="exc-h" className="text-lg font-semibold">
        {t('freeTime.exceptions')}
      </h2>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <DateInput
          label={t('freeTime.date')}
          required
          value={form.on_date}
          onChange={(v) => setForm({ ...form, on_date: v })}
          className="w-40"
        />
        <TimeInput24
          label={t('freeTime.start')}
          minuteStep={15}
          required
          value={form.start}
          onChange={(v) => setForm({ ...form, start: v })}
        />
        <TimeInput24
          label={t('freeTime.end')}
          minuteStep={15}
          required
          value={form.end}
          onChange={(v) => setForm({ ...form, end: v })}
        />
        <Select
          label={t('freeTime.kind')}
          value={form.kind}
          onChange={(e) =>
            setForm({ ...form, kind: e.target.value as Kind, course_id: '', label: '' })
          }
        >
          {(['busy', 'class'] as const).map((k) => (
            <option key={k} value={k}>
              {t(`freeTime.kinds.${k}`)}
            </option>
          ))}
        </Select>
        {form.kind === 'class' && (
          <Select
            label={t('freeTime.course')}
            value={form.course_id}
            onChange={(e) => setForm({ ...form, course_id: e.target.value })}
          >
            <option value="">{t('freeTime.courseGeneric')}</option>
            {activeCourses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} — {c.name}
              </option>
            ))}
          </Select>
        )}
        <Field
          label={t('freeTime.label')}
          placeholder={
            form.kind === 'class'
              ? t('freeTime.classLabelPlaceholder')
              : t('freeTime.busyLabelPlaceholder')
          }
          maxLength={120}
          value={form.label}
          onChange={(e) => setForm({ ...form, label: e.target.value })}
        />
        <Button type="submit" variant="secondary" disabled={create.isPending}>
          {t('freeTime.add')}
        </Button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {slots.length === 0 ? (
        <p className="text-sm text-muted">{t('freeTime.noExceptions')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {slots.map((s) => {
            const course =
              s.kind === 'class' && s.course_id != null
                ? courses.find((c) => c.id === s.course_id)
                : undefined
            const display =
              s.kind === 'free'
                ? t('freeTime.kinds.free')
                : slotDisplayText(
                    { kind: s.kind, course_id: s.course_id, label: s.label },
                    courses,
                    t(`freeTime.kinds.${s.kind}`),
                  )
            return (
              <li
                key={s.id}
                className="flex items-center gap-3 rounded-md bg-surface-2 px-4 py-2 text-sm"
              >
                {course && (
                  <span
                    aria-hidden
                    className="size-2 shrink-0 rounded-full"
                    style={{ background: course.color }}
                  />
                )}
                <span className="flex-1 tabular-nums">
                  {shortDate(s.on_date!, lang)} · {formatTimeRange(s.start, s.end, timeFormat)} ·{' '}
                  {display}
                </span>
                <button
                  type="button"
                  aria-label={t('freeTime.remove')}
                  onClick={() => remove.mutate(s.id)}
                  className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-danger"
                >
                  <Trash2 size={16} strokeWidth={1.5} aria-hidden />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

const DAY_NAMES: Record<string, number> = {
  mon: 0,
  monday: 0,
  t2: 0,
  tue: 1,
  tuesday: 1,
  t3: 1,
  wed: 2,
  wednesday: 2,
  t4: 2,
  thu: 3,
  thursday: 3,
  t5: 3,
  fri: 4,
  friday: 4,
  t6: 4,
  sat: 5,
  saturday: 5,
  t7: 5,
  sun: 6,
  sunday: 6,
  cn: 6,
}

function matchCourse(text: string, courses: Course[]): Course | undefined {
  const needle = text.trim().toLowerCase()
  if (!needle) return undefined
  return (
    courses.find((c) => c.code.trim().toLowerCase() === needle) ??
    courses.find((c) => c.name.trim().toLowerCase() === needle)
  )
}

/** Import class times from CSV "course,day,start,end,room"; bad rows are listed (SCH-13). */
function TimetableImport({ courses }: { courses: Course[] }) {
  const { t } = useTranslation()
  const slots = useFreeSlots()
  const replace = useReplaceWeeklySlots()
  const [bad, setBad] = useState<string[]>([])
  const [done, setDone] = useState<number | null>(null)

  async function onFile(file: File) {
    const text = await file.text()
    const rows: Model<'FreeSlotCreate'>[] = []
    const problems: string[] = []
    text.split(/\r?\n/).forEach((line, i) => {
      if (!line.trim() || (i === 0 && /course/i.test(line))) return
      const [courseCol = '', day = '', start = '', end = '', room = ''] = line
        .split(',')
        .map((c) => c.trim())
      const weekday =
        DAY_NAMES[day.toLowerCase()] ?? (/^[1-7]$/.test(day) ? Number(day) - 1 : undefined)
      const ok =
        /^\d{1,2}:\d{2}$/.test(start) &&
        /^\d{1,2}:\d{2}$/.test(end) &&
        toMinutes(end) > toMinutes(start)
      if (weekday === undefined || !ok) {
        problems.push(t('freeTime.badRow', { n: i + 1, line }))
        return
      }
      const matched = matchCourse(courseCol, courses)
      rows.push({
        kind: 'class',
        weekday,
        on_date: null,
        start: fromMinutes(toMinutes(start)),
        end: fromMinutes(toMinutes(end)),
        course_id: matched?.id ?? null,
        label: matched ? room || null : [courseCol, room].filter(Boolean).join(' · ') || null,
      })
    })
    setBad(problems)
    if (rows.length === 0) return
    const keep = (slots.data ?? [])
      .filter((s) => s.weekday != null && s.kind !== 'class')
      .map(({ kind, weekday, start, end, course_id, label }) => ({
        kind,
        weekday,
        on_date: null,
        start,
        end,
        course_id: course_id ?? null,
        label: label ?? null,
      }))
    // class time can't be free: drop free cells that overlap an imported class
    const merged = toGrid([...keep, ...rows].map((s, i) => ({ ...s, id: -i - 1, user_id: 0 })))
    await replace.mutateAsync(fromGrid(merged))
    setDone(rows.length)
  }

  return (
    <section aria-labelledby="imp-h" className="flex flex-col gap-3">
      <h2 id="imp-h" className="text-lg font-semibold">
        {t('freeTime.importTitle')}
      </h2>
      <p className="text-sm text-muted">{t('freeTime.importHelp')}</p>
      <label className="pressable inline-flex h-10 w-fit cursor-pointer items-center gap-2 rounded-md bg-surface-2 px-4 text-sm font-medium hover:bg-surface-3">
        <Upload size={16} strokeWidth={1.5} aria-hidden />
        {t('freeTime.importButton')}
        <input
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) void onFile(file)
            e.target.value = ''
          }}
        />
      </label>
      {done !== null && (
        <p role="status" className="text-sm text-ok">
          {t('freeTime.imported', { count: done })}
        </p>
      )}
      {bad.length > 0 && (
        <ul
          role="alert"
          className="flex flex-col gap-1 rounded-md bg-warn-soft p-3 text-sm text-warn"
        >
          {bad.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      )}
    </section>
  )
}
