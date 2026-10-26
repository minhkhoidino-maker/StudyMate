import { Check, Flag, Timer } from 'lucide-react'
import { useEffect, useMemo, useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import {
  useFreeSlots,
  useSessions,
  useTasks,
  useUpdateSession,
  type FreeSlot,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import { useCourses, type Course } from '../../api/hooks/settings'
import { SessionActions } from '../../components/cards/SessionActions'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { ErrorState, Loading } from '../../components/ui/States'
import {
  addDays,
  fromMinutes,
  hhmm,
  isoDate,
  parseDate,
  startOfWeek,
  toMinutes,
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
  const [open, setOpen] = useState<StudySession | null>(null)

  if (sessions.isLoading) return <Loading />
  if (sessions.isError) return <ErrorState onRetry={() => void sessions.refetch()} />
  const list = sessions.data ?? []
  const lookup = { tasks, courses }

  return (
    <>
      {view === 'month' ? (
        <MonthGrid days={days} anchor={anchor} sessions={list} {...lookup} onPickDay={onPickDay} />
      ) : (
        <TimeGrid days={days} sessions={list} slots={slots} {...lookup} onOpen={setOpen} />
      )}
      {list.length === 0 && view !== 'month' && (
        <p className="text-sm text-muted">{t('schedule.noSessionsInRange')}</p>
      )}
      <SessionDialog
        session={open ? (list.find((s) => s.id === open.id) ?? open) : null}
        onClose={() => setOpen(null)}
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
  onOpen,
}: Lookup & {
  days: Date[]
  sessions: StudySession[]
  slots: FreeSlot[]
  onOpen: (s: StudySession) => void
}) {
  const { t, i18n } = useTranslation()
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

  function onDragStart(e: DragEvent, s: StudySession) {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
    const grab = Math.round((e.clientY - rect.top) / PX)
    e.dataTransfer.setData('text/plain', JSON.stringify({ id: s.id, grab }))
    e.dataTransfer.effectAllowed = 'move'
  }

  async function onDrop(e: DragEvent, day: Date) {
    e.preventDefault()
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
    setError(null)
    try {
      await update.mutateAsync({
        id,
        body: {
          on_date: isoDate(day),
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
                {String(h).padStart(2, '0')}:00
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
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => void onDrop(e, d)}
                className={`relative border-l border-line/60 ${iso < todayIso ? 'opacity-60' : ''}`}
                style={{ height: (END - START) * PX }}
              >
                {hours.map((h) => (
                  <div
                    key={h}
                    aria-hidden
                    className="absolute inset-x-0 border-t border-line/40"
                    style={{ top: (h * 60 - START) * PX }}
                  />
                ))}
                {slotsOn(slots, d).map((slot) => {
                  const top = Math.max(toMinutes(slot.start), START) - START
                  const height = toMinutes(slot.end) - Math.max(toMinutes(slot.start), START)
                  if (height <= 0) return null
                  return (
                    <div
                      key={slot.id}
                      className={`absolute inset-x-0.5 rounded-sm ${
                        slot.kind === 'free' ? 'bg-surface-2' : 'bg-surface-3'
                      }`}
                      style={{ top: top * PX, height: height * PX }}
                    >
                      {slot.kind !== 'free' && (
                        <span className="block truncate px-1.5 pt-0.5 text-xs text-muted">
                          {t(`freeTime.kinds.${slot.kind}`)}
                        </span>
                      )}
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
                      className="absolute inset-x-0.5 z-10 flex items-center gap-1 border-t-2 border-danger text-xs text-danger"
                      style={{ top: (minute - START) * PX }}
                    >
                      <Flag size={12} strokeWidth={1.5} aria-hidden />
                      <span className="truncate">{task.title}</span>
                    </div>
                  )
                })}
                {daySessions.map((s) => {
                  const top = toMinutes(s.start) - START
                  const height = toMinutes(s.end) - toMinutes(s.start)
                  const color = sessionColor(s, { tasks, courses })
                  const past = iso < todayIso || (iso === todayIso && toMinutes(s.end) <= nowMin)
                  const movable = s.status === 'planned' && !past
                  const task = tasks.find((x) => x.id === s.task_id)
                  return (
                    <button
                      key={s.id}
                      type="button"
                      draggable={movable}
                      onDragStart={(e) => onDragStart(e, s)}
                      onClick={() => onOpen(s)}
                      title={s.reason}
                      className={`pressable absolute inset-x-1 z-20 flex flex-col overflow-hidden rounded-md px-1.5 py-1 text-left text-xs text-ink ${
                        past || s.status !== 'planned' ? 'opacity-60' : ''
                      } ${movable ? 'cursor-grab' : ''}`}
                      style={{
                        top: top * PX,
                        height: Math.max(height * PX, 20),
                        background: `color-mix(in srgb, ${color} 18%, var(--color-surface))`,
                        borderLeft: `3px solid ${color}`,
                      }}
                    >
                      <span className="flex items-center gap-1 truncate font-medium">
                        {s.status === 'done' && <Check size={12} strokeWidth={2} aria-hidden />}
                        {task?.title}
                      </span>
                      <span className="tabular-nums text-muted">
                        {hhmm(s.start)}–{hhmm(s.end)}
                      </span>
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
                {hhmm(s.start)}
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

/** Session details: why it is here (SCH-11), actions (SCH-06/10), move by keyboard (SCH-09), timer. */
function SessionDialog({
  session,
  onClose,
  tasks,
  courses,
}: Lookup & { session: StudySession | null; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const update = useUpdateSession()
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (session) {
      setDate(session.on_date)
      setTime(hhmm(session.start))
      setError(null)
    }
  }, [session])
  const task = tasks.find((x) => x.id === session?.task_id)
  const course = courses.find((c) => c.id === task?.course_id)

  async function move() {
    if (!session) return
    const length = toMinutes(session.end) - toMinutes(session.start)
    const startMin = toMinutes(time)
    try {
      await update.mutateAsync({
        id: session.id,
        body: { on_date: date, start: fromMinutes(startMin), end: fromMinutes(startMin + length) },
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
    <Dialog open={session !== null} onClose={onClose} title={task?.title ?? ''}>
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
            · {hhmm(session.start)}–{hhmm(session.end)}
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
              <Field
                label={t('schedule.moveTime')}
                type="time"
                step={900}
                value={time}
                onChange={(e) => setTime(e.target.value)}
              />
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
          {session.status === 'planned' && (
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
          )}
        </div>
      )}
    </Dialog>
  )
}
