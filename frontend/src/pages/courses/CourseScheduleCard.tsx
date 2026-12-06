import { Play } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useFreeSlots, useSessions, type Task } from '../../api/hooks/planner'
import { type Course } from '../../api/hooks/settings'
import { SessionActions } from '../../components/cards/SessionActions'
import {
  addDays,
  formatTimeRange,
  isoDate,
  parseDate,
  startOfWeek,
  toMinutes,
  useTimeFormat,
} from '../../lib/dates'
import { startFocus } from '../../lib/focusTimer'

const PREVIEW_LIMIT = 3
const HORIZON_DAYS = 60

function sessionTimestamp(onDate: string, hhmmss: string): number {
  const [y, m, d] = onDate.split('-').map(Number)
  const mins = toMinutes(hhmmss)
  return new Date(y, m - 1, d, Math.floor(mins / 60), mins % 60).getTime()
}

function fmtHoursValue(minutes: number): string {
  const hours = minutes / 60
  return Number.isInteger(hours) ? String(hours) : hours.toFixed(1)
}

/** Weekly class slots + upcoming study sessions with inline focus/status actions (SCH-01, SCH-06, SCH-12). */
export function CourseScheduleCard({ course, tasks }: { course: Course; tasks: Task[] }) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const locale = i18n.language === 'vi' ? 'vi-VN' : 'en-GB'

  const [nowMs, setNowMs] = useState(() => Date.now())
  const [showAll, setShowAll] = useState(false)

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60_000)
    return () => window.clearInterval(id)
  }, [])

  const today = useMemo(() => new Date(nowMs), [nowMs])
  const todayIso = isoDate(today)
  const tomorrowIso = useMemo(() => isoDate(addDays(today, 1)), [today])
  const endIso = useMemo(() => isoDate(addDays(today, HORIZON_DAYS)), [today])
  const weekMonday = useMemo(() => startOfWeek(today), [today])

  const { data: slots = [] } = useFreeSlots()
  const { data: sessions = [] } = useSessions(todayIso, endIso)

  const classSlots = useMemo(() => {
    return slots
      .filter(
        (s): s is typeof s & { weekday: number } =>
          s.kind === 'class' && s.course_id === course.id && !s.on_date && s.weekday != null,
      )
      .sort((a, b) => a.weekday - b.weekday || toMinutes(a.start) - toMinutes(b.start))
  }, [slots, course.id])

  const taskById = useMemo(() => new Map(tasks.map((task) => [task.id, task])), [tasks])

  const upcomingSessions = useMemo(() => {
    return sessions
      .filter((s) => {
        if (s.status !== 'planned' || !taskById.has(s.task_id)) return false
        return sessionTimestamp(s.on_date, s.end) > nowMs
      })
      .sort((a, b) => {
        if (a.on_date !== b.on_date) return a.on_date.localeCompare(b.on_date)
        return toMinutes(a.start) - toMinutes(b.start)
      })
  }, [sessions, taskById, nowMs])

  const visibleSessions = showAll ? upcomingSessions : upcomingSessions.slice(0, PREVIEW_LIMIT)
  const hiddenCount = upcomingSessions.length - PREVIEW_LIMIT

  function countdownBadge(
    onDate: string,
    startMs: number,
    endMs: number,
  ): { label: string; tone: 'live' | 'soon' | 'normal' } {
    if (startMs <= nowMs && endMs > nowMs) {
      return { label: t('courses.detail.schedule.inProgress'), tone: 'live' }
    }
    const diffMin = Math.max(1, Math.round((startMs - nowMs) / 60_000))
    if (diffMin < 60) {
      return { label: t('courses.detail.schedule.inMinutes', { count: diffMin }), tone: 'soon' }
    }
    const roundedHours = Math.round(diffMin / 60)
    if (roundedHours < 24) {
      return {
        label: t('courses.detail.schedule.inHours', { count: roundedHours }),
        tone: roundedHours <= 3 ? 'soon' : 'normal',
      }
    }
    if (onDate === tomorrowIso) {
      return { label: t('courses.detail.schedule.tomorrow'), tone: 'normal' }
    }
    const days = Math.max(1, Math.round(diffMin / (24 * 60)))
    return { label: t('courses.detail.schedule.inDays', { count: days }), tone: 'normal' }
  }

  return (
    <div className="flex flex-col gap-4 rounded-md bg-surface-2 p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">
          {t('courses.detail.sections.scheduleTitle')}
        </h2>
        <Link
          to="/schedule"
          className="whitespace-nowrap text-xs font-medium text-accent hover:underline"
        >
          {t('courses.detail.schedule.editInSchedule')}
        </Link>
      </div>

      {/* Weekly class slots */}
      <div className="flex flex-col gap-1.5">
        <span className="text-xs font-medium text-muted">
          {t('courses.detail.schedule.weeklyClasses')}
        </span>
        {classSlots.length === 0 ? (
          <p className="text-xs text-muted">{t('courses.detail.schedule.noClasses')}</p>
        ) : (
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {classSlots.map((slot) => {
              const dayName = addDays(weekMonday, slot.weekday).toLocaleDateString(locale, {
                weekday: 'long',
              })
              return (
                <li
                  key={slot.id}
                  className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-md bg-surface px-3 py-2 text-xs"
                  style={{ borderLeft: `3px solid ${course.color}` }}
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="whitespace-nowrap font-semibold text-ink">{dayName}</span>
                    <span className="whitespace-nowrap text-muted tabular-nums">
                      {formatTimeRange(slot.start, slot.end, timeFormat)}
                    </span>
                  </div>
                  {slot.label && <span className="truncate text-muted">{slot.label}</span>}
                </li>
              )
            })}
          </ul>
        )}
      </div>

      {/* Upcoming study sessions */}
      <div className="flex flex-col gap-2 border-t border-line pt-3">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="font-medium text-muted">
            {t('courses.detail.schedule.upcomingSessions')}
          </span>
          {upcomingSessions.length > 0 && (
            <span className="text-muted tabular-nums">
              {t('courses.detail.schedule.sessionsCount', { count: upcomingSessions.length })}
            </span>
          )}
        </div>

        {upcomingSessions.length === 0 ? (
          <p className="text-xs text-muted">{t('courses.detail.schedule.noSessions')}</p>
        ) : (
          <>
            <ul className="flex flex-col gap-2">
              {visibleSessions.map((s) => {
                const task = taskById.get(s.task_id)
                const title = task?.title ?? course.name
                const startMs = sessionTimestamp(s.on_date, s.start)
                const endMs = sessionTimestamp(s.on_date, s.end)
                const badge = countdownBadge(s.on_date, startMs, endMs)
                const durationMin = Math.max(0, toMinutes(s.end) - toMinutes(s.start))
                const dateLabel =
                  s.on_date === todayIso
                    ? t('courses.detail.schedule.today')
                    : s.on_date === tomorrowIso
                      ? t('courses.detail.schedule.tomorrow')
                      : parseDate(s.on_date).toLocaleDateString(locale, {
                          weekday: 'short',
                          day: '2-digit',
                          month: '2-digit',
                        })
                const badgeCls =
                  badge.tone === 'live'
                    ? 'bg-accent-soft text-accent'
                    : badge.tone === 'soon'
                      ? 'bg-warn-soft text-warn'
                      : 'bg-surface-2 text-muted'
                return (
                  <li
                    key={s.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-surface px-3.5 py-2.5 text-xs"
                  >
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-medium text-ink">{title}</span>
                        <span
                          className={`shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ${badgeCls}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      <div className="text-muted tabular-nums">
                        {dateLabel} · {formatTimeRange(s.start, s.end, timeFormat)} ·{' '}
                        {t('courses.detail.schedule.durationHours', {
                          hours: fmtHoursValue(durationMin),
                        })}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => startFocus(s.id, title)}
                        className="pressable inline-flex h-8 items-center gap-1.5 rounded-md bg-accent-soft px-3 text-xs font-medium text-accent transition-colors duration-(--dur-fast) hover:bg-accent hover:text-accent-ink"
                      >
                        <Play size={13} strokeWidth={2} aria-hidden />
                        <span>{t('courses.detail.schedule.startFocus')}</span>
                      </button>
                      <SessionActions session={s} />
                    </div>
                  </li>
                )
              })}
            </ul>

            {hiddenCount > 0 && (
              <button
                type="button"
                onClick={() => setShowAll((prev) => !prev)}
                className="pressable w-full rounded-md py-1.5 text-center text-xs font-medium text-accent hover:bg-surface"
              >
                {showAll
                  ? t('courses.detail.schedule.showLess')
                  : t('courses.detail.schedule.showAll', {
                      total: upcomingSessions.length,
                      more: hiddenCount,
                    })}
              </button>
            )}
          </>
        )}
      </div>
    </div>
  )
}
