import { AlertTriangle, Check, Clock, Flame, Play, Plus } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useMe } from '../../api/hooks/auth'
import {
  useCreateTask,
  useGeneratePlan,
  useNextSuggestion,
  useParseTasks,
  useTasks,
  useToday,
  type ActionCard,
  type StudyPlan,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import { useWeekProgress } from '../../api/hooks/progress'
import { useCourses, type Course } from '../../api/hooks/settings'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { Flashcards } from '../../components/Flashcards'
import { MockExamHint } from '../../components/MockExamHint'
import { Readiness } from '../../components/Readiness'
import { MascotCard } from '../../components/MascotCard'
import { SessionActions } from '../../components/cards/SessionActions'
import { TaskConfirmCard } from '../../components/cards/TaskConfirmCard'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Chip, Select } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { DateTimeInput24 } from '../../components/ui/TimeInput'
import {
  addDays,
  countdown,
  dateTime,
  formatTimeRange,
  fromLocalInput,
  isoDate,
  toLocalInput,
  toMinutes,
  useTimeFormat,
} from '../../lib/dates'
import { startFocus, useFocus } from '../../lib/focusTimer'
import type { Model } from '../../api/client'
import { errorText } from '../../lib/apiError'

const DISMISS_KEY = 'studymate.dismissedRisks'

function readDismissed(): number[] {
  try {
    return JSON.parse(localStorage.getItem(DISMISS_KEY) ?? '[]') as number[]
  } catch {
    return []
  }
}

/** Dashboard: today, deadlines, study-now, risk banner, quick add, streak, exam readiness
 * (DSH-01..06, PRG-05). */
export default function DashboardPage() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const { data: user } = useMe()
  const today = useToday()
  const { data: courses = [] } = useCourses()
  const { data: tasks = [] } = useTasks()
  const generate = useGeneratePlan()
  const [preview, setPreview] = useState<StudyPlan | null>(null)
  const [dismissed, setDismissed] = useState<number[]>(readDismissed)
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 60_000)
    return () => window.clearInterval(id)
  }, [])
  const course = (id: number) => courses.find((c) => c.id === id)
  const taskTitle = (id: number) => tasks.find((x) => x.id === id)?.title ?? ''

  async function makePlan() {
    setPreview(await generate.mutateAsync())
  }

  function ignore(taskId: number) {
    const next = [...dismissed, taskId]
    setDismissed(next)
    try {
      localStorage.setItem(DISMISS_KEY, JSON.stringify(next))
    } catch {
      // storage blocked: the banner just comes back next visit
    }
  }

  const risky = (today.data?.deadlines ?? []).filter(
    (d) => d.risk === 'red' && !dismissed.includes(d.task_id),
  )
  const todaySessions = today.data?.sessions ?? []
  const todayDoneCount = todaySessions.filter((s) => s.status === 'done').length
  const todayPlannedMinutes = todaySessions.reduce(
    (sum, s) => sum + Math.max(0, toMinutes(s.end) - toMinutes(s.start)),
    0,
  )
  const todayActualMinutes = todaySessions.reduce((sum, s) => {
    if (s.status === 'done') {
      return sum + (s.actual_minutes ?? Math.max(0, toMinutes(s.end) - toMinutes(s.start)))
    }
    if (s.status === 'partial') return sum + (s.actual_minutes ?? 0)
    return sum
  }, 0)
  const todayIso = isoDate(now)
  const nowMinutes = now.getHours() * 60 + now.getMinutes()

  return (
    <section className="flex flex-col gap-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">
          {t('dashboard.greeting', { name: user?.name ?? '' })}
        </h1>
        <p className="text-muted">
          {now.toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
            weekday: 'long',
            day: 'numeric',
            month: 'long',
          })}
        </p>
      </header>

      {risky.map((d) => (
        <div
          key={d.task_id}
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-md bg-danger-soft px-4 py-3"
        >
          <AlertTriangle size={18} strokeWidth={1.5} className="text-danger" aria-hidden />
          <p className="min-w-0 flex-1 text-danger">
            {t('dashboard.risk', {
              title: d.title,
              need: d.hours_left.toFixed(1),
              free: d.free_hours_before_deadline.toFixed(1),
            })}
          </p>
          <Button variant="secondary" className="h-8" onClick={makePlan}>
            {t('dashboard.replan')}
          </Button>
          <Button variant="ghost" className="h-8" onClick={() => ignore(d.task_id)}>
            {t('dashboard.ignore')}
          </Button>
        </div>
      ))}

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="flex flex-col gap-8">
          <StudyNow onPlan={makePlan} tasks={tasks} courses={courses} sessions={todaySessions} />
          <MockExamHint />

          <section aria-labelledby="today-h" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="today-h" className="text-lg font-semibold">
                {t('dashboard.today')}
              </h2>
              {todaySessions.length > 0 && (
                <p className="text-sm text-muted tabular-nums">
                  {t('dashboard.todaySummary', {
                    done: todayDoneCount,
                    total: todaySessions.length,
                    doneHours: (todayActualMinutes / 60).toFixed(1),
                    plannedHours: (todayPlannedMinutes / 60).toFixed(1),
                  })}
                </p>
              )}
            </div>
            {today.isLoading && <Loading />}
            {today.isError && <ErrorState onRetry={() => void today.refetch()} />}
            {today.data && today.data.sessions.length === 0 && (
              <EmptyState
                title={t('dashboard.noSessions')}
                body={
                  today.data.has_plan ? t('dashboard.noSessionsBody') : t('dashboard.noPlanBody')
                }
                action={
                  <Button onClick={makePlan} disabled={generate.isPending}>
                    {t('dashboard.generate')}
                  </Button>
                }
              />
            )}
            <ul className="flex flex-col gap-2">
              {today.data?.sessions.map((s) => {
                const task = tasks.find((x) => x.id === s.task_id)
                const c = task ? course(task.course_id) : undefined
                const isActive =
                  s.status === 'planned' &&
                  s.on_date === todayIso &&
                  nowMinutes >= toMinutes(s.start) &&
                  nowMinutes < toMinutes(s.end)
                return (
                  <li
                    key={s.id}
                    className={`flex flex-wrap items-center gap-4 rounded-md bg-surface-2 px-4 py-3 ${
                      s.status !== 'planned' ? 'opacity-70' : ''
                    }`}
                  >
                    <span
                      aria-hidden
                      className="h-10 w-1 rounded-full"
                      style={{ background: c?.color ?? 'var(--color-accent)' }}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate font-medium">{taskTitle(s.task_id)}</p>
                        {isActive && <Chip tone="accent">{t('dashboard.sessionNow')}</Chip>}
                      </div>
                      <p className="text-sm text-muted tabular-nums">
                        {c && (
                          <>
                            <Link
                              to={`/courses/${c.id}`}
                              className="hover:text-accent hover:underline"
                            >
                              {c.code}
                            </Link>
                            {' · '}
                          </>
                        )}
                        {formatTimeRange(s.start, s.end, timeFormat)}
                      </p>
                    </div>
                    <SessionActions session={s} />
                  </li>
                )
              })}
            </ul>
          </section>

          <QuickAdd courses={courses} />
        </div>

        <aside className="flex flex-col gap-8">
          <MascotCard />
          <Streak />
          <Readiness />
          <Flashcards />
          <section aria-labelledby="deadlines-h" className="flex flex-col gap-3">
            <h2 id="deadlines-h" className="text-lg font-semibold">
              {t('dashboard.deadlines')}
            </h2>
            {today.data && today.data.deadlines.length === 0 && (
              <p className="text-muted">{t('dashboard.noDeadlines')}</p>
            )}
            <ul className="flex flex-col gap-2">
              {today.data?.deadlines.map((d) => {
                const left = countdown(d.deadline)
                const tone = d.risk === 'red' ? 'danger' : d.risk === 'amber' ? 'warn' : 'ok'
                const task = tasks.find((x) => x.id === d.task_id)
                const accentBorder =
                  task?.type === 'exam'
                    ? 'border-l-3 border-danger'
                    : task?.type === 'quiz'
                      ? 'border-l-3 border-warn'
                      : ''
                return (
                  <li
                    key={d.task_id}
                    className={`flex flex-col gap-2 rounded-md bg-surface-2 p-3 ${accentBorder}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="min-w-0 font-medium">{d.title}</p>
                      <Chip tone={tone}>{t(`dashboard.riskLevel.${d.risk}`)}</Chip>
                    </div>
                    <p className="text-sm text-muted tabular-nums">
                      {course(d.course_id) && (
                        <Link
                          to={`/courses/${d.course_id}`}
                          className="hover:text-accent hover:underline"
                        >
                          {course(d.course_id)?.code}
                        </Link>
                      )}
                      {task ? ` · ${t(`tasks.deadlineByType.${task.type}`)}` : ''} ·{' '}
                      {dateTime(d.deadline, i18n.language, timeFormat)} ·{' '}
                      {t('dashboard.countdown', left)}
                    </p>
                    <div
                      role="progressbar"
                      aria-label={t('dashboard.percentDone')}
                      aria-valuenow={Math.round(d.percent_done)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="h-1.5 overflow-hidden rounded-full bg-surface-3"
                    >
                      <div
                        className="h-full rounded-full bg-accent"
                        style={{ width: `${d.percent_done}%` }}
                      />
                    </div>
                  </li>
                )
              })}
            </ul>
          </section>
        </aside>
      </div>

      <Dialog
        open={preview !== null}
        onClose={() => setPreview(null)}
        title={t('plan.previewTitle')}
        wide
      >
        {preview && (
          <PlanPreview
            plan={preview}
            onDone={() => setPreview(null)}
            onCancel={() => setPreview(null)}
          />
        )}
      </Dialog>
    </section>
  )
}

/** "What should I study now?" (DSH-03). */
function StudyNow({
  onPlan,
  tasks,
  courses,
  sessions,
}: {
  onPlan: () => void
  tasks: Task[]
  courses: Course[]
  sessions: StudySession[]
}) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const { data } = useNextSuggestion()
  const focus = useFocus()
  if (!data || data.kind === 'nothing') return null
  const task = tasks.find((x) => x.id === data.task_id)
  const session =
    data.session_id != null ? sessions.find((s) => s.id === data.session_id) : undefined
  const course = task ? courses.find((c) => c.id === task.course_id) : undefined
  const hoursLeft = task ? Math.max(task.est_hours - task.hours_done, 0) : null
  const isFocusingThis = Boolean(
    focus &&
    ((session && focus.sessionId === session.id) ||
      (!session && task && focus.sessionId === null && focus.title === task.title)),
  )

  return (
    <section
      aria-labelledby="now-h"
      className="flex flex-col gap-2.5 rounded-md bg-accent-soft p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="now-h" className="text-sm font-medium text-accent">
          {t('dashboard.studyNow')}
        </h2>
        {course && data.kind !== 'plan' && (
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted">
            <span
              aria-hidden
              className="size-2 rounded-full"
              style={{ background: course.color }}
            />
            {course.code}
          </span>
        )}
      </div>
      {data.kind === 'plan' ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="flex-1">{t('dashboard.nowPlan')}</p>
          <Button onClick={onPlan}>{t('dashboard.generate')}</Button>
        </div>
      ) : (
        <>
          <p className="text-lg font-semibold">{task?.title}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted tabular-nums">
            {session && (
              <span className="inline-flex items-center gap-1 text-ink">
                <Clock size={14} strokeWidth={1.5} aria-hidden />
                {formatTimeRange(session.start, session.end, timeFormat)}
              </span>
            )}
            {task && (
              <span>
                {t(`tasks.deadlineByType.${task.type}`)}:{' '}
                {dateTime(task.deadline, i18n.language, timeFormat)} ·{' '}
                {t('dashboard.countdown', countdown(task.deadline))}
              </span>
            )}
            {hoursLeft !== null && hoursLeft > 0 && (
              <span>{t('dashboard.nowHoursLeft', { hours: hoursLeft.toFixed(1) })}</span>
            )}
          </div>
          <p className="text-sm text-muted">
            {data.kind === 'outside_free_time'
              ? t('dashboard.nowOutside')
              : data.kind === 'session'
                ? t('dashboard.nowSession')
                : t('dashboard.nowTask')}
          </p>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            {task && (
              <Button
                className="h-9 gap-1.5 px-3.5"
                disabled={isFocusingThis}
                onClick={() => startFocus(session?.id ?? null, task.title)}
              >
                <Play size={14} strokeWidth={1.5} aria-hidden />
                {isFocusingThis ? t('dashboard.focusingNow') : t('dashboard.startFocus')}
              </Button>
            )}
            <Link
              to="/schedule"
              className="text-sm font-medium text-accent underline-offset-4 hover:underline"
            >
              {t('dashboard.openSchedule')}
            </Link>
          </div>
        </>
      )}
    </section>
  )
}

const TASK_TYPES = ['assignment', 'lab', 'quiz', 'exam', 'self_study'] as const
const TASK_PRIORITIES = ['low', 'normal', 'high'] as const

function defaultQuickDeadline(daysAhead = 7): string {
  const due = addDays(new Date(), daysAhead)
  due.setHours(23, 59, 0, 0)
  return toLocalInput(due)
}

/** Quick add: one sentence → AI-parsed confirm card; a form for students who prefer it (DSH-05). */
function QuickAdd({ courses }: { courses: Course[] }) {
  const { t } = useTranslation()
  const parse = useParseTasks()
  const create = useCreateTask()
  const [text, setText] = useState('')
  const [card, setCard] = useState<ActionCard | null>(null)
  const [open, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [courseId, setCourseId] = useState<number>(0)
  const [type, setType] = useState<Task['type']>('assignment')
  const [deadline, setDeadline] = useState(() => defaultQuickDeadline(7))
  const [estHours, setEstHours] = useState('')
  const [priority, setPriority] = useState<Task['priority']>('normal')
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const effectiveCourseId = courses.some((c) => c.id === courseId)
    ? courseId
    : (courses[0]?.id ?? 0)
  const payload = card?.payload as
    { tasks: Model<'TaskCreate'>[]; warnings: string[]; question: string | null } | undefined

  async function onParse(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setSaved(false)
    setCard(await parse.mutateAsync({ text }))
  }

  function openForm() {
    setError(null)
    setSaved(false)
    setDeadline(defaultQuickDeadline(7))
    setOpen(true)
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!title.trim() || !effectiveCourseId) return
    setError(null)
    try {
      await create.mutateAsync({
        course_id: effectiveCourseId,
        title: title.trim(),
        type,
        deadline: fromLocalInput(deadline),
        est_hours: estHours === '' ? null : Number(estHours),
        priority,
        optional: false,
      })
      setTitle('')
      setEstHours('')
      setOpen(false)
      setSaved(true)
    } catch (err) {
      setError(errorText(t, err))
    }
  }

  return (
    <section aria-labelledby="quick-h" className="flex flex-col gap-3">
      <h2 id="quick-h" className="text-lg font-semibold">
        {t('dashboard.quickAdd')}
      </h2>
      <form onSubmit={onParse} className="flex gap-2">
        <label className="min-w-0 flex-1">
          <span className="sr-only">{t('dashboard.quickAdd')}</span>
          <input
            value={text}
            onChange={(e) => {
              setText(e.target.value)
              if (saved) setSaved(false)
            }}
            maxLength={500}
            placeholder={t('dashboard.quickAddPlaceholder')}
            className="h-10 w-full rounded-md border border-line bg-surface px-3 placeholder:text-muted"
          />
        </label>
        <Button type="submit" variant="secondary" disabled={parse.isPending || !text.trim()}>
          {t('dashboard.quickAddButton')}
        </Button>
      </form>
      {courses.length > 0 ? (
        <button
          type="button"
          onClick={openForm}
          className="pressable flex items-center gap-1.5 self-start rounded-md text-sm font-medium text-accent underline-offset-4 hover:underline"
        >
          <Plus size={15} strokeWidth={1.5} aria-hidden />
          {t('dashboard.quickAddForm')}
        </button>
      ) : (
        <p className="text-sm text-muted">
          {t('tasks.needCourse')}{' '}
          <Link
            to="/settings"
            className="font-medium text-accent underline-offset-4 hover:underline"
          >
            {t('nav.settings')}
          </Link>
        </p>
      )}
      {parse.isError && <ErrorState message={errorText(t, parse.error)} />}
      {payload?.question && <p className="rounded-md bg-surface-2 px-4 py-3">{payload.question}</p>}
      {payload && payload.tasks.length > 0 && (
        <TaskConfirmCard
          key={JSON.stringify(payload.tasks)}
          tasks={payload.tasks}
          warnings={payload.warnings}
          onSaved={() => setText('')}
          onCancel={() => setCard(null)}
        />
      )}
      {saved && (
        <p
          role="status"
          className="flex items-center gap-2 rounded-md bg-ok-soft px-3 py-2 text-sm text-ok"
        >
          <Check size={15} strokeWidth={1.5} aria-hidden />
          {t('tasks.saved', { count: 1 })}
        </p>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title={t('tasks.addTitle')}>
        <form onSubmit={onSubmit} className="flex flex-col gap-3">
          <Field
            label={t('tasks.title')}
            required
            maxLength={120}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Select
              label={t('tasks.course')}
              value={effectiveCourseId}
              onChange={(e) => setCourseId(Number(e.target.value))}
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} · {c.name}
                </option>
              ))}
            </Select>
            <Select
              label={t('tasks.type')}
              value={type}
              onChange={(e) => setType(e.target.value as Task['type'])}
            >
              {TASK_TYPES.map((item) => (
                <option key={item} value={item}>
                  {t(`tasks.types.${item}`)}
                </option>
              ))}
            </Select>
          </div>
          <div className="flex flex-col gap-1.5">
            <DateTimeInput24
              label={t(`tasks.deadlineByType.${type}`)}
              value={deadline}
              onChange={(v) => v && setDeadline(v)}
            />
            <div className="flex flex-wrap gap-1.5">
              {[1, 3, 7].map((days) => (
                <button
                  key={days}
                  type="button"
                  onClick={() => setDeadline(defaultQuickDeadline(days))}
                  className="pressable rounded-md bg-surface-2 px-2 py-0.5 text-xs text-muted hover:bg-surface-3 hover:text-ink"
                >
                  {days === 1
                    ? t('dashboard.quickPresetTomorrow')
                    : t('dashboard.quickPresetDays', { count: days })}
                </button>
              ))}
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field
              label={t('tasks.hours')}
              hint={t('tasks.hoursHint')}
              type="number"
              min={0.5}
              max={100}
              step={0.5}
              value={estHours}
              onChange={(e) => setEstHours(e.target.value)}
            />
            <Select
              label={t('tasks.priority')}
              value={priority}
              onChange={(e) => setPriority(e.target.value as Task['priority'])}
            >
              {TASK_PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {t(`tasks.priorities.${p}`)}
                </option>
              ))}
            </Select>
          </div>
          {error && (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          )}
          <div className="mt-1 flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" disabled={create.isPending || !title.trim()}>
              {t('tasks.save')}
            </Button>
          </div>
        </form>
      </Dialog>
    </section>
  )
}

/** Streak and weekly ring: hours done vs planned, no shaming (DSH-06). */
function Streak() {
  const { t } = useTranslation()
  const { data } = useWeekProgress(null)
  if (!data || !data.has_data) return null
  const planned = data.days.reduce((sum, d) => sum + d.planned_minutes, 0)
  const actual = data.days.reduce((sum, d) => sum + d.actual_minutes, 0)
  const ratio = planned ? Math.min(actual / planned, 1) : 0
  const r = 26
  const circumference = 2 * Math.PI * r
  return (
    <section
      aria-label={t('dashboard.week')}
      className="flex items-center gap-4 rounded-md bg-surface-2 p-4"
    >
      <svg
        width="64"
        height="64"
        viewBox="0 0 64 64"
        role="img"
        aria-label={t('dashboard.ring', {
          done: (actual / 60).toFixed(1),
          planned: (planned / 60).toFixed(1),
        })}
      >
        <circle cx="32" cy="32" r={r} fill="none" stroke="var(--color-surface-3)" strokeWidth="6" />
        <circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke="var(--color-accent)"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - ratio)}
          transform="rotate(-90 32 32)"
        />
      </svg>
      <div className="flex flex-col gap-0.5">
        <p className="font-medium tabular-nums">
          {t('dashboard.ring', {
            done: (actual / 60).toFixed(1),
            planned: (planned / 60).toFixed(1),
          })}
        </p>
        {data.streak_days > 0 && (
          <p className="flex items-center gap-1 text-sm text-muted">
            <Flame size={14} strokeWidth={1.5} aria-hidden />
            {t('dashboard.streak', { count: data.streak_days })}
          </p>
        )}
      </div>
    </section>
  )
}
