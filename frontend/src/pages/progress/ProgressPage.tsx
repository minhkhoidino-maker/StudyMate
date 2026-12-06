import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useMe } from '../../api/hooks/auth'
import { useAttempts, useExams, type Attempt } from '../../api/hooks/exams'
import { useSessions, useTasks, type StudySession, type Task } from '../../api/hooks/planner'
import {
  useCourseProgress,
  useTopicMastery,
  useWeekProgress,
  type CourseProgress,
  type TopicMastery,
  type WeekProgress,
} from '../../api/hooks/progress'
import { Chip } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { addDays, isoDate, parseDate, startOfWeek } from '../../lib/dates'
import { buildWeeklyReport, type WeeklyInsight } from '../../lib/weeklyReport'

/** Progress: planned vs actual, topic mastery, course progress, weekly report (PRG-01..04). */
export default function ProgressPage() {
  const { t, i18n } = useTranslation()
  const [currentMonday] = useState(() => startOfWeek(new Date()))
  const [monday, setMonday] = useState(() => startOfWeek(new Date()))
  const weekStart = isoDate(monday)
  const weekEnd = isoDate(addDays(monday, 6))
  const prevWeekStart = isoDate(addDays(monday, -7))
  const isThisWeek = weekStart === isoDate(currentMonday)

  const { data: user } = useMe()
  const week = useWeekProgress(weekStart)
  const prevWeek = useWeekProgress(prevWeekStart)
  const sessions = useSessions(weekStart, weekEnd)
  const tasks = useTasks()
  const exams = useExams()
  const attempts = useAttempts()
  const topics = useTopicMastery()
  const courses = useCourseProgress()

  const fmt = (d: Date) =>
    d.toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
      day: 'numeric',
      month: 'short',
    })

  return (
    <section className="flex flex-col gap-10">
      <h1 className="text-2xl font-semibold tracking-tight">{t('pages.progress')}</h1>

      <section aria-labelledby="hours-h" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="hours-h" className="text-lg font-semibold">
            {t('progress.hoursTitle')}
          </h2>
          <div className="flex items-center gap-1">
            {!isThisWeek && (
              <button
                type="button"
                onClick={() => setMonday(startOfWeek(new Date()))}
                className="pressable mr-1 h-8 rounded-md bg-surface-2 px-2.5 text-xs font-medium text-ink hover:bg-surface-3"
              >
                {t('progress.thisWeek')}
              </button>
            )}
            <button
              type="button"
              aria-label={t('schedule.previous')}
              onClick={() => setMonday((m) => addDays(m, -7))}
              className="pressable grid size-8 place-items-center rounded-md hover:bg-surface-2"
            >
              <ChevronLeft size={16} strokeWidth={1.5} aria-hidden />
            </button>
            <span className="w-36 text-center text-sm tabular-nums">
              {fmt(monday)} – {fmt(addDays(monday, 6))}
            </span>
            <button
              type="button"
              aria-label={t('schedule.next')}
              onClick={() => setMonday((m) => addDays(m, 7))}
              className="pressable grid size-8 place-items-center rounded-md hover:bg-surface-2"
            >
              <ChevronRight size={16} strokeWidth={1.5} aria-hidden />
            </button>
          </div>
        </div>
        {week.isLoading && <Loading />}
        {week.isError && <ErrorState onRetry={() => void week.refetch()} />}
        {week.data && !week.data.has_data && (
          <EmptyState title={t('progress.noWeekData')} body={t('progress.noWeekDataBody')} />
        )}
        {week.data?.has_data && (
          <>
            <WeekChart week={week.data} />
            <WeeklyReport
              week={week.data}
              prevWeek={prevWeek.data}
              sessions={sessions.data ?? []}
              tasks={tasks.data ?? []}
              courses={courses.data ?? []}
              attempts={attempts.data ?? []}
              topics={topics.data ?? []}
              weeklyTargetHours={user?.weekly_target_hours}
              rangeLabel={`${fmt(monday)} – ${fmt(addDays(monday, 6))}`}
            />
          </>
        )}
      </section>

      <section aria-labelledby="topics-h" className="flex flex-col gap-4">
        <h2 id="topics-h" className="text-lg font-semibold">
          {t('progress.topicsTitle')}
        </h2>
        {topics.isLoading && <Loading />}
        {topics.isError && <ErrorState onRetry={() => void topics.refetch()} />}
        {topics.data?.length === 0 && (
          <EmptyState title={t('progress.noTopics')} body={t('progress.noTopicsBody')} />
        )}
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {topics.data?.map((x) => {
            const pct = x.accuracy === null ? null : Math.round(x.accuracy * 100)
            const tone =
              pct === null
                ? 'bg-surface-2'
                : pct < 50
                  ? 'bg-danger-soft'
                  : pct < 75
                    ? 'bg-warn-soft'
                    : 'bg-ok-soft'
            return (
              <li key={x.topic} className={`flex flex-col gap-1 rounded-md p-4 ${tone}`}>
                <span className="font-medium">{x.topic}</span>
                <span className="text-sm tabular-nums text-muted">
                  {pct === null
                    ? t('progress.needMore', { count: x.total })
                    : t('progress.accuracy', { pct, total: x.total })}
                </span>
                <Link
                  to={`/chat?prompt=${encodeURIComponent(t('progress.practicePrompt', { topic: x.topic }))}`}
                  className="text-sm font-medium text-accent"
                >
                  {t('progress.practice')}
                </Link>
              </li>
            )
          })}
        </ul>
      </section>

      <section aria-labelledby="courses-h" className="flex flex-col gap-4">
        <h2 id="courses-h" className="text-lg font-semibold">
          {t('progress.coursesTitle')}
        </h2>
        {courses.isLoading && <Loading />}
        {courses.isError && <ErrorState onRetry={() => void courses.refetch()} />}
        {courses.data?.length === 0 && <p className="text-muted">{t('progress.noCourses')}</p>}
        {courses.data && courses.data.length > 0 && (
          <CoursesProgressBreakdown
            courses={courses.data}
            exams={exams.data ?? []}
            attempts={attempts.data ?? []}
          />
        )}
      </section>
    </section>
  )
}

type PaceTone = 'ok' | 'warn' | 'muted'

function coursePace(c: CourseProgress): { key: 'unscheduled' | 'notStarted' | 'onTrack' | 'behind'; tone: PaceTone } {
  if (c.hours_planned <= 0) return { key: 'unscheduled', tone: 'muted' }
  if (c.hours_done <= 0) return { key: 'notStarted', tone: 'muted' }
  if (c.hours_done / c.hours_planned >= 0.75) return { key: 'onTrack', tone: 'ok' }
  return { key: 'behind', tone: 'warn' }
}

function paceBadgeClass(tone: PaceTone): string {
  if (tone === 'ok') return 'bg-ok-soft text-ok'
  if (tone === 'warn') return 'bg-warn-soft text-warn'
  return 'bg-surface-3 text-muted'
}

/** Stacked study-time distribution + aligned per-course progress rows linking to /courses/:id (PRG-03). */
function CoursesProgressBreakdown({
  courses,
  exams,
  attempts,
}: {
  courses: CourseProgress[]
  exams: Array<{ id: number; course_id?: number | null }>
  attempts: Attempt[]
}) {
  const { t } = useTranslation()
  const totalDone = courses.reduce((sum, c) => sum + c.hours_done, 0)

  const examAvgByCourse = useMemo(() => {
    const examToCourse = new Map<number, number>()
    for (const e of exams) {
      if (e.course_id != null) examToCourse.set(e.id, e.course_id)
    }
    const sums = new Map<number, { sum: number; count: number }>()
    for (const a of attempts) {
      if (typeof a.score !== 'number') continue
      const cid = examToCourse.get(a.exam_id)
      if (cid == null) continue
      const cur = sums.get(cid) ?? { sum: 0, count: 0 }
      cur.sum += a.score
      cur.count += 1
      sums.set(cid, cur)
    }
    const avg = new Map<number, number>()
    for (const [cid, { sum, count }] of sums) {
      avg.set(cid, Math.round(sum / count))
    }
    return avg
  }, [exams, attempts])

  const fmtHourValue = (h: number) => (Number.isInteger(h) ? String(h) : h.toFixed(1))

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <div className="flex items-baseline justify-between gap-2 text-xs">
          <span className="text-muted">{t('progress.timeDistribution')}</span>
          <span className="font-medium text-ink tabular-nums">
            {t('progress.totalHours', { hours: fmtHourValue(totalDone) })}
          </span>
        </div>
        <div
          aria-hidden
          className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full bg-surface-2"
        >
          {totalDone > 0 &&
            courses.map((c) => {
              const share = Math.round((c.hours_done / totalDone) * 100)
              if (share <= 0) return null
              return (
                <div
                  key={c.course_id}
                  title={`${c.code}: ${fmtHourValue(c.hours_done)}h (${share}%)`}
                  className="h-full first:rounded-l-full last:rounded-r-full"
                  style={{ width: `${share}%`, background: c.color }}
                />
              )
            })}
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {courses.map((c) => {
            const share = totalDone > 0 ? Math.round((c.hours_done / totalDone) * 100) : 0
            return (
              <span key={c.course_id} className="inline-flex items-center gap-1.5 tabular-nums">
                <span
                  aria-hidden
                  className="size-2 shrink-0 rounded-full"
                  style={{ background: c.color }}
                />
                <span>{c.code}</span>
                <span className="font-medium text-ink">{share}%</span>
              </span>
            )
          })}
        </div>
      </div>

      <ul className="divide-y divide-line overflow-hidden rounded-md bg-surface-2">
        {courses.map((c) => {
          const pct =
            c.hours_planned > 0 ? Math.min(100, Math.round((c.hours_done / c.hours_planned) * 100)) : 0
          const pace = coursePace(c)
          const examAvg = examAvgByCourse.get(c.course_id) ?? null
          return (
            <li key={c.course_id}>
              <Link
                to={`/courses/${c.course_id}`}
                className="grid grid-cols-1 items-center gap-y-2 px-4 py-3 transition-colors duration-(--dur-fast) hover:bg-surface-3 sm:grid-cols-[minmax(11rem,1.25fr)_minmax(9rem,1.5fr)_7.5rem_7rem_1.25rem] sm:gap-x-4"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span
                    aria-hidden
                    className="size-2.5 shrink-0 rounded-full"
                    style={{ background: c.color }}
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold leading-tight text-muted">{c.code}</div>
                    <div className="truncate text-sm font-medium text-ink">{c.name}</div>
                  </div>
                </div>

                <div className="min-w-0 space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs tabular-nums">
                    <span className="text-muted">
                      {t('progress.hours', {
                        done: fmtHourValue(c.hours_done),
                        total: fmtHourValue(c.hours_planned),
                      })}
                    </span>
                    <span className="font-medium text-ink">{pct}%</span>
                  </div>
                  <div aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-surface-3">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${pct}%`, background: c.color }}
                    />
                  </div>
                </div>

                <div className="whitespace-nowrap text-xs text-muted tabular-nums sm:text-right">
                  {examAvg !== null ? (
                    <>
                      {t('progress.examScoreLabel')}{' '}
                      <strong className="font-medium text-ink">{examAvg}%</strong>
                    </>
                  ) : (
                    t('progress.noExamAttempts')
                  )}
                </div>

                <div className="sm:flex sm:justify-end">
                  <span
                    className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${paceBadgeClass(pace.tone)}`}
                  >
                    {t(`progress.coursePace.${pace.key}`)}
                  </span>
                </div>

                <ArrowRight
                  size={15}
                  strokeWidth={1.5}
                  aria-hidden
                  className="hidden justify-self-end text-muted sm:inline"
                />
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** One question per chart: planned (surface-3) vs actual (accent) minutes per day (PRG-01). */
function WeekChart({ week }: { week: WeekProgress }) {
  const { t, i18n } = useTranslation()
  const max = Math.max(60, ...week.days.flatMap((d) => [d.planned_minutes, d.actual_minutes]))
  const H = 160
  return (
    <figure className="flex flex-col gap-2">
      <div className="flex h-44 items-end gap-3" role="img" aria-label={t('progress.chartLabel')}>
        {week.days.map((d) => (
          <div key={d.on_date} className="flex flex-1 flex-col items-center gap-1">
            <div className="flex w-full items-end justify-center gap-1" style={{ height: H }}>
              <div
                className="w-1/3 rounded-t-sm bg-surface-3"
                style={{ height: (d.planned_minutes / max) * H }}
                title={`${t('progress.planned')}: ${(d.planned_minutes / 60).toFixed(1)} h`}
              />
              <div
                className="w-1/3 rounded-t-sm bg-accent"
                style={{ height: (d.actual_minutes / max) * H }}
                title={`${t('progress.actual')}: ${(d.actual_minutes / 60).toFixed(1)} h`}
              />
            </div>
            <span className="text-xs text-muted">
              {parseDate(d.on_date).toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
                weekday: 'short',
              })}
            </span>
          </div>
        ))}
      </div>
      <figcaption className="flex gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm bg-surface-3" />
          {t('progress.planned')}
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm bg-accent" />
          {t('progress.actual')}
        </span>
      </figcaption>
      <table className="sr-only">
        <caption>{t('progress.chartLabel')}</caption>
        <tbody>
          {week.days.map((d) => (
            <tr key={d.on_date}>
              <th>{d.on_date}</th>
              <td>{d.planned_minutes}</td>
              <td>{d.actual_minutes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}

function fmtHours(minutes: number): string {
  const h = minutes / 60
  return Number.isInteger(h) ? String(h) : h.toFixed(1)
}

/** Detailed weekly report card powered by deterministic rules (PRG-04). */
function WeeklyReport({
  week,
  prevWeek,
  sessions,
  tasks,
  courses,
  attempts,
  topics,
  weeklyTargetHours,
  rangeLabel,
}: {
  week: WeekProgress
  prevWeek?: WeekProgress | null
  sessions: StudySession[]
  tasks: Task[]
  courses: CourseProgress[]
  attempts: Attempt[]
  topics: TopicMastery[]
  weeklyTargetHours?: number | null
  rangeLabel: string
}) {
  const { t, i18n } = useTranslation()
  const report = useMemo(
    () =>
      buildWeeklyReport({
        week,
        prevWeek,
        sessions,
        tasks,
        courses,
        attempts,
        topics,
        weeklyTargetHours,
      }),
    [week, prevWeek, sessions, tasks, courses, attempts, topics, weeklyTargetHours],
  )

  const statusTone =
    report.status === 'great'
      ? 'ok'
      : report.status === 'ok'
        ? 'accent'
        : report.status === 'low'
          ? 'warn'
          : 'neutral'

  const bestDayName = report.bestDay
    ? parseDate(report.bestDay.onDate).toLocaleDateString(
        i18n.language === 'vi' ? 'vi-VN' : 'en-GB',
        { weekday: 'long' },
      )
    : null

  const deltaLabel =
    report.deltaMinutes === null
      ? t('progress.reportDetail.noPrevWeek')
      : report.deltaMinutes === 0
        ? t('progress.reportDetail.sameAsLastWeek')
        : t(
            report.deltaMinutes > 0
              ? 'progress.reportDetail.vsLastWeekUp'
              : 'progress.reportDetail.vsLastWeekDown',
            { hours: fmtHours(Math.abs(report.deltaMinutes)) },
          )

  const renderInsight = (insight: WeeklyInsight, idx: number) => {
    switch (insight.kind) {
      case 'missed_sessions': {
        const text = insight.timeOfDay
          ? t('progress.reportDetail.insightMissedWindow', {
              count: insight.count,
              window: t(`progress.reportDetail.windows.${insight.timeOfDay}`),
            })
          : t('progress.reportDetail.insightMissed', { count: insight.count })
        return (
          <li key={`missed-${idx}`} className="flex flex-wrap items-baseline justify-between gap-2">
            <span>{text}</span>
            <Link
              to="/schedule"
              className="inline-flex items-center gap-1 text-sm font-medium text-accent"
            >
              {t('progress.reportDetail.actionAdjustSchedule')}
              <ArrowRight size={14} strokeWidth={1.5} aria-hidden />
            </Link>
          </li>
        )
      }
      case 'overdue_sessions': {
        const text = insight.timeOfDay
          ? t('progress.reportDetail.insightOverdueWindow', {
              count: insight.count,
              window: t(`progress.reportDetail.windows.${insight.timeOfDay}`),
            })
          : t('progress.reportDetail.insightOverdue', { count: insight.count })
        return (
          <li
            key={`overdue-${idx}`}
            className="flex flex-wrap items-baseline justify-between gap-2"
          >
            <span>{text}</span>
            <Link
              to="/schedule"
              className="inline-flex items-center gap-1 text-sm font-medium text-accent"
            >
              {t('progress.reportDetail.actionOpenSchedule')}
              <ArrowRight size={14} strokeWidth={1.5} aria-hidden />
            </Link>
          </li>
        )
      }
      case 'neglected_course':
        return (
          <li
            key={`neglect-${idx}`}
            className="flex flex-wrap items-baseline justify-between gap-2"
          >
            <span>
              {t('progress.reportDetail.insightNeglected', {
                courses: insight.codes.join(', '),
              })}
            </span>
            <Link
              to="/schedule"
              className="inline-flex items-center gap-1 text-sm font-medium text-accent"
            >
              {t('progress.reportDetail.actionOpenSchedule')}
              <ArrowRight size={14} strokeWidth={1.5} aria-hidden />
            </Link>
          </li>
        )
      case 'cramming':
        return (
          <li key={`cram-${idx}`}>
            {t('progress.reportDetail.insightCramming', {
              pct: insight.bestPct,
              days: insight.days,
            })}
          </li>
        )
      case 'weak_topic':
        return (
          <li key={`weak-${idx}`} className="flex flex-wrap items-baseline justify-between gap-2">
            <span>
              {t('progress.reportDetail.insightWeakTopic', {
                topic: insight.topic,
                pct: insight.pct,
              })}
            </span>
            <Link
              to={`/chat?prompt=${encodeURIComponent(t('progress.practicePrompt', { topic: insight.topic }))}`}
              className="inline-flex items-center gap-1 text-sm font-medium text-accent"
            >
              {t('progress.practice')}
              <ArrowRight size={14} strokeWidth={1.5} aria-hidden />
            </Link>
          </li>
        )
      case 'upcoming_load':
        return (
          <li key={`up-${idx}`} className="flex flex-wrap items-baseline justify-between gap-2">
            <span>
              {t('progress.reportDetail.insightUpcoming', {
                count: insight.count,
                hours: insight.hours,
              })}
            </span>
            <Link
              to="/schedule"
              className="inline-flex items-center gap-1 text-sm font-medium text-accent"
            >
              {t('progress.reportDetail.actionOpenSchedule')}
              <ArrowRight size={14} strokeWidth={1.5} aria-hidden />
            </Link>
          </li>
        )
      case 'best_window':
        return (
          <li key={`win-${idx}`}>
            {t('progress.reportDetail.insightBestWindow', {
              window: t(`progress.reportDetail.windows.${insight.timeOfDay}`),
            })}
          </li>
        )
      case 'fallback': {
        const key =
          insight.status === 'great'
            ? 'tipGreat'
            : insight.status === 'ok'
              ? 'tipOk'
              : insight.status === 'start'
                ? 'tipStart'
                : 'tipLow'
        return <li key={`fb-${idx}`}>{t(`progress.${key}`)}</li>
      }
    }
  }

  return (
    <div className="flex flex-col gap-5 rounded-md bg-surface-2 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-col gap-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold">{t('progress.reportTitle')}</h3>
            <span className="text-xs text-muted tabular-nums">{rangeLabel}</span>
            {report.isCurrentWeek && (
              <span className="text-xs text-muted">· {t('progress.reportDetail.soFar')}</span>
            )}
          </div>
          <p className="text-sm text-muted">
            {t('progress.report', {
              actual: fmtHours(report.actualMinutes),
              planned: fmtHours(report.plannedMinutes),
            })}
            {bestDayName && ` ${t('progress.bestDay', { day: bestDayName })}`}
          </p>
        </div>
        <Chip tone={statusTone}>{t(`progress.reportDetail.status.${report.status}`)}</Chip>
      </div>

      <dl className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <div className="flex flex-col gap-1 rounded-md bg-surface p-3">
          <dt className="text-xs text-muted">{t('progress.reportDetail.studyHours')}</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {fmtHours(report.actualMinutes)}
            {report.plannedMinutes > 0 && (
              <span className="text-sm font-normal text-muted">
                /{fmtHours(report.plannedMinutes)} h
              </span>
            )}
            {report.plannedMinutes === 0 && ' h'}
            <span className="ml-1.5 text-xs font-normal text-muted">({report.completionPct}%)</span>
          </dd>
          {report.pacePct !== null && (
            <dd className="text-xs text-muted tabular-nums">
              {t('progress.reportDetail.paceSoFar', {
                actual: fmtHours(report.actualMinutes),
                planned: fmtHours(report.plannedElapsedMinutes),
              })}
            </dd>
          )}
          <dd className="text-xs text-muted tabular-nums">
            {report.targetHours !== null
              ? t('progress.reportDetail.ofTarget', {
                  target: report.targetHours,
                  pct: report.targetPct ?? 0,
                })
              : deltaLabel}
          </dd>
          {report.targetHours !== null && (
            <dd className="text-xs text-muted tabular-nums">{deltaLabel}</dd>
          )}
        </div>

        <div className="flex flex-col gap-1 rounded-md bg-surface p-3">
          <dt className="text-xs text-muted">{t('progress.reportDetail.sessions')}</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {report.sessionsDone + report.sessionsPartial}
            <span className="text-sm font-normal text-muted">/{report.sessionsTotal}</span>
          </dd>
          <dd className="text-xs text-muted tabular-nums">
            {report.sessionsMissed > 0 && report.sessionsOverdue > 0
              ? t('progress.reportDetail.sessionsMissedAndOverdue', {
                  missed: report.sessionsMissed,
                  overdue: report.sessionsOverdue,
                })
              : report.sessionsMissed > 0
                ? t('progress.reportDetail.sessionsMissedCount', {
                    missed: report.sessionsMissed,
                    partial: report.sessionsPartial,
                  })
                : report.sessionsOverdue > 0
                  ? t('progress.reportDetail.sessionsOverdueCount', {
                      overdue: report.sessionsOverdue,
                    })
                  : report.sessionsPartial > 0
                    ? t('progress.reportDetail.sessionsPartialOnly', {
                        partial: report.sessionsPartial,
                      })
                    : t('progress.reportDetail.sessionsNoMissed')}
          </dd>
        </div>

        <div className="flex flex-col gap-1 rounded-md bg-surface p-3">
          <dt className="text-xs text-muted">{t('progress.reportDetail.consistency')}</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {t('progress.reportDetail.activeDays', { count: report.activeDays })}
          </dd>
          <dd className="text-xs text-muted tabular-nums">
            {t('progress.reportDetail.streak', { count: report.streakDays })}
          </dd>
        </div>

        <div className="flex flex-col gap-1 rounded-md bg-surface p-3">
          <dt className="text-xs text-muted">{t('progress.reportDetail.exams')}</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {t('progress.reportDetail.examsCount', { count: report.examsCount })}
          </dd>
          <dd className="text-xs text-muted tabular-nums">
            {report.avgScorePct !== null
              ? t('progress.reportDetail.avgScore', { pct: report.avgScorePct })
              : t('progress.reportDetail.noExamsWeek')}
          </dd>
        </div>
      </dl>

      {report.courseHours.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="text-xs font-medium text-muted">
            {t('progress.reportDetail.byCourseTitle')}
          </p>
          <ul className="flex flex-col gap-2">
            {report.courseHours.map((c) => {
              const widthPct = c.plannedMinutes
                ? Math.min(Math.round((c.actualMinutes / c.plannedMinutes) * 100), 100)
                : c.actualMinutes > 0
                  ? 100
                  : 0
              return (
                <li key={c.courseId} className="flex flex-col gap-1">
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <span className="flex min-w-0 items-center gap-2 font-medium">
                      <span
                        aria-hidden
                        className="size-2 shrink-0 rounded-full"
                        style={{ background: c.color }}
                      />
                      <span className="truncate">
                        {c.code} · {c.name}
                      </span>
                    </span>
                    <span className="shrink-0 text-xs text-muted tabular-nums">
                      {fmtHours(c.actualMinutes)}/{fmtHours(c.plannedMinutes)} h
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-surface-3">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${widthPct}%`, background: c.color }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <p className="text-xs font-medium text-muted">{t('progress.reportDetail.insightsTitle')}</p>
        <ul className="flex flex-col gap-2 text-sm">
          {report.insights.map((insight, idx) => renderInsight(insight, idx))}
        </ul>
      </div>
    </div>
  )
}
