import { useQuery } from '@tanstack/react-query'
import {
  ArrowUp,
  CalendarDays,
  Check,
  Clock,
  Download,
  ExternalLink,
  GraduationCap,
  Lock,
  Moon,
  Pause,
  Play,
  RotateCcw,
  Shield,
  Sparkles,
  Star,
  Sun,
  Unlock,
  Upload,
} from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, Link } from 'react-router'

import { api, type Model } from '../../api/client'
import { useBookCards } from '../../api/hooks/books'
import { useDaily, useToday } from '../../api/hooks/dashboard'
import {
  useAnswerPrioritySuggestion,
  useLogStudyTime,
  usePrioritySuggestion,
  useSessions,
  useStudyPrefs,
  useTasks,
  useUpdateSession,
  useUpdateStudyPrefs,
  useUpdateTask,
  type StudySession,
} from '../../api/hooks/planner'
import { usePageSettings, useShell } from '../../app/shellContext'
import { ErrorState, Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import {
  nextPhase,
  pauseOrResume,
  remaining,
  startFocus,
  stopFocus,
  useFocus,
} from '../../lib/focusTimer'
import { hhmm, isoDate, minutesBetween } from '../../lib/time'
import '../../styles/modules/schedule.css'
import { TimetableModal } from '../courses/TimetableModal'
import { ScheduleSettings } from './ScheduleSettings'
import { sessionInfo, toIcs } from './sessionTitles'

type StudyPlan = Model<'StudyPlan'>

/** The Schedule module (Q4): Today (missions, focus timer, due items) and Calendar. */
export default function SchedulePage() {
  const { t } = useTranslation()
  const { toast } = useShell()
  const [tab, setTab] = useState<'today' | 'calendar'>('today')
  const [rescue, setRescue] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const prefs = useStudyPrefs()
  const updatePrefs = useUpdateStudyPrefs()
  const today = useToday()
  const plan = useQuery({
    queryKey: ['plan', 'current'],
    queryFn: () => api<StudyPlan | null>('/plans/current'),
  })
  const tasks = useTasks()
  const cards = useBookCards()
  const todayIso = today.data?.on_date ?? isoDate()

  usePageSettings(t('nav.schedule'), prefs.data ? <ScheduleSettings prefs={prefs.data} /> : null, [
    prefs.data,
  ])

  const restToday = prefs.data?.rest_dates.includes(todayIso) ?? false
  function toggleRest() {
    if (!prefs.data) return
    const dates = restToday
      ? prefs.data.rest_dates.filter((d) => d !== todayIso)
      : [...prefs.data.rest_dates, todayIso]
    updatePrefs.mutate(
      { rest_dates: dates },
      {
        onSuccess: () => toast(restToday ? t('schedule.restOff') : t('schedule.restOn')),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function exportIcs() {
    const rows = (plan.data?.sessions ?? []).map((s) => ({
      id: s.id,
      date: s.on_date,
      start: s.start,
      end: s.end,
      title: sessionInfo(s, t, tasks.data, cards.data).title,
    }))
    const blob = new Blob([toIcs(rows)], { type: 'text/calendar' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'studymate-schedule.ics'
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const broken = plan.data?.rules_broken ?? []
  const risks = (plan.data?.risks ?? []).filter((r) => r.missing_minutes > 0 || r.state !== 'safe')
  const changes = plan.data?.changes ?? []

  return (
    <div className="sm-sch-root">
      <div className="sm-sch-topbar">
        <div className="sm-sch-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'today'}
            className={`sm-sch-tab ${tab === 'today' ? 'active' : ''}`}
            onClick={() => setTab('today')}
          >
            <Sun size={13} aria-hidden /> {t('schedule.today')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'calendar'}
            className={`sm-sch-tab ${tab === 'calendar' ? 'active' : ''}`}
            onClick={() => setTab('calendar')}
          >
            <CalendarDays size={13} aria-hidden /> {t('schedule.calendar')}
          </button>
        </div>
        <div className="sm-sch-controls">
          <button
            type="button"
            className={`sm-sch-btn ${restToday ? 'sage' : ''}`}
            aria-pressed={restToday}
            onClick={toggleRest}
          >
            <Moon size={13} aria-hidden /> {t('schedule.restMode')}:{' '}
            <strong>{restToday ? t('schedule.on') : t('schedule.off')}</strong>
          </button>
          <button
            type="button"
            className={`sm-sch-btn ${rescue ? 'active' : ''}`}
            aria-pressed={rescue}
            onClick={() => setRescue((r) => !r)}
          >
            <Shield size={13} aria-hidden /> {t('schedule.rescue')}
          </button>
          <button type="button" className="sm-sch-btn" onClick={exportIcs} disabled={!plan.data}>
            <Download size={13} aria-hidden /> {t('schedule.exportIcs')}
          </button>
          <button type="button" className="sm-sch-btn primary" onClick={() => setImportOpen(true)}>
            <Upload size={13} aria-hidden /> {t('courses.importTimetable')}
          </button>
        </div>
      </div>

      {(changes.length > 0 || broken.length > 0 || risks.length > 0) && (
        <div className="sm-sch-banner" role="status">
          <div className="sm-sch-banner-top">
            <div className="sm-sch-banner-msg">
              <span className="sm-sch-banner-icon">
                <Sparkles size={13} aria-hidden />
              </span>
              <span>
                {broken.length > 0
                  ? t('schedule.brokenMsg', { title: broken[0].title, count: broken.length })
                  : risks.length > 0
                    ? t('schedule.riskMsg', {
                        title: risks[0].title,
                        minutes: risks[0].missing_minutes,
                      })
                    : t('schedule.changedMsg', { count: changes.length })}
              </span>
            </div>
            <button
              type="button"
              className="sm-sch-btn sm"
              aria-expanded={rescue}
              onClick={() => setRescue((r) => !r)}
            >
              {rescue ? t('schedule.hide') : t('schedule.how')}
            </button>
          </div>
          {rescue && (
            <div className="sm-sch-banner-chips">
              {broken.map((b, i) => (
                <span key={`b${i}`} className="sm-sch-chip amber">
                  {t(`rule.${b.rule}`)} · {b.title}
                </span>
              ))}
              {risks.map((r, i) => (
                <span key={`r${i}`} className="sm-sch-chip rust">
                  {t('schedule.riskChip', { title: r.title, minutes: r.missing_minutes })}
                </span>
              ))}
              {changes.slice(0, 6).map((c, i) => (
                <span key={`c${i}`} className="sm-sch-chip terracotta">
                  {t(`change.${c.change}`)} · {c.title}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'today' ? <TodayTab rest={today.data?.rest_day ?? restToday} /> : <CalendarTab />}
      {importOpen && <TimetableModal onClose={() => setImportOpen(false)} />}
    </div>
  )
}

function TodayTab({ rest }: { rest: boolean }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const today = useToday()
  const daily = useDaily()
  const tasks = useTasks()
  const cards = useBookCards()
  const prefs = useStudyPrefs()
  const update = useUpdateSession()
  const updateTask = useUpdateTask()
  const suggestion = usePrioritySuggestion()
  const answer = useAnswerPrioritySuggestion()

  if (today.isPending) return <Loading />
  if (today.isError) return <ErrorState error={today.error} onRetry={() => today.refetch()} />
  const v = today.data
  const sessions = [...v.sessions].sort((a, b) => a.start.localeCompare(b.start))
  const done = sessions.filter((s) => s.status === 'done').length
  const pct = sessions.length ? Math.round((done / sessions.length) * 100) : 0
  const d = daily.data

  function mark(s: StudySession, status: 'done' | 'partial' | 'missed' | 'planned') {
    update.mutate(
      {
        id: s.id,
        status,
        actual_minutes:
          status === 'done'
            ? minutesBetween(s.start, s.end)
            : status === 'partial'
              ? Math.round(minutesBetween(s.start, s.end) / 2)
              : null,
      },
      {
        onSuccess: () => toast(t(`schedule.marked.${status}`), { star: status === 'done' }),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function open(s: StudySession) {
    if (s.asset_id && s.book_id) navigate(`/books/${s.book_id}/assets/${s.asset_id}`)
    else if (s.book_id) navigate(`/books/${s.book_id}`)
    else if (s.lesson_id) navigate('/lecture')
    else if (s.kind === 'review' || s.kind === 'cram') navigate('/lecture?quiz=1')
    else navigate('/courses')
  }

  return (
    <div className="sm-sch-grid">
      <div>
        <div className="sm-sch-section-head">
          <h2 className="sm-sch-heading">{t('schedule.timeline')}</h2>
          {prefs.data?.preferred_start && (
            <span className="sm-sch-sub">
              {t('schedule.window')} {hhmm(prefs.data.preferred_start)}–
              {hhmm(prefs.data.preferred_end ?? '22:00')}
            </span>
          )}
        </div>

        {rest && (
          <div className="sm-sch-rest-card">
            <h3 className="sm-sch-rest-title">
              <Moon size={14} aria-hidden /> {t('schedule.restTitle')}
            </h3>
            <button
              type="button"
              className="sm-sch-btn primary"
              onClick={() =>
                void api('/plans/study-today', { method: 'POST' }).then(
                  () => {
                    void today.refetch()
                    toast(t('schedule.studyTodayDone'))
                  },
                  (e) => toast(errorText(t, e)),
                )
              }
            >
              <Sparkles size={13} aria-hidden /> {t('schedule.studyToday')}
            </button>
          </div>
        )}

        {v.lesson_hours.map((h) => (
          <div key={`${h.task_id}-${h.slot_id}`} className="sm-sch-exam-card">
            <div className="sm-sch-exam-left">
              <div className="sm-sch-exam-icon">
                <GraduationCap size={16} aria-hidden />
              </div>
              <div>
                <div className="sm-sch-exam-meta">
                  {hhmm(h.start)}–{hhmm(h.end)}
                  {h.label ? ` • ${h.label}` : ''} • {t(`taskType.${h.type}`)}{' '}
                  {t('schedule.inClass')}
                </div>
                <div className="sm-sch-exam-title">{h.title}</div>
              </div>
            </div>
            <Link className="sm-sch-btn amber" to={`/exams?course=${h.course_id}&weak=1`}>
              <Sparkles size={13} aria-hidden /> {t('schedule.quickPractice')}
            </Link>
          </div>
        ))}

        {sessions.length === 0 && !rest && (
          <div className="sm-sch-card">
            {v.has_plan ? t('schedule.noMissions') : t('schedule.noPlan')}
          </div>
        )}

        {sessions.map((s) => {
          const info = sessionInfo(s, t, tasks.data, cards.data)
          const status = s.status
          return (
            <div
              key={s.id}
              className={`sm-sch-mission ${status === 'done' ? 'is-done' : ''} ${status === 'partial' ? 'is-partial' : ''} ${status === 'missed' ? 'is-missed' : ''}`}
            >
              <div className="sm-sch-mission-top">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="sm-sch-time">
                    <Clock size={12} aria-hidden /> {hhmm(s.start)}–{hhmm(s.end)} •{' '}
                    {minutesBetween(s.start, s.end)}m
                  </span>
                  {info.course && (
                    <span className="sm-sch-pill">
                      <span
                        className="sm-sch-dot"
                        style={{ background: info.color ?? 'var(--sm-accent)' }}
                      />
                      {info.course}
                    </span>
                  )}
                  <span className="sm-sch-chip">{t(`sessionKind.${s.kind}`)}</span>
                  {s.locked && <Lock size={12} aria-label={t('schedule.locked')} />}
                </div>
                <div>
                  {status !== 'planned' && (
                    <span
                      className={`sm-sch-chip ${status === 'done' ? 'sage' : status === 'partial' ? 'amber' : 'rust'}`}
                    >
                      {t(`schedule.status.${status}`)}
                    </span>
                  )}
                </div>
              </div>
              <h4 className="sm-sch-mission-title">{info.title}</h4>
              {s.reason && (
                <div className="sm-sch-reason">
                  <strong>{t('schedule.why')}</strong> {s.reason}
                </div>
              )}
              {s.rules_broken.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {s.rules_broken.map((r) => (
                    <span key={r} className="sm-sch-chip amber">
                      {t(`rule.${r}`)}
                    </span>
                  ))}
                </div>
              )}
              <div className="sm-sch-actions">
                {status === 'planned' ? (
                  <>
                    <button
                      type="button"
                      className="sm-sch-btn sm sage"
                      onClick={() => mark(s, 'done')}
                    >
                      <Check size={12} aria-hidden /> {t('schedule.done')}
                    </button>
                    <button
                      type="button"
                      className="sm-sch-btn sm"
                      onClick={() => mark(s, 'partial')}
                    >
                      {t('schedule.partial')}
                    </button>
                    <button
                      type="button"
                      className="sm-sch-btn sm"
                      onClick={() => mark(s, 'missed')}
                    >
                      {t('schedule.missed')}
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    className="sm-sch-btn sm"
                    onClick={() => mark(s, 'planned')}
                  >
                    {t('common.undo')}
                  </button>
                )}
                <button
                  type="button"
                  className="sm-sch-btn sm"
                  onClick={() => startFocus(s.id, info.title)}
                >
                  <Play size={12} aria-hidden /> {t('schedule.focus')}
                </button>
                <button type="button" className="sm-sch-btn sm" onClick={() => open(s)}>
                  <ExternalLink size={12} aria-hidden /> {t('common.open')}
                </button>
              </div>
            </div>
          )
        })}
      </div>

      <div>
        <div className="sm-sch-card">
          <div className="sm-sch-section-head mb-1">
            <h3 className="sm-sch-heading text-[15.5px]">{t('schedule.summary')}</h3>
            {d && (
              <span className="sm-sch-chip terracotta">
                <Star size={11} aria-hidden /> {t(`stars.label.${d.label}`)}
              </span>
            )}
          </div>
          <div className="sm-sch-stats-row">
            <div className="sm-sch-stat-box">
              <div className="sm-sch-stat-val">
                {done} / {sessions.length}
              </div>
              <div className="sm-sch-stat-lbl">{t('schedule.doneTotal')}</div>
            </div>
            <div className="sm-sch-stat-box">
              <div className="sm-sch-stat-val">{Math.round(d?.stars ?? 0)} ★</div>
              <div className="sm-sch-stat-lbl">{t('schedule.starsToday')}</div>
            </div>
            <div className="sm-sch-stat-box">
              <div className="sm-sch-stat-val">{((d?.minutes ?? 0) / 60).toFixed(1)}h</div>
              <div className="sm-sch-stat-lbl">{t('schedule.hours')}</div>
            </div>
          </div>
          <div
            className="sm-sch-progress-track"
            role="progressbar"
            aria-valuenow={pct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={t('schedule.doneTotal')}
          >
            <div className="sm-sch-progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>

        <FocusCard />

        <div className="sm-sch-card">
          <div className="sm-sch-section-head">
            <h3 className="sm-sch-heading text-[15.5px]">{t('schedule.due')}</h3>
            <span className="sm-sch-sub">
              {t('schedule.dueLeft', { count: v.deadlines.length })}
            </span>
          </div>
          {v.deadlines.length === 0 ? (
            <div className="sm-sch-sub">{t('schedule.noDue')}</div>
          ) : (
            v.deadlines.map((dl) => {
              const task = tasks.data?.find((x) => x.id === dl.task_id)
              return (
                <div
                  key={dl.task_id}
                  className={`sm-sch-due-item ${task?.status === 'done' ? 'is-done' : ''}`}
                >
                  <div className="min-w-0">
                    <div className="sm-sch-due-title">{dl.title}</div>
                    <div className="sm-sch-due-meta">
                      <span>
                        {t('schedule.hoursLeft', { h: dl.planned_hours_left.toFixed(1) })}
                      </span>
                      <span
                        className={`sm-sch-chip ${dl.risk === 'red' ? 'rust' : dl.risk === 'amber' ? 'amber' : 'sage'}`}
                      >
                        {t(`risk.${dl.risk}`)}
                      </span>
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <button
                      type="button"
                      className={`sm-sch-btn sm ${task?.status === 'done' ? 'sage' : ''}`}
                      aria-label={t('courses.toggleTask', { title: dl.title })}
                      onClick={() =>
                        task &&
                        updateTask.mutate({
                          id: task.id,
                          status: task.status === 'done' ? 'todo' : 'done',
                        })
                      }
                    >
                      <Check size={12} aria-hidden />
                    </button>
                    <Link
                      className="sm-sch-btn sm"
                      aria-label={t('common.open')}
                      to={`/courses/${dl.course_id}`}
                    >
                      <ExternalLink size={12} aria-hidden />
                    </Link>
                  </div>
                </div>
              )
            })
          )}
        </div>

        {suggestion.data && (
          <div className="sm-sch-nudge">
            <div className="sm-sch-nudge-title">
              <ArrowUp size={13} aria-hidden /> {t('schedule.prioritySuggestion')}
            </div>
            <p className="mb-2.5 text-[12.5px] text-ink">
              {t('schedule.priorityText', { course: suggestion.data.course_name })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                className="sm-sch-btn sm primary"
                onClick={() =>
                  answer.mutate(
                    { course_id: suggestion.data!.course_id, accept: true },
                    { onSuccess: () => toast(t('schedule.priorityApplied')) },
                  )
                }
              >
                {t('schedule.apply')}
              </button>
              <button
                type="button"
                className="sm-sch-btn sm"
                onClick={() =>
                  answer.mutate({ course_id: suggestion.data!.course_id, accept: false })
                }
              >
                {t('schedule.dismiss')}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

/** Pomodoro focus timer (SCH-12); stopping it logs the focused minutes as study time (A22). */
function FocusCard() {
  const { t } = useTranslation()
  const { toast } = useShell()
  const focus = useFocus()
  const log = useLogStudyTime()
  const [, tick] = useState(0)
  useEffect(() => {
    if (!focus || focus.endsAt === null) return
    const id = window.setInterval(() => {
      tick((n) => n + 1)
      if (remaining(focus) <= 0) nextPhase()
    }, 1000)
    return () => window.clearInterval(id)
  }, [focus])

  const ms = focus ? remaining(focus) : 25 * 60_000
  const mm = String(Math.floor(ms / 60_000)).padStart(2, '0')
  const ss = String(Math.floor((ms % 60_000) / 1000)).padStart(2, '0')

  function stop() {
    const { sessionId, minutes } = stopFocus()
    if (minutes < 1) return
    const end = new Date()
    const start = new Date(end.getTime() - minutes * 60_000)
    log.mutate(
      {
        started_at: start.toISOString(),
        ended_at: end.toISOString(),
        session_id: sessionId,
        book_id: null,
        asset_id: null,
      },
      {
        onSuccess: () => toast(t('schedule.logged', { count: Math.round(minutes) })),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  return (
    <div className="sm-sch-card">
      <div className="sm-sch-section-head mb-1">
        <h3 className="sm-sch-heading text-[15.5px]">{t('schedule.pomodoro')}</h3>
        {focus && (
          <span className="sm-sch-chip">
            {focus.phase === 'focus' ? t('schedule.phaseFocus') : t('schedule.phaseBreak')}
          </span>
        )}
      </div>
      <div className="sm-sch-timer-face" role="timer" aria-live="off">
        {mm}:{ss}
      </div>
      {focus?.title && (
        <div className="sm-sch-timer-target">
          {t('schedule.focusingOn')} <strong>{focus.title}</strong>
        </div>
      )}
      <div className="sm-sch-timer-btns">
        {focus ? (
          <>
            <button type="button" className="sm-sch-btn sm primary" onClick={pauseOrResume}>
              {focus.endsAt === null ? (
                <Play size={12} aria-hidden />
              ) : (
                <Pause size={12} aria-hidden />
              )}{' '}
              {focus.endsAt === null ? t('schedule.resume') : t('schedule.pause')}
            </button>
            <button type="button" className="sm-sch-btn sm sage" onClick={stop}>
              <Check size={12} aria-hidden /> {t('schedule.stopLog')}
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className="sm-sch-btn sm primary"
              onClick={() => startFocus(null, '')}
            >
              <Play size={12} aria-hidden /> {t('schedule.start')}
            </button>
            <button type="button" className="sm-sch-btn sm" disabled>
              <RotateCcw size={12} aria-hidden /> {t('schedule.reset')}
            </button>
          </>
        )}
      </div>
    </div>
  )
}

const HOUR_PX = 44
const FIRST_HOUR = 7
const LAST_HOUR = 22

function weekStart(d: Date) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7))
  return x
}

function CalendarTab() {
  const { t, i18n } = useTranslation()
  const { toast } = useShell()
  const [view, setView] = useState<'week' | 'day' | 'month'>('week')
  const [anchor, setAnchor] = useState(() => new Date())
  const [selected, setSelected] = useState<number | null>(null)
  const [dragId, setDragId] = useState<number | null>(null)
  const tasks = useTasks()
  const cards = useBookCards()
  const update = useUpdateSession()

  const days = useMemo(() => {
    if (view === 'day') return [new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate())]
    if (view === 'week')
      return Array.from(
        { length: 7 },
        (_, i) => new Date(weekStart(anchor).getTime() + i * 86_400_000),
      )
    const first = weekStart(new Date(anchor.getFullYear(), anchor.getMonth(), 1))
    return Array.from({ length: 35 }, (_, i) => new Date(first.getTime() + i * 86_400_000))
  }, [view, anchor])
  const start = isoDate(days[0])
  const end = isoDate(days[days.length - 1])
  const sessions = useSessions(start, end)
  const lessons = useQuery({
    queryKey: ['lesson-hours', start, end],
    queryFn: () => api<Model<'LessonHour'>[]>(`/lesson-hours?start=${start}&end=${end}`),
  })
  const slots = useQuery({
    queryKey: ['free-slots'],
    queryFn: () => api<Model<'FreeSlot'>[]>('/free-slots'),
  })
  const todayIso = isoDate()
  const dayFmt = new Intl.DateTimeFormat(i18n.language, { weekday: 'short', day: 'numeric' })

  function shift(n: number) {
    const x = new Date(anchor)
    if (view === 'month') x.setMonth(x.getMonth() + n)
    else x.setDate(x.getDate() + n * (view === 'week' ? 7 : 1))
    setAnchor(x)
  }

  function drop(date: string, e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault()
    const s = sessions.data?.find((x) => x.id === dragId)
    setDragId(null)
    if (!s) return
    const rect = e.currentTarget.getBoundingClientRect()
    const raw = FIRST_HOUR * 60 + ((e.clientY - rect.top) / HOUR_PX) * 60
    const startMin = Math.max(FIRST_HOUR * 60, Math.round(raw / 15) * 15)
    const len = minutesBetween(s.start, s.end)
    const fmt = (m: number) =>
      `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
    update.mutate(
      { id: s.id, on_date: date, start: fmt(startMin), end: fmt(startMin + len) },
      { onSuccess: () => toast(t('schedule.moved')), onError: (err) => toast(errorText(t, err)) },
    )
  }

  const sel = sessions.data?.find((s) => s.id === selected)
  const hours = Array.from({ length: LAST_HOUR - FIRST_HOUR }, (_, i) => FIRST_HOUR + i)
  const top = (time: string) =>
    ((Number(time.slice(0, 2)) - FIRST_HOUR) * 60 + Number(time.slice(3, 5))) * (HOUR_PX / 60)

  return (
    <>
      <div className="sm-sch-cal-bar">
        <div className="flex items-center gap-2">
          <div className="sm-sch-tabs" role="tablist">
            {(['week', 'day', 'month'] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="tab"
                aria-selected={view === v}
                className={`sm-sch-tab ${view === v ? 'active' : ''}`}
                onClick={() => setView(v)}
              >
                {t(`schedule.view.${v}`)}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="sm-sch-btn sm"
            aria-label={t('schedule.prev')}
            onClick={() => shift(-1)}
          >
            ‹
          </button>
          <button type="button" className="sm-sch-btn sm" onClick={() => setAnchor(new Date())}>
            {t('dashboard.today')}
          </button>
          <button
            type="button"
            className="sm-sch-btn sm"
            aria-label={t('schedule.next')}
            onClick={() => shift(1)}
          >
            ›
          </button>
        </div>
        <div className="sm-sch-cal-legend">
          <span className="sm-sch-legend-item">
            <span className="sm-sch-swatch border border-line bg-canvas" />
            {t('schedule.legend.class')}
          </span>
          <span className="sm-sch-legend-item">
            <span className="sm-sch-swatch border border-warn bg-warn-soft" />
            {t('schedule.legend.exam')}
          </span>
          <span className="sm-sch-legend-item">
            <span className="sm-sch-swatch border border-accent bg-surface" />
            {t('schedule.legend.study')}
          </span>
        </div>
      </div>

      {sessions.isPending ? (
        <Loading />
      ) : view === 'month' ? (
        <div className="sm-sch-cal-wrap">
          <div className="grid grid-cols-7 border-b border-line bg-surface-3">
            {days.slice(0, 7).map((d) => (
              <div key={d.toISOString()} className="sm-sch-day-hdr border-l-0">
                {new Intl.DateTimeFormat(i18n.language, { weekday: 'short' }).format(d)}
              </div>
            ))}
          </div>
          <div className="sm-sch-month-grid">
            {days.map((d) => {
              const iso = isoDate(d)
              const evs = (sessions.data ?? []).filter((s) => s.on_date === iso)
              return (
                <div
                  key={iso}
                  className={`sm-sch-month-cell ${iso === todayIso ? 'is-today' : ''}`}
                >
                  <div className="sm-sch-month-num">{d.getDate()}</div>
                  {evs.slice(0, 3).map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      className="sm-sch-month-pill w-full text-left"
                      onClick={() => setSelected(s.id)}
                    >
                      {sessionInfo(s, t, tasks.data, cards.data).title}
                    </button>
                  ))}
                  {evs.length > 3 && (
                    <div className="text-[10px] text-muted">+{evs.length - 3}</div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      ) : (
        <div className="sm-sch-cal-wrap">
          <div className={`sm-sch-week-head ${view === 'day' ? 'is-day' : ''}`}>
            <div className="sm-sch-day-hdr border-l-0 text-muted">
              {String(FIRST_HOUR).padStart(2, '0')}–{LAST_HOUR}
            </div>
            {days.map((d) => (
              <div
                key={d.toISOString()}
                className={`sm-sch-day-hdr ${isoDate(d) === todayIso ? 'is-today' : ''}`}
              >
                {dayFmt.format(d)}
              </div>
            ))}
          </div>
          <div className={`sm-sch-week-body ${view === 'day' ? 'is-day' : ''}`}>
            <div className="sm-sch-hours-col">
              {hours.map((h) => (
                <div key={h} className="sm-sch-hour-lbl">
                  {String(h).padStart(2, '0')}:00
                </div>
              ))}
            </div>
            {days.map((d) => {
              const iso = isoDate(d)
              const wd = (d.getDay() + 6) % 7
              const classes = (slots.data ?? []).filter(
                (s) =>
                  s.kind === 'class' &&
                  (s.on_date === iso || (s.on_date === null && s.weekday === wd)),
              )
              const exams = (lessons.data ?? []).filter((l) => l.on_date === iso)
              return (
                <div
                  key={iso}
                  className="sm-sch-day-col"
                  style={{ height: hours.length * HOUR_PX }}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => drop(iso, e)}
                >
                  {classes.map((c) => (
                    <div
                      key={`c${c.id}`}
                      className="sm-sch-ev kind-class"
                      style={{
                        top: top(c.start),
                        height: Math.max(26, top(c.end) - top(c.start) - 2),
                      }}
                    >
                      <div className="sm-sch-ev-title">{c.label ?? t('schedule.legend.class')}</div>
                      <div className="sm-sch-ev-meta">
                        {hhmm(c.start)}–{hhmm(c.end)}
                      </div>
                    </div>
                  ))}
                  {exams.map((l) => (
                    <div
                      key={`l${l.task_id}`}
                      className="sm-sch-ev kind-exam"
                      style={{
                        top: top(l.start),
                        height: Math.max(26, top(l.end) - top(l.start) - 2),
                      }}
                    >
                      <div className="sm-sch-ev-title">
                        <GraduationCap size={12} aria-hidden /> {l.title}
                      </div>
                      <div className="sm-sch-ev-meta">{t(`taskType.${l.type}`)}</div>
                    </div>
                  ))}
                  {(sessions.data ?? [])
                    .filter((s) => s.on_date === iso)
                    .map((s) => {
                      const info = sessionInfo(s, t, tasks.data, cards.data)
                      const movable = !s.locked && s.status === 'planned'
                      return (
                        <button
                          key={s.id}
                          type="button"
                          draggable={movable}
                          onDragStart={() => setDragId(s.id)}
                          className={`sm-sch-ev kind-${s.kind === 'book' || s.kind === 'asset' ? 'book' : s.kind === 'task' ? 'task' : 'review'} ${selected === s.id ? 'selected' : ''} ${movable ? 'is-draggable' : ''} text-left`}
                          style={{
                            top: top(s.start),
                            height: Math.max(28, top(s.end) - top(s.start) - 2),
                            borderLeftColor: info.color ?? undefined,
                          }}
                          onClick={() => setSelected(s.id)}
                        >
                          <div className="sm-sch-ev-title">
                            {movable && (
                              <span className="sm-sch-drag-grip" aria-hidden>
                                ⋮⋮
                              </span>
                            )}
                            <span className="truncate">{info.title}</span>
                          </div>
                          <div className="sm-sch-ev-meta">
                            <span>
                              {hhmm(s.start)}–{hhmm(s.end)}
                            </span>
                            {s.locked && <Lock size={10} aria-hidden />}
                          </div>
                        </button>
                      )
                    })}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {sel ? (
        <div className="sm-sch-inspector">
          <div>
            <div className="mb-1 flex flex-wrap items-center gap-1.5">
              <strong className="text-[15px] text-ink">
                {sessionInfo(sel, t, tasks.data, cards.data).title}
              </strong>
              {sel.score != null && (
                <span className="sm-sch-chip terracotta">
                  {t('schedule.score', { n: Math.round(sel.score) })}
                </span>
              )}
              <span className="sm-sch-chip">
                {sel.on_date} · {hhmm(sel.start)}–{hhmm(sel.end)}
              </span>
            </div>
            {sel.reason && <div className="sm-sch-sub">{sel.reason}</div>}
            {!sel.locked && sel.status === 'planned' && <MoveForm key={sel.id} session={sel} />}
            <div className="mt-1 flex flex-wrap gap-1">
              {sel.rules_broken.map((r) => (
                <span key={r} className="sm-sch-chip amber">
                  {t(`rule.${r}`)}
                </span>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={`sm-sch-btn sm ${sel.locked ? 'active' : ''}`}
              aria-pressed={sel.locked}
              onClick={() => update.mutate({ id: sel.id, locked: !sel.locked })}
            >
              {sel.locked ? <Lock size={12} aria-hidden /> : <Unlock size={12} aria-hidden />}{' '}
              {sel.locked ? t('schedule.lockedFixed') : t('schedule.lock')}
            </button>
            <button
              type="button"
              className="sm-sch-btn sm"
              aria-label={t('common.close')}
              onClick={() => setSelected(null)}
            >
              ✕
            </button>
          </div>
        </div>
      ) : (
        <div className="sm-sch-sub mt-2.5">{t('schedule.calHint')}</div>
      )}
    </>
  )
}

/** Move a mission without dragging: a date and a start time (keyboard alternative to drag). */
function MoveForm({ session }: { session: Model<'StudySession'> }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateSession()
  const [date, setDate] = useState(session.on_date)
  const [start, setStart] = useState(hhmm(session.start))
  const len = minutesBetween(session.start, session.end)
  function move(e: FormEvent) {
    e.preventDefault()
    const [h, m] = start.split(':').map(Number)
    const endMin = h * 60 + m + len
    const end = `${String(Math.floor(endMin / 60)).padStart(2, '0')}:${String(endMin % 60).padStart(2, '0')}`
    update.mutate(
      { id: session.id, on_date: date, start, end },
      { onSuccess: () => toast(t('schedule.moved')), onError: (err) => toast(errorText(t, err)) },
    )
  }
  return (
    <form className="mt-1.5 flex flex-wrap items-end gap-1.5" onSubmit={move}>
      <label className="sm-sch-sub flex flex-col gap-0.5">
        {t('schedule.moveDate')}
        <input
          type="date"
          name="on_date"
          autoComplete="off"
          className="sm-sch-select"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          required
        />
      </label>
      <label className="sm-sch-sub flex flex-col gap-0.5">
        {t('schedule.moveStart')}
        <input
          type="time"
          name="start"
          step={900}
          autoComplete="off"
          className="sm-sch-select"
          value={start}
          onChange={(e) => setStart(e.target.value)}
          required
        />
      </label>
      <button type="submit" className="sm-sch-btn sm" disabled={update.isPending}>
        {update.isPending ? t('studio.saving') : t('schedule.moveHere')}
      </button>
    </form>
  )
}
