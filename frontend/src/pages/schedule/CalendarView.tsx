import { CalendarClock, Check, ClipboardCheck, Flag, Lock, Plus, Timer, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import {
  useCreateSession,
  useDeleteSession,
  useFreeSlots,
  useSessions,
  useTasks,
  useUpdateSession,
  useUpdateSlot,
  type FreeSlot,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import {
  overlaySessions,
  overlayTasks,
  useScheduleDrafts,
  type ShownSession,
} from '../../api/hooks/scheduleDrafts'
import { useCourses, useStudyPrefs, type Course } from '../../api/hooks/settings'
import { SessionActions } from '../../components/cards/SessionActions'
import { Button } from '../../components/ui/Button'
import { DateInput } from '../../components/ui/DateInput'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Segmented, Select } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { TimeInput24 } from '../../components/ui/TimeInput'
import { errorText } from '../../lib/apiError'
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
type Mode = 'view' | 'edit'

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
  const { data: realTasks = [] } = useTasks()
  const drafts = useScheduleDrafts() // CHT-02: unsaved chat changes, drawn as drafts
  const tasks = useMemo(() => overlayTasks(realTasks, drafts), [realTasks, drafts])
  const { data: courses = [] } = useCourses()
  const { data: prefs } = useStudyPrefs()
  const sessionMinutes = prefs?.session_minutes ?? 60
  const [mode, setMode] = useState<Mode>('view')
  const editable = mode === 'edit'
  const [open, setOpen] = useState<StudySession | null>(null)
  const [editingSlot, setEditingSlot] = useState<FreeSlot | null>(null)
  const [createSlot, setCreateSlot] = useState<{ date: string; start: string } | null>(null)

  if (sessions.isLoading) return <Loading />
  if (sessions.isError) return <ErrorState onRetry={() => void sessions.refetch()} />
  const saved = sessions.data ?? []
  const list = overlaySessions(saved, drafts, { start, end })
  const lookup = { tasks, courses }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
        <Segmented<Mode>
          label={t('schedule.mode')}
          value={mode}
          onChange={setMode}
          options={[
            { value: 'view', label: t('schedule.viewMode') },
            { value: 'edit', label: t('schedule.editMode') },
          ]}
        />
        {editable && (
          <Button
            variant="secondary"
            className="h-9 gap-1.5 px-3 text-xs"
            onClick={() => setCreateSlot({ date: isoDate(anchor), start: '08:00' })}
          >
            <Plus size={15} strokeWidth={1.5} aria-hidden />
            {t('schedule.addSession')}
          </Button>
        )}
      </div>
      {view === 'month' ? (
        <MonthGrid days={days} anchor={anchor} sessions={list} {...lookup} onPickDay={onPickDay} />
      ) : (
        <TimeGrid
          days={days}
          sessions={list}
          slots={slots}
          sessionMinutes={sessionMinutes}
          editable={editable}
          {...lookup}
          onOpen={setOpen}
          onEditSlot={setEditingSlot}
          onAddSession={(date, start) => setCreateSlot({ date, start })}
        />
      )}
      {list.length === 0 && view !== 'month' && (
        <p className="text-sm text-muted">{t('schedule.noSessionsInRange')}</p>
      )}
      <SessionDialog
        session={open ? (saved.find((s) => s.id === open.id) ?? open) : null}
        editable={editable}
        onClose={() => setOpen(null)}
        {...lookup}
      />
      <SlotDialog
        slot={editingSlot ? (slots.find((s) => s.id === editingSlot.id) ?? editingSlot) : null}
        courses={courses}
        onClose={() => setEditingSlot(null)}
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
  editable,
  onOpen,
  onEditSlot,
  onAddSession,
}: Lookup & {
  days: Date[]
  sessions: ShownSession[]
  slots: FreeSlot[]
  sessionMinutes?: number
  editable: boolean
  onOpen: (s: StudySession) => void
  onEditSlot: (slot: FreeSlot) => void
  onAddSession: (date: string, start: string) => void
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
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
          setError(errorText(t, err))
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
      setError(errorText(t, err))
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
            {(() => {
              const showNowBadge =
                nowMin >= START && nowMin < END && days.some((d) => isoDate(d) === todayIso)
              return (
                <>
                  {hours.map((h) =>
                    showNowBadge && Math.abs(h * 60 - nowMin) < 20 ? null : (
                      <span
                        key={h}
                        className="absolute right-2 -translate-y-1/2 text-xs text-muted tabular-nums"
                        style={{ top: (h * 60 - START) * PX }}
                      >
                        {formatHour(h, timeFormat)}
                      </span>
                    ),
                  )}
                  {showNowBadge && (
                    <span
                      aria-hidden
                      className="absolute right-1.5 z-30 -translate-y-1/2 rounded bg-accent px-1 py-0.5 text-xs leading-none text-accent-ink tabular-nums shadow-xs"
                      style={{ top: (nowMin - START) * PX }}
                    >
                      {formatTime(fromMinutes(nowMin), timeFormat)}
                    </span>
                  )}
                </>
              )
            })()}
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
                onDragEnter={
                  editable
                    ? (e) => {
                        e.preventDefault()
                        e.dataTransfer.dropEffect = 'move'
                      }
                    : undefined
                }
                onDragOver={
                  editable
                    ? (e) => {
                        e.preventDefault()
                        e.dataTransfer.dropEffect = 'move'
                      }
                    : undefined
                }
                onDrop={editable ? (e) => void onDrop(e, d) : undefined}
                onClick={
                  editable
                    ? (e) => {
                        if (e.target === e.currentTarget) {
                          const rect = e.currentTarget.getBoundingClientRect()
                          const y = e.clientY - rect.top
                          const min = Math.min(
                            Math.max(Math.round(y / PX / SNAP) * SNAP + START, START),
                            END - sessionMinutes,
                          )
                          onAddSession(iso, fromMinutes(min))
                        }
                      }
                    : undefined
                }
                // Past days: a tinted column instead of opacity-60, which faded the free-time and
                // class labels below 4.5:1 (axe, headless visual loop 2026-11-27)
                className={`relative border-l border-line/60 ${editable ? 'cursor-pointer' : ''} ${iso < todayIso ? 'bg-surface-2/60' : ''}`}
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
                    const isClass = slot.kind === 'class'
                    const course =
                      isClass && slot.course_id != null
                        ? courses.find((c) => c.id === slot.course_id)
                        : undefined
                    const timeText = formatTimeRange(slot.start, slot.end, timeFormat)
                    const titleText = isClass
                      ? (course?.name ?? slot.label ?? t('freeTime.kinds.class'))
                      : (slot.label ?? t('freeTime.kinds.busy'))
                    const metaText = isClass
                      ? [timeText, course?.code].filter(Boolean).join(' · ')
                      : slot.label
                        ? `${timeText} · ${t('freeTime.kinds.busy')}`
                        : timeText
                    const showMeta = height >= 40
                    const showLabel =
                      isClass && Boolean(course) && Boolean(slot.label) && height >= 60
                    const extraRoom = height - (showLabel ? 60 : 40)
                    const titleClamp =
                      extraRoom >= 55
                        ? 'line-clamp-3'
                        : extraRoom >= 30
                          ? 'line-clamp-2'
                          : 'truncate'
                    const ignoreSlotPointer = draggingId !== null || resizing !== null
                    const tooltip = [titleText, metaText, showLabel ? null : slot.label]
                      .filter(Boolean)
                      .join(' · ')
                    const canOpenCourse = !editable && isClass && course !== undefined
                    const isInteractive = editable || canOpenCourse
                    return (
                      <button
                        key={slot.id}
                        type="button"
                        onClick={
                          editable
                            ? (e) => {
                                e.stopPropagation()
                                onEditSlot(slot)
                              }
                            : canOpenCourse
                              ? (e) => {
                                  e.stopPropagation()
                                  navigate(`/courses/${course.id}`)
                                }
                              : undefined
                        }
                        title={tooltip}
                        className={`absolute inset-x-0.5 z-10 flex flex-col items-start gap-0.5 overflow-hidden rounded-sm px-2 py-1 text-left transition-colors ${
                          slot.kind === 'busy'
                            ? editable
                              ? 'bg-warn-soft hover:bg-warn-soft/80'
                              : 'bg-warn-soft'
                            : isInteractive
                              ? 'bg-surface-3 hover:bg-surface-3/80'
                              : 'bg-surface-3'
                        } ${ignoreSlotPointer ? 'pointer-events-none' : isInteractive ? 'cursor-pointer' : 'cursor-default'}`}
                        style={{
                          top: top * PX,
                          height: height * PX,
                          borderLeft: course ? `2px solid ${course.color}` : undefined,
                        }}
                      >
                        <span
                          className={`w-full text-xs font-medium leading-tight text-ink/90 ${titleClamp}`}
                        >
                          {showMeta ? titleText : `${titleText} · ${timeText}`}
                        </span>
                        {showMeta && (
                          <span className="w-full truncate text-[11px] leading-tight text-muted tabular-nums">
                            {metaText}
                          </span>
                        )}
                        {showLabel && (
                          <span className="w-full truncate text-[11px] leading-tight text-ink/75">
                            {slot.label}
                          </span>
                        )}
                      </button>
                    )
                  })}
                {deadlines.map((task) => {
                  const local = new Date(task.deadline)
                  const minute = Math.min(
                    Math.max(local.getHours() * 60 + local.getMinutes(), START),
                    END - 20,
                  )
                  const isExam = task.type === 'exam'
                  const isQuiz = task.type === 'quiz'
                  const tip = `${t(`tasks.deadlineByType.${task.type}`)}: ${task.title} · ${formatTime(
                    `${String(local.getHours()).padStart(2, '0')}:${String(local.getMinutes()).padStart(2, '0')}`,
                    timeFormat,
                  )}`
                  if (isExam || isQuiz) {
                    return (
                      <div
                        key={`dl-${task.id}`}
                        title={tip}
                        className={`pointer-events-none absolute inset-x-0.5 z-10 border-t-2 ${
                          isExam ? 'border-danger' : 'border-warn'
                        }`}
                        style={{ top: (minute - START) * PX }}
                      >
                        <span
                          className={`inline-flex max-w-full items-center gap-1 rounded-b-sm px-1.5 py-0.5 text-[11px] font-medium leading-tight ring-1 ring-surface ${
                            isExam ? 'bg-danger-soft text-danger' : 'bg-warn-soft text-warn'
                          }`}
                        >
                          {isExam ? (
                            <CalendarClock
                              size={11}
                              strokeWidth={1.75}
                              className="shrink-0"
                              aria-hidden
                            />
                          ) : (
                            <ClipboardCheck
                              size={11}
                              strokeWidth={1.75}
                              className="shrink-0"
                              aria-hidden
                            />
                          )}
                          <span className="truncate">{task.title}</span>
                        </span>
                      </div>
                    )
                  }
                  return (
                    <div
                      key={`dl-${task.id}`}
                      title={tip}
                      className="pointer-events-none absolute inset-x-0.5 z-10 border-t border-dashed border-muted/70"
                      style={{ top: (minute - START) * PX }}
                    >
                      <span className="inline-flex max-w-full items-center gap-1 rounded-b-sm bg-surface/85 px-1 py-0.5 text-[11px] leading-tight text-muted">
                        <Flag size={10} strokeWidth={1.5} className="shrink-0" aria-hidden />
                        <span className="truncate">{task.title}</span>
                      </span>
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
                  const draft = s.draft // CHT-02: 'to' = new place, 'from' / 'skip' = old place
                  const movable = editable && s.status === 'planned' && !past && !draft
                  const task = tasks.find((x) => x.id === s.task_id)
                  const ignorePointer =
                    (draggingId !== null && draggingId !== s.id) ||
                    (resizing !== null && !isThisResizing)
                  return (
                    <button
                      key={`${s.id}-${draft ?? 'saved'}`}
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
                        draft === 'from' || draft === 'skip' ? 'opacity-40' : ''
                      } ${draft === 'to' ? 'border-2 border-dashed' : ''} ${
                        movable ? 'cursor-grab' : ''
                      } ${ignorePointer ? 'pointer-events-none' : ''}`}
                      style={{
                        top: top * PX,
                        height: Math.max(height * PX, 20),
                        background: `color-mix(in srgb, ${color} 18%, var(--color-surface))`,
                        borderLeft: draft === 'to' ? undefined : `3px solid ${color}`,
                        borderColor: draft === 'to' ? color : undefined,
                      }}
                    >
                      {draft && (
                        <span className="absolute right-1 top-0.5 rounded-sm bg-accent-soft px-1 text-[10px] font-semibold leading-tight text-accent">
                          {draft === 'to'
                            ? t('scheduleDraft.badge')
                            : draft === 'skip'
                              ? t('scheduleDraft.skipBadge')
                              : ''}
                        </span>
                      )}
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
                {iso === todayIso && nowMin >= START && nowMin < END && (
                  <div
                    aria-hidden
                    className="pointer-events-none absolute inset-x-0 z-30 flex items-center"
                    style={{ top: (nowMin - START) * PX }}
                  >
                    <span className="-ml-1 size-2 shrink-0 rounded-full bg-accent ring-2 ring-surface" />
                    <span className="h-0.5 flex-1 bg-accent" />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
      {editable && <p className="text-xs text-muted">{t('schedule.dragHint')}</p>}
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
  sessions: ShownSession[]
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
              <span
                key={`${s.id}-${s.draft ?? 'saved'}`}
                className={`flex items-center gap-1 truncate ${
                  s.draft === 'from' || s.draft === 'skip' ? 'opacity-40 line-through' : ''
                } ${s.draft === 'to' ? 'rounded-sm border border-dashed border-accent px-0.5' : ''}`}
              >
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
            {deadlines.map((x) => {
              const isExam = x.type === 'exam'
              const isQuiz = x.type === 'quiz'
              return (
                <span
                  key={x.id}
                  className={`flex items-center gap-1 truncate ${
                    isQuiz
                      ? 'font-medium text-warn'
                      : isExam
                        ? 'font-medium text-danger'
                        : 'text-danger'
                  }`}
                >
                  {isExam ? (
                    <CalendarClock size={10} strokeWidth={1.75} className="shrink-0" aria-hidden />
                  ) : isQuiz ? (
                    <ClipboardCheck size={10} strokeWidth={1.75} className="shrink-0" aria-hidden />
                  ) : (
                    <Flag size={10} strokeWidth={1.5} className="shrink-0" aria-hidden />
                  )}
                  <span className="truncate">{x.title}</span>
                </span>
              )
            })}
          </button>
        )
      })}
    </div>
  )
}

/** Session details: actions (SCH-06/10), move by keyboard (SCH-09), timer, delete. */
function SessionDialog({
  session,
  editable,
  onClose,
  tasks,
  courses,
}: Lookup & { session: StudySession | null; editable: boolean; onClose: () => void }) {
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
        body: {
          on_date: date,
          start: fromMinutes(startMin),
          end: fromMinutes(startMin + duration),
        },
      })
      setError(null)
    } catch (err) {
      setError(errorText(t, err))
    }
  }

  return (
    <Dialog
      open={session !== null}
      onClose={onClose}
      title={task?.title ?? ''}
      initialFocus="dialog"
    >
      {session && (
        <div className="flex flex-col gap-4">
          <p className="text-muted tabular-nums">
            {course && (
              <>
                <Link
                  to={`/courses/${course.id}`}
                  onClick={onClose}
                  className="font-medium text-ink hover:text-accent hover:underline"
                >
                  {course.code}
                </Link>
                {' · '}
              </>
            )}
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
          <SessionActions session={session} />
          {editable && session.status === 'planned' && (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                void move()
              }}
            >
              <DateInput
                label={t('schedule.moveDate')}
                value={date}
                onChange={setDate}
                className="w-40"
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
            {editable &&
              (confirmingDelete ? (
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
              ))}
          </div>
        </div>
      )}
    </Dialog>
  )
}

/** Edit course or label of a class/busy slot directly from the calendar (SCH-03). */
function SlotDialog({
  slot,
  courses,
  onClose,
}: {
  slot: FreeSlot | null
  courses: Course[]
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const update = useUpdateSlot()
  const [courseId, setCourseId] = useState('')
  const [label, setLabel] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (slot) {
      setCourseId(slot.course_id != null ? String(slot.course_id) : '')
      setLabel(slot.label ?? '')
      setError(null)
    }
  }, [slot])

  const isClass = slot?.kind === 'class'
  const selectableCourses = courses.filter((c) => !c.archived || c.id === slot?.course_id)
  const locale = i18n.language === 'vi' ? 'vi-VN' : 'en-GB'
  const whenText = slot
    ? slot.weekday != null
      ? t('freeTime.everyWeek', {
          day: addDays(startOfWeek(new Date()), slot.weekday).toLocaleDateString(locale, {
            weekday: 'long',
          }),
        })
      : parseDate(slot.on_date!).toLocaleDateString(locale, {
          weekday: 'long',
          day: 'numeric',
          month: 'long',
        })
    : ''

  async function save(e: React.FormEvent) {
    e.preventDefault()
    if (!slot) return
    setError(null)
    try {
      await update.mutateAsync({
        id: slot.id,
        body: isClass
          ? { course_id: courseId ? Number(courseId) : null, label: label.trim() || null }
          : { label: label.trim() || null },
      })
      onClose()
    } catch (err) {
      setError(errorText(t, err))
    }
  }

  return (
    <Dialog
      open={slot !== null}
      onClose={onClose}
      title={isClass ? t('freeTime.editClass') : t('freeTime.editBusy')}
    >
      {slot && (
        <form onSubmit={save} className="flex flex-col gap-4">
          <p className="text-sm text-muted tabular-nums">
            {whenText} · {formatTimeRange(slot.start, slot.end, timeFormat)}
          </p>
          {isClass && (
            <Select
              label={t('freeTime.course')}
              value={courseId}
              onChange={(e) => setCourseId(e.target.value)}
            >
              <option value="">{t('freeTime.courseGeneric')}</option>
              {selectableCourses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} — {c.name}
                </option>
              ))}
            </Select>
          )}
          <Field
            label={t('freeTime.label')}
            placeholder={
              isClass ? t('freeTime.classLabelPlaceholder') : t('freeTime.busyLabelPlaceholder')
            }
            maxLength={120}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
          />
          {slot.weekday != null && <p className="text-xs text-muted">{t('freeTime.weeklyNote')}</p>}
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" disabled={update.isPending}>
              {t('schedule.move')}
            </Button>
          </div>
        </form>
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
      setError(errorText(t, err))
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
        <DateInput label={t('schedule.sessionDate')} value={date} onChange={setDate} required />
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
