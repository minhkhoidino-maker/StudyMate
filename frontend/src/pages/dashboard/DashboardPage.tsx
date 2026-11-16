import { AlertTriangle, Flame } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useMe } from '../../api/hooks/auth'
import {
  useGeneratePlan,
  useNextSuggestion,
  useParseTasks,
  useTasks,
  useToday,
  type ActionCard,
  type StudyPlan,
} from '../../api/hooks/planner'
import { useWeekProgress } from '../../api/hooks/progress'
import { useCourses } from '../../api/hooks/settings'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { Flashcards } from '../../components/Flashcards'
import { MockExamHint } from '../../components/MockExamHint'
import { Readiness } from '../../components/Readiness'
import { MascotCard } from '../../components/MascotCard'
import { SessionActions } from '../../components/cards/SessionActions'
import { TaskConfirmCard } from '../../components/cards/TaskConfirmCard'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { countdown, dateTime, formatTimeRange, useTimeFormat } from '../../lib/dates'
import type { Model } from '../../api/client'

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

  return (
    <section className="flex flex-col gap-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">
          {t('dashboard.greeting', { name: user?.name ?? '' })}
        </h1>
        <p className="text-muted">
          {new Date().toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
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
          <StudyNow onPlan={makePlan} />
          <MockExamHint />

          <section aria-labelledby="today-h" className="flex flex-col gap-3">
            <h2 id="today-h" className="text-lg font-semibold">
              {t('dashboard.today')}
            </h2>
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
                      <p className="truncate font-medium">{taskTitle(s.task_id)}</p>
                      <p className="text-sm text-muted tabular-nums">
                        {c?.code} · {formatTimeRange(s.start, s.end, timeFormat)}
                      </p>
                    </div>
                    <SessionActions session={s} />
                  </li>
                )
              })}
            </ul>
          </section>

          <QuickAdd />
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
                return (
                  <li key={d.task_id} className="flex flex-col gap-2 rounded-md bg-surface-2 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <p className="min-w-0 font-medium">{d.title}</p>
                      <Chip tone={tone}>{t(`dashboard.riskLevel.${d.risk}`)}</Chip>
                    </div>
                    <p className="text-sm text-muted tabular-nums">
                      {course(d.course_id)?.code} · {dateTime(d.deadline, i18n.language, timeFormat)} ·{' '}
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
function StudyNow({ onPlan }: { onPlan: () => void }) {
  const { t } = useTranslation()
  const { data } = useNextSuggestion()
  const { data: tasks = [] } = useTasks()
  if (!data || data.kind === 'nothing') return null
  const task = tasks.find((x) => x.id === data.task_id)
  return (
    <section aria-labelledby="now-h" className="flex flex-col gap-2 rounded-md bg-accent-soft p-5">
      <h2 id="now-h" className="text-sm font-medium text-accent">
        {t('dashboard.studyNow')}
      </h2>
      {data.kind === 'plan' ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="flex-1">{t('dashboard.nowPlan')}</p>
          <Button onClick={onPlan}>{t('dashboard.generate')}</Button>
        </div>
      ) : (
        <>
          <p className="text-lg font-semibold">{task?.title}</p>
          <p className="text-sm text-muted">
            {data.kind === 'outside_free_time'
              ? t('dashboard.nowOutside')
              : data.kind === 'session'
                ? t('dashboard.nowSession')
                : t('dashboard.nowTask')}
          </p>
          <Link to="/schedule" className="text-sm font-medium text-accent">
            {t('dashboard.openSchedule')}
          </Link>
        </>
      )}
    </section>
  )
}

/** Quick add: one sentence → parsed confirm card (DSH-05). */
function QuickAdd() {
  const { t } = useTranslation()
  const parse = useParseTasks()
  const [text, setText] = useState('')
  const [card, setCard] = useState<ActionCard | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setCard(await parse.mutateAsync({ text }))
  }

  const payload = card?.payload as
    { tasks: Model<'TaskCreate'>[]; warnings: string[]; question: string | null } | undefined

  return (
    <section aria-labelledby="quick-h" className="flex flex-col gap-3">
      <h2 id="quick-h" className="text-lg font-semibold">
        {t('dashboard.quickAdd')}
      </h2>
      <form onSubmit={onSubmit} className="flex gap-2">
        <label className="flex-1">
          <span className="sr-only">{t('dashboard.quickAdd')}</span>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            placeholder={t('dashboard.quickAddPlaceholder')}
            className="h-10 w-full rounded-md border border-line bg-surface px-3 placeholder:text-muted"
          />
        </label>
        <Button type="submit" variant="secondary" disabled={parse.isPending || !text.trim()}>
          {t('dashboard.quickAddButton')}
        </Button>
      </form>
      {parse.isError && <ErrorState message={parse.error.message} />}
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
