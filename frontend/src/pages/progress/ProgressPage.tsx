import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import {
  useCourseProgress,
  useTopicMastery,
  useWeekProgress,
  type WeekProgress,
} from '../../api/hooks/progress'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { addDays, dateTime, isoDate, parseDate, startOfWeek, useTimeFormat } from '../../lib/dates'

/** Progress: planned vs actual, topic mastery, course progress, weekly report (PRG-01..04). */
export default function ProgressPage() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const [monday, setMonday] = useState(() => startOfWeek(new Date()))
  const week = useWeekProgress(isoDate(monday))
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
            <WeeklyReport week={week.data} />
          </>
        )}
      </section>

      <section aria-labelledby="topics-h" className="flex flex-col gap-4">
        <h2 id="topics-h" className="text-lg font-semibold">
          {t('progress.topicsTitle')}
        </h2>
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
        {courses.data?.length === 0 && <p className="text-muted">{t('progress.noCourses')}</p>}
        <ul className="grid gap-3 md:grid-cols-2">
          {courses.data?.map((c) => {
            const ratio = c.hours_planned ? Math.min(c.hours_done / c.hours_planned, 1) : 0
            return (
              <li key={c.course_id}>
                <Link
                  to="/schedule"
                  className="pressable flex flex-col gap-2 rounded-md bg-surface-2 p-4 hover:bg-surface-3"
                >
                  <span className="flex items-center gap-2 font-medium">
                    <span
                      aria-hidden
                      className="size-2.5 rounded-full"
                      style={{ background: c.color }}
                    />
                    {c.code} · {c.name}
                  </span>
                  <span className="text-sm text-muted tabular-nums">
                    {t('progress.tasks', { done: c.tasks_done, total: c.tasks_total })} ·{' '}
                    {t('progress.hours', { done: c.hours_done, total: c.hours_planned })}
                  </span>
                  <span className="h-1.5 overflow-hidden rounded-full bg-surface-3">
                    <span
                      className="block h-full rounded-full bg-accent"
                      style={{ width: `${ratio * 100}%` }}
                    />
                  </span>
                  <span className="text-sm text-muted">
                    {c.next_deadline
                      ? t('progress.nextDeadline', {
                          when: dateTime(c.next_deadline, i18n.language, timeFormat),
                        })
                      : t('progress.noDeadline')}
                  </span>
                </Link>
              </li>
            )
          })}
        </ul>
      </section>
    </section>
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

/** Weekly report card; the suggestion comes from rules, not the AI (PRG-04). */
function WeeklyReport({ week }: { week: WeekProgress }) {
  const { t, i18n } = useTranslation()
  const planned = week.days.reduce((s, d) => s + d.planned_minutes, 0)
  const actual = week.days.reduce((s, d) => s + d.actual_minutes, 0)
  const best = [...week.days].sort((a, b) => b.actual_minutes - a.actual_minutes)[0]
  const ratio = planned ? actual / planned : 0
  const tip =
    ratio >= 0.9 ? 'tipGreat' : ratio >= 0.6 ? 'tipOk' : actual === 0 ? 'tipStart' : 'tipLow'
  return (
    <div className="flex flex-col gap-1 rounded-md bg-surface-2 p-4">
      <p className="font-medium">{t('progress.reportTitle')}</p>
      <p className="text-muted">
        {t('progress.report', {
          actual: (actual / 60).toFixed(1),
          planned: (planned / 60).toFixed(1),
        })}
        {best &&
          best.actual_minutes > 0 &&
          ` ${t('progress.bestDay', { day: parseDate(best.on_date).toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', { weekday: 'long' }) })}`}
      </p>
      <p>{t(`progress.${tip}`)}</p>
    </div>
  )
}
