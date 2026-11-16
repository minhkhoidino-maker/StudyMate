import { Check, Flag, Lock, Plus, Timer, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import {
  useCreateSession,
  useDeleteSession,
  useFreeSlots,
  useSessions,
  useTasks,
  useUpdateSession,
  type FreeSlot,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import { useCourses, useStudyPrefs, type Course } from '../../api/hooks/settings'
import { SessionActions } from '../../components/cards/SessionActions'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Select } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { TimeInput24 } from '../../components/ui/TimeInput'
import {
  addDays,
  formatHour,
  formatTime,
  formatTimeRange,
  fromMinutes,
  hhmm,
  isoDate,
  parseDate,
  startOfWeek,
  toMinutes,
  useTimeFormat,
  weekday,
} from '../../lib/dates'
import { startFocus } from '../../lib/focusTimer'

export type View = 'week' | 'day' | 'month'

const START = 6 * 60
const END = 24 * 60
const PX = 0.8 // pixels per minute: 48px per hour
const SNAP = 15

function range(view: View, anchor: Date): Date[] {
  if (view === 'day') return [anchor]
  if (view === 'week') return Array.from({ length: 7 }, (_, i) => addDays(startOfWeek(anchor), i))
  const first = startOfWeek(new Date(anchor.getFullYear(), anchor.getMonth(), 1))
  return Array.from({ length: 42 }, (_, i) => addDays(first, i))
}

function slotsOn(slots: FreeSlot[], day: Date): FreeSlot[] {
  const iso = isoDate(day)
  return slots.filter((s) => (s.on_date ? s.on_date === iso : s.weekday === weekday(day)))
}

/** Week / day / month calendar with free time, classes, sessions and deadlines (SCH-01, SCH-09). */
export function CalendarView({
  view,
  anchor,
  onPickDay,
}: {
  view: View
  anchor: Date
  onPickDay: (day: Date) => void
}) {
  const { t } = useTranslation()
  const days = range(view, anchor)
  const start = isoDate(days[0])
  const end = isoDate(days[days.length - 1])
  const sessions = useSessions(start, end)
  const { data: slots = [] } = useFreeSlots()
  const { data: tasks = [] } = useTasks()
  const { data: courses = [] } = useCourses()
  const { data: prefs } = useStudyPrefs()
  const sessionMinutes = prefs?.session_minutes ?? 60
  const [open, setOpen] = useState<StudySession | null>(null)
  const [createSlot, setCreateSlot] = useState<{ date: string; start: string } | null>(null)

  if (sessions.isLoading) return <Loading />
  if (sessions.isError) return <ErrorState onRetry={() => void sessions.refetch()} />
  const list = sessions.data ?? []
  const lookup = { tasks, courses }

  return (
    <>
      <div className="flex items-center justify-between pb-1">
        <Button
          variant="secondary"
          className="h-9 gap-1.5 px-3 text-xs"
          onClick={() => setCreateSlot({ date: isoDate(anchor), start: '08:00' })}
        >
          <Plus size={15} strokeWidth={1.5} aria-hidden />
          {t('schedule.addSession')}
        </Button>
      </div>
      {view === 'month' ? (
        <MonthGrid days={days} anchor={anchor} sessions={list} {...lookup} onPickDay={onPickDay} />
      ) : (
        <TimeGrid
          days={days}
          sessions={list}
          slots={slots}
          sessionMinutes={sessionMinutes}
          {...lookup}
          onOpen={setOpen}
          onAddSession={(date, start) => setCreateSlot({ date, start })}
        />
      )}
      {list.length === 0 && view !== 'month' && (
        <p className="text-sm text-muted">{t('schedule.noSessionsInRange')}</p>
      )}
      <SessionDialog
        session={open ? (list.find((s) => s.id === open.id) ?? open) : null}
        onClose={() => setOpen(null)}
        {...lookup}
      />
      <CreateSessionDialog
        open={createSlot !== null}
        defaultDate={createSlot?.date ?? isoDate(anchor)}
        defaultStart={createSlot?.start ?? '08:00'}
        defaultDuration={sessionMinutes}
        onClose={() => setCreateSlot(null)}
        {...lookup}
      />
    </>
  )
}

type Lookup = { tasks: Task[]; courses: Course[] }

function sessionColor(s: StudySession, { tasks, courses }: Lookup): string {
  const task = tasks.find((x) => x.id === s.task_id)
  return courses.find((c) => c.id === task?.course_id)?.color ?? '#1f56d6'
}

function TimeGrid({
  days,
  sessions,
  slots,
  tasks,
  courses,
  sessionMinutes = 60,
  onOpen,
  onAddSession,
}: Lookup & {
  days: Date[]
  sessions: StudySession[]
  slots: FreeSlot[]
  sessionMinutes?: number
  onOpen: (s: StudySession) => void
  onAddSession: (date: string, start: string) => void
}) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const update = useUpdateSession()
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 60_000)
    return () => window.clearInterval(id)
  }, [])
  const todayIso = isoDate(now)
  const nowMin = now.getHours() * 60 + now.getMinutes()
  const hours = Array.from({ length: (END - START) / 60 }, (_, i) => START / 60 + i)
  const [resizing, setResizing] = useState<{ id: number; endMin: number } | null>(null)
  const [draggingId, setDraggingId] = useState<number | null>(null)
  const justResizedRef = useRef(false)

  function startResize(e: React.PointerEvent, s: StudySession) {
    e.stopPropagation()
    e.preventDefault()
    const target = e.currentTarget as HTMLElement
    target.setPointerCapture(e.pointerId)
    document.body.style.cursor = 'ns-resize'
    document.body.style.userSelect = 'none'

    const startMin = toMinutes(s.start)
    const initialEndMin = toMinutes(s.end)
    const minEndMin =
      s.on_date === todayIso
        ? Math.max(startMin + 30, Math.ceil(nowMin / SNAP) * SNAP)
        : startMin + 30
    const startY = e.clientY

    let currentEndMin = initialEndMin
    let didDrag = false

    function onPointerMove(ev: PointerEvent) {
      const deltaY = ev.clientY - startY
      if (Math.abs(deltaY) > 2) didDrag = true
      const deltaMin = Math.round(deltaY / PX / SNAP) * SNAP
      const newEndMin = Math.max(
        minEndMin,
        Math.min(startMin + 120, Math.min(END, initialEndMin + deltaMin)),
      )
      currentEndMin = newEndMin
      setResizing({ id: s.id, endMin: newEndMin })
    }

    function cleanup() {
      target.removeEventListener('pointermove', onPointerMove)
      target.removeEventListener('pointerup', onPointerUp)
      target.removeEventListener('pointercancel', onPointerCancel)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      setResizing(null)
    }

    function onPointerCancel() {
      cleanup()
    }

    async function onPointerUp() {
      cleanup()
      if (didDrag) {
        justResizedRef.current = true
        window.setTimeout(() => {
          justResizedRef.current = false
        }, 50)
      }

      if (currentEndMin !== initialEndMin) {
        setError(null)
        try {
          await update.mutateAsync({
            id: s.id,
            body: { end: fromMinutes(currentEndMin) },
          })
        } catch (err) {
          setError(err instanceof ApiError ? err.message : t('common.error'))
        }
      }
    }

    target.addEventListener('pointermove', onPointerMove)
    target.addEventListener('pointerup', onPointerUp)
    target.addEventListener('pointercancel', onPointerCancel)
  }

  function onDragStart(e: DragEvent, s: StudySession) {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
    const grab = Math.round((e.clientY - rect.top) / PX)
    e.dataTransfer.setData('text/plain', JSON.stringify({ id: s.id, grab }))
    e.dataTransfer.effectAllowed = 'move'
    setDraggingId(s.id)
  }

  async function onDrop(e: DragEvent, day: Date) {
    e.preventDefault()
    setDraggingId(null)
    const raw = e.dataTransfer.getData('text/plain')
    if (!raw) return
    const { id, grab } = JSON.parse(raw) as { id: number; grab: number }
    const s = sessions.find((x) => x.id === id)
    if (!s) return
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
    const length = toMinutes(s.end) - toMinutes(s.start)
    let startMin = START + Math.round((e.clientY - rect.top) / PX) - grab
    startMin = Math.round(startMin / SNAP) * SNAP
    startMin = Math.max(START, Math.min(startMin, END - length))
    const targetDayIso = isoDate(day)
    const targetSession = sessions.find(
      (x) =>
        x.id !== id &&
        x.on_date === targetDayIso &&
        toMinutes(x.start) < startMin + length &&
        startMin < toMinutes(x.end),
    )
    if (targetSession) {
      startMin = toMinutes(targetSession.start)
    }

    setError(null)
    try {
      await update.mutateAsync({
        id,
        body: {
          on_date: targetDayIso,
          start: fromMinutes(startMin),
          end: fromMinutes(startMin + length),
        },
      })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.error'))
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {error && (
        <p role="alert" className="rounded-md bg-danger-soft px-4 py-2 text-sm text-danger">
          {t('schedule.moveRejected', { reason: error })}
        </p>
      )}
      <div className="overflow-x-auto">
        <div
          className="grid min-w-[44rem]"
          style={{ gridTemplateColumns: `3rem repeat(${days.length}, 1fr)` }}
        >
          <div />
          {days.map((d) => {
            const isToday = isoDate(d) === todayIso
            return (
              <div key={isoDate(d)} className="px-1 pb-2 text-center text-sm">
                <span
                  className={`inline-block rounded-full px-2 py-0.5 ${
                    isToday ? 'bg-accent-soft font-semibold text-accent' : 'text-muted'
                  }`}
                >
                  {d.toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
                    weekday: 'short',
                    day: 'numeric',
                  })}
                </span>
              </div>
            )
          })}

          <div className="relative" style={{ height: (END - START) * PX }}>
            {hours.map((h) => (
              <span
                key={h}
                className="absolute right-2 -translate-y-1/2 text-xs text-muted tabular-nums"
                style={{ top: (h * 60 - START) * PX }}
              >
                {formatHour(h, timeFormat)}
              </span>
            ))}
          </div>

          {days.map((d) => {
            const iso = isoDate(d)
            const daySessions = sessions.filter((s) => s.on_date === iso)
            const deadlines = tasks.filter(
              (task) => task.status !== 'done' && isoDate(new Date(task.deadline)) === iso,
            )
            return (
              <div
                key={iso}
                role="group"
                aria-label={d.toDateString()}
                onDragEnter={(e) => {
                  e.preventDefault()
                  e.dataTransfer.dropEffect = 'move'
                }}
                onDragOver={(e) => {
                  e.preventDefault()
                  e.dataTransfer.dropEffect = 'move'
                }}
                onDrop={(e) => void onDrop(e, d)}
                onClick={(e) => {
                  if (e.target === e.currentTarget) {
                    const rect = e.currentTarget.getBoundingClientRect()
                    const y = e.clientY - rect.top
                    const min = Math.min(
                      Math.max(Math.round(y / PX / SNAP) * SNAP + START, START),
                      END - sessionMinutes,
                    )
                    onAddSession(iso, fromMinutes(min))
                  }
                }}
                className={`relative border-l border-line/60 cursor-pointer ${iso < todayIso ? 'opacity-60' : ''}`}
                style={{ height: (END - START) * PX }}
              >
                {hours.map((h) => (
                  <div
                    key={h}
                    aria-hidden
                    className="absolute inset-x-0 border-t border-line/40 pointer-events-none"
                    style={{ top: (h * 60 - START) * PX }}
                  />
                ))}
                {slotsOn(slots, d)
                  .filter((slot) => slot.kind !== 'free')
                  .map((slot) => {
                    const top = Math.max(toMinutes(slot.start), START) - START
                    const height = toMinutes(slot.end) - Math.max(toMinutes(slot.start), START)
                    if (height <= 0) return null
                    return (
                      <div
                        key={slot.id}
                        className={`absolute inset-x-0.5 rounded-sm pointer-events-none ${
                          slot.kind === 'busy' ? 'bg-warn-soft' : 'bg-surface-3'
                        }`}
                        style={{ top: top * PX, height: height * PX }}
                      >
                        <span className="block truncate px-1.5 pt-0.5 text-xs text-muted">
                          {t(`freeTime.kinds.${slot.kind}`)}
                        </span>
                      </div>
                    )
                  })}
                {deadlines.map((task) => {
                  const local = new Date(task.deadline)
                  const minute = Math.min(
                    Math.max(local.getHours() * 60 + local.getMinutes(), START),
                    END - 20,
                  )
                  return (
                    <div
                      key={`dl-${task.id}`}
                      className="pointer-events-none absolute inset-x-0.5 z-10 flex items-center gap-1 border-t-2 border-danger text-xs text-danger"
                      style={{ top: (minute - START) * PX }}
                    >
                      <Flag size={12} strokeWidth={1.5} aria-hidden />
                      <span className="truncate">{task.title}</span>
                    </div>
                  )
                })}
                {daySessions.map((s) => {
                  const isThisResizing = resizing?.id === s.id
                  const currentEnd = isThisResizing ? resizing.endMin : toMinutes(s.end)
                  const top = toMinutes(s.start) - START
                  const height = currentEnd - toMinutes(s.start)
                  const compact = height <= 35
                  const color = sessionColor(s, { tasks, courses })
                  const past = iso < todayIso || (iso === todayIso && toMinutes(s.end) <= nowMin)
                  const movable = s.status === 'planned' && !past
                  const task = tasks.find((x) => x.id === s.task_id)
                  const ignorePointer =
                    (draggingId !== null && draggingId !== s.id) ||
                    (resizing !== null && !isThisResizing)
                  return (
                    <button
                      key={s.id}
                      type="button"
                      draggable={movable && !isThisResizing}
                      onDragStart={(e) => onDragStart(e, s)}
                      onDragEnd={() => setDraggingId(null)}
                      onClick={() => {
                        if (justResizedRef.current) {
                          justResizedRef.current = false
                          return
                        }
                        onOpen(s)
                      }}
                      title={s.reason}
                      className={`pressable absolute inset-x-1 z-20 flex flex-col overflow-hidden rounded-md px-1.5 text-left text-xs text-ink ${
                        compact ? 'justify-center py-0.5' : 'py-1'
                      } ${past || s.status !== 'planned' ? 'opacity-60' : ''} ${
                        movable ? 'cursor-grab' : ''
                      } ${ignorePointer ? 'pointer-events-none' : ''}`}
                      style={{
                        top: top * PX,
                        height: Math.max(height * PX, 20),
                        background: `color-mix(in srgb, ${color} 18%, var(--color-surface))`,
                        borderLeft: `3px solid ${color}`,
                      }}
                    >
                      {compact ? (
                        <span className="flex w-full items-center gap-1 leading-none">
                          {s.status === 'done' && (
                            <Check size={11} strokeWidth={2} className="shrink-0" aria-hidden />
                          )}
                          <span className="truncate font-medium">{task?.title}</span>
                          <span className="ml-auto shrink-0 tabular-nums text-[11px] text-muted">
                            {formatTimeRange(
                              s.start,
                              isThisResizing ? fromMinutes(currentEnd) : s.end,
                              timeFormat,
                            )}
                          </span>
                          {s.locked && (
                            <Lock
                              size={10}
                              strokeWidth={2}
                              className="shrink-0 text-muted"
                              aria-label={t('session.lock')}
                            />
                          )}
                        </span>
                      ) : (
                        <>
                          <span className="flex w-full items-center gap-1 font-medium">
                            {s.status === 'done' && (
                              <Check size={12} strokeWidth={2} className="shrink-0" aria-hidden />
                            )}
                            <span className="truncate">{task?.title}</span>
                            {s.locked && (
                              <Lock
                                size={11}
                                strokeWidth={2}
                                className="ml-auto shrink-0 text-muted"
                                aria-label={t('session.lock')}
                              />
                            )}
                          </span>
                          <span className="tabular-nums text-muted">
                            {formatTimeRange(
                              s.start,
                              isThisResizing ? fromMinutes(currentEnd) : s.end,
                              timeFormat,
                            )}
                          </span>
                        </>
                      )}
                      {movable && (
                        <span
                          aria-hidden
                          onPointerDown={(e) => startResize(e, s)}
                          onClick={(e) => e.stopPropagation()}
                          className="absolute inset-x-0 bottom-0 h-2 cursor-ns-resize"
                        />
                      )}
                    </button>
                  )
                })}
                {iso === todayIso && nowMin >= START && (
                  <div
                    aria-hidden
                    className="absolute inset-x-0 z-30 h-0.5 bg-accent"
                    style={{ top: (nowMin - START) * PX }}
                  />
                )}
              </div>
            )
          })}
        </div>
      </div>
      <p className="text-xs text-muted">{t('schedule.dragHint')}</p>
    </div>
  )
}

function MonthGrid({
  days,
  anchor,
  sessions,
  tasks,
  courses,
  onPickDay,
}: Lookup & {
  days: Date[]
  anchor: Date
  sessions: StudySession[]
  onPickDay: (day: Date) => void
}) {
  const { i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const todayIso = isoDate(new Date())
  const names = useMemo(
    () =>
      Array.from({ length: 7 }, (_, i) =>
        addDays(startOfWeek(new Date()), i).toLocaleDateString(
          i18n.language === 'vi' ? 'vi-VN' : 'en-GB',
          {
            weekday: 'short',
          },
        ),
      ),
    [i18n.language],
  )
  return (
    <div className="grid grid-cols-7 gap-1">
      {names.map((n) => (
        <div key={n} className="pb-1 text-center text-xs text-muted">
          {n}
        </div>
      ))}
      {days.map((d) => {
        const iso = isoDate(d)
        const daySessions = sessions.filter((s) => s.on_date === iso)
        const deadlines = tasks.filter(
          (x) => x.status !== 'done' && isoDate(new Date(x.deadline)) === iso,
        )
        return (
          <button
            key={iso}
            type="button"
            onClick={() => onPickDay(d)}
            className={`pressable flex min-h-24 flex-col gap-1 rounded-md p-1.5 text-left text-xs hover:bg-surface-3 ${
              d.getMonth() === anchor.getMonth() ? 'bg-surface-2' : 'bg-surface-2/40 text-muted'
            }`}
          >
            <span className={`font-medium ${iso === todayIso ? 'text-accent' : ''}`}>
              {d.getDate()}
            </span>
            {daySessions.slice(0, 3).map((s) => (
              <span key={s.id} className="flex items-center gap-1 truncate">
                <span
                  aria-hidden
                  className="size-1.5 shrink-0 rounded-full"
                  style={{ background: sessionColor(s, { tasks, courses }) }}
                />
                {formatTime(s.start, timeFormat)}
              </span>
            ))}
            {daySessions.length > 3 && (
              <span className="text-muted">+{daySessions.length - 3}</span>
            )}
            {deadlines.map((x) => (
              <span key={x.id} className="flex items-center gap-1 truncate text-danger">
                <Flag size={10} strokeWidth={1.5} aria-hidden />
                {x.title}
              </span>
            ))}
          </button>
        )
      })}
    </div>
  )
}

/** Session details: why it is here (SCH-11), actions (SCH-06/10), move by keyboard (SCH-09), timer, delete. */
function SessionDialog({
  session,
  onClose,
  tasks,
  courses,
}: Lookup & { session: StudySession | null; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const update = useUpdateSession()
  const del = useDeleteSession()
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [duration, setDuration] = useState(60)
  const [error, setError] = useState<string | null>(null)
  const [confirmingDelete, setConfirmingDelete] = useState(false)

  useEffect(() => {
    if (session) {
      setDate(session.on_date)
      setTime(hhmm(session.start))
      setDuration(toMinutes(session.end) - toMinutes(session.start))
      setError(null)
      setConfirmingDelete(false)
    }
  }, [session])
  const task = tasks.find((x) => x.id === session?.task_id)
  const course = courses.find((c) => c.id === task?.course_id)

  async function move() {
    if (!session) return
    const startMin = toMinutes(time)
    try {
      await update.mutateAsync({
        id: session.id,
        body: { on_date: date, start: fromMinutes(startMin), end: fromMinutes(startMin + duration) },
      })
      setError(null)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.error'))
    }
  }

  const daysLeft = task
    ? Math.max(
        Math.floor(
          (new Date(task.deadline).getTime() - parseDate(session!.on_date).getTime()) / 86_400_000,
        ),
        0,
      )
    : 0

  return (
    <Dialog open={session !== null} onClose={onClose} title={task?.title ?? ''} initialFocus="dialog">
      {session && (
        <div className="flex flex-col gap-4">
          <p className="text-muted tabular-nums">
            {course?.code} ·{' '}
            {parseDate(session.on_date).toLocaleDateString(
              i18n.language === 'vi' ? 'vi-VN' : 'en-GB',
              {
                weekday: 'long',
                day: 'numeric',
                month: 'long',
              },
            )}{' '}
            · {formatTimeRange(session.start, session.end, timeFormat)}
          </p>
          {task && (
            <div className="rounded-md bg-surface-2 p-3 text-sm">
              <p className="font-medium">{t('schedule.whyTitle')}</p>
              <p className="text-muted">
                {t('schedule.why', {
                  days: daysLeft,
                  priority: t(`tasks.priorities.${task.priority}`),
                  hours: Math.max(task.est_hours - task.hours_done, 0).toFixed(1),
                })}
                {session.score != null && ` ${t('schedule.score', { score: session.score })}`}
              </p>
            </div>
          )}
          <SessionActions session={session} />
          {session.status === 'planned' && (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                void move()
              }}
            >
              <Field
                label={t('schedule.moveDate')}
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
              <TimeInput24
                label={t('schedule.moveTime')}
                minuteStep={15}
                value={time}
                onChange={setTime}
              />
              <Select
                label={t('schedule.moveDuration')}
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
              >
                {[30, 45, 60, 75, 90, 105, 120].map((mins) => (
                  <option key={mins} value={mins}>
                    {t('schedule.minutesFormat', { count: mins })}
                  </option>
                ))}
              </Select>
              <Button type="submit" variant="secondary">
                {t('schedule.move')}
              </Button>
            </form>
          )}
          {error && (
            <p role="alert" className="text-sm text-danger">
              {t('schedule.moveRejected', { reason: error })}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            {session.status === 'planned' ? (
              <Button
                variant="ghost"
                className="self-start"
                onClick={() => {
                  startFocus(session.id, task?.title ?? '')
                  onClose()
                }}
              >
                <Timer size={16} strokeWidth={1.5} aria-hidden />
                {t('focus.start')}
              </Button>
            ) : (
              <div />
            )}
            {confirmingDelete ? (
              <div className="ml-auto flex items-center gap-2">
                <span className="text-xs text-danger">{t('schedule.confirmDelete')}</span>
                <Button
                  variant="ghost"
                  className="h-8 px-2 text-xs"
                  onClick={() => setConfirmingDelete(false)}
                >
                  {t('common.cancel')}
                </Button>
                <Button
                  variant="secondary"
                  className="h-8 px-3 text-xs text-danger hover:bg-danger-soft"
                  onClick={async () => {
                    await del.mutateAsync(session.id)
                    setConfirmingDelete(false)
                    onClose()
                  }}
                  disabled={del.isPending}
                >
                  <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                  {t('common.delete')}
                </Button>
              </div>
            ) : (
              <Button
                variant="ghost"
                className="ml-auto h-8 px-2 text-xs text-danger hover:bg-danger-soft"
                onClick={() => setConfirmingDelete(true)}
              >
                <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                {t('schedule.deleteSession')}
              </Button>
            )}
          </div>
        </div>
      )}
    </Dialog>
  )
}

/** Dialog to manually add an individual study session (SCH-01). */
function CreateSessionDialog({
  open,
  defaultDate,
  defaultStart,
  defaultDuration = 60,
  tasks,
  courses,
  onClose,
}: Lookup & {
  open: boolean
  defaultDate: string
  defaultStart: string
  defaultDuration?: number
  onClose: () => void
}) {
  const { t } = useTranslation()
  const create = useCreateSession()
  const openTasks = useMemo(() => tasks.filter((t) => t.status !== 'done'), [tasks])
  const [taskId, setTaskId] = useState<number>(() => openTasks[0]?.id ?? 0)
  const [date, setDate] = useState(defaultDate)
  const [start, setStart] = useState(defaultStart)
  const [end, setEnd] = useState(() =>
    fromMinutes(Math.min(toMinutes(defaultStart) + defaultDuration, END)),
  )
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (open) {
      setDate(defaultDate)
      setStart(defaultStart)
      setEnd(fromMinutes(Math.min(toMinutes(defaultStart) + defaultDuration, END)))
      setTaskId(openTasks[0]?.id ?? 0)
      setError(null)
    }
  }, [open, defaultDate, defaultStart, defaultDuration, openTasks])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!taskId) return
    setError(null)
    try {
      await create.mutateAsync({
        task_id: taskId,
        on_date: date,
        start: start.length === 5 ? `${start}:00` : start,
        end: end.length === 5 ? `${end}:00` : end,
        locked: true,
      })
      onClose()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('common.error'))
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t('schedule.addSessionTitle')}
      footer={
        <>
          <Button variant="ghost" type="button" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="create-session-form" disabled={!taskId || create.isPending}>
            {t('schedule.addSession')}
          </Button>
        </>
      }
    >
      <form
        id="create-session-form"
        onSubmit={(e) => void submit(e)}
        className="flex flex-col gap-4"
      >
        {openTasks.length === 0 ? (
          <p className="text-sm text-muted">{t('schedule.noOpenTasks')}</p>
        ) : (
          <Select
            label={t('schedule.selectTask')}
            value={taskId}
            onChange={(e) => setTaskId(Number(e.target.value))}
            required
          >
            {openTasks.map((task) => {
              const course = courses.find((c) => c.id === task.course_id)
              return (
                <option key={task.id} value={task.id}>
                  {course ? `[${course.code}] ` : ''}
                  {task.title}
                </option>
              )
            })}
          </Select>
        )}
        <Field
          label={t('schedule.sessionDate')}
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          required
        />
        <div className="grid grid-cols-2 gap-3">
          <TimeInput24
            label={t('schedule.sessionStart')}
            minuteStep={15}
            value={start}
            onChange={(val) => {
              setStart(val)
              const newStart = toMinutes(val)
              if (toMinutes(end) <= newStart) {
                setEnd(fromMinutes(Math.min(newStart + defaultDuration, END)))
              }
            }}
            required
          />
          <TimeInput24
            label={t('schedule.sessionEnd')}
            minuteStep={15}
            value={end}
            onChange={setEnd}
            required
          />
        </div>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </form>
    </Dialog>
  )
}
