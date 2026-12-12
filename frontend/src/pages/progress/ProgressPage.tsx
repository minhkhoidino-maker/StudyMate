import { useQuery } from '@tanstack/react-query'
import {
  BookOpen,
  ChevronDown,
  ChevronUp,
  Clock,
  Flame,
  HelpCircle,
  ListChecks,
  Lock,
  ShieldCheck,
  Star,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { api, type Model } from '../../api/client'
import { useDaily, useWeekly } from '../../api/hooks/dashboard'
import { useWeek } from '../../api/hooks/planner'
import { usePageSettings } from '../../app/shellContext'
import { Empty, ErrorState, Loading } from '../../components/ui/States'
import { isoDate } from '../../lib/time'
import '../../styles/modules/progress.css'

type Tab = 'daily' | 'weekly' | 'topics' | 'evidence'
const HIDE_KEY = 'studymate.progress.hidden'
const WEEKLY_ITEMS = [
  'hours',
  'stars',
  'questions',
  'tests',
  'assets',
  'tasks',
  'weak',
  'keep',
] as const

/** Progress (Q3, A18): Daily and Weekly views, weak and strong topics, and the evidence behind
 *  study time. Stars and progress are private to the student. */
export default function ProgressPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<Tab>('daily')
  const [hidden, setHidden] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem(HIDE_KEY) ?? '[]'),
  )

  usePageSettings(
    t('nav.progress'),
    <div className="sm-prog-settings">
      <div className="sm-prog-set-label">{t('progress.weeklyItems')}</div>
      {WEEKLY_ITEMS.map((k) => (
        <label key={k} className="sm-toggle-row">
          <span>{t(`progress.item.${k}`)}</span>
          <input
            type="checkbox"
            className="sm-switch"
            checked={!hidden.includes(k)}
            onChange={(e) => {
              const next = e.target.checked ? hidden.filter((x) => x !== k) : [...hidden, k]
              setHidden(next)
              localStorage.setItem(HIDE_KEY, JSON.stringify(next))
            }}
          />
        </label>
      ))}
    </div>,
    [hidden],
  )

  return (
    <div className="sm-prog-root">
      <div className="sm-prog-header">
        <nav className="sm-prog-tabs" role="tablist" aria-label={t('progress.views')}>
          {(['daily', 'weekly', 'topics', 'evidence'] as Tab[]).map((k) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              className={`sm-prog-tab ${tab === k ? 'is-active' : ''}`}
              onClick={() => setTab(k)}
            >
              {t(`progress.tab.${k}`)}
            </button>
          ))}
        </nav>
        <span className="sm-prog-privacy-pill">
          <Lock size={11} aria-hidden /> {t('progress.private')}
        </span>
      </div>
      {tab === 'daily' && <Daily />}
      {tab === 'weekly' && <Weekly hidden={hidden} />}
      {tab === 'topics' && <Topics />}
      {tab === 'evidence' && <Evidence />}
    </div>
  )
}

function Card({
  icon,
  title,
  pill,
  children,
}: {
  icon: ReactNode
  title: string
  pill?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="sm-prog-card">
      <div className="sm-prog-card-head">
        <div className="sm-prog-card-title-wrap">
          <span className="sm-prog-icon-badge">{icon}</span>
          <h3 className="sm-prog-card-title">{title}</h3>
        </div>
        {pill}
      </div>
      {children}
    </section>
  )
}

function Daily() {
  const { t, i18n } = useTranslation()
  const daily = useDaily()
  const stars = useQuery({
    queryKey: ['progress', 'stars'],
    queryFn: () => api<Model<'StarProgress'>>('/progress/stars'),
  })
  const [ledger, setLedger] = useState(false)
  const [allLeft, setAllLeft] = useState(false)
  if (daily.isPending) return <Loading />
  if (daily.isError) return <ErrorState error={daily.error} onRetry={() => daily.refetch()} />
  const d = daily.data
  const [normal, good, excellent] = (stars.data?.day_levels ?? [26, 51, 100]) as number[]
  const max = excellent * 1.2
  const pct = Math.min(100, Math.round((d.stars / max) * 100))
  const next =
    d.stars < normal
      ? ['normal', normal]
      : d.stars < good
        ? ['good', good]
        : d.stars < excellent
          ? ['excellent', excellent]
          : null
  const tone =
    d.label === 'excellent' || d.label === 'good'
      ? 'tone-sage'
      : d.label === 'normal'
        ? 'tone-amber'
        : ''
  const list = [
    ...d.left.map((x) => ({ ...x, done: false })),
    ...d.done.map((x) => ({ ...x, done: true })),
  ]
  const week = stars.data?.days ?? []
  const wd = new Intl.DateTimeFormat(i18n.language, { weekday: 'short' })

  return (
    <>
      <div className="sm-prog-hero-grid">
        <Card
          icon={<Star size={14} aria-hidden />}
          title={t('progress.gauge')}
          pill={<span className={`sm-prog-pill ${tone}`}>{t(`stars.label.${d.label}`)}</span>}
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <span className="sm-prog-big-num">{Math.round(d.stars)}</span>
              <span className="sm-prog-big-unit">{t('progress.starsToday')}</span>
            </div>
            <div className="text-[11.5px] font-semibold text-ink-2">
              {next
                ? t('progress.toNext', {
                    n: Math.ceil(Number(next[1]) - d.stars),
                    label: t(`stars.label.${next[0]}`),
                  })
                : t('progress.topReached')}
            </div>
          </div>
          <div
            className="sm-prog-gauge-track"
            role="progressbar"
            aria-valuenow={Math.round(d.stars)}
            aria-valuemin={0}
            aria-valuemax={Math.round(max)}
            aria-label={t('progress.gauge')}
          >
            <div className={`sm-prog-gauge-fill ${tone}`} style={{ width: `${pct}%` }} />
          </div>
          <div className="sm-prog-gauge-ticks">
            {[
              ['low', `0–${normal - 1}`],
              ['normal', `${normal}–${good - 1}`],
              ['good', `${good}–${excellent - 1}`],
              ['excellent', `${excellent}+`],
            ].map(([id, range]) => (
              <div key={id} className={`sm-prog-tick ${d.label === id ? 'is-current' : ''}`}>
                <span className="sm-prog-tick-range">{range}</span>
                <span className="sm-prog-tick-name">{t(`stars.label.${id}`)}</span>
              </div>
            ))}
          </div>
          <button
            type="button"
            className="sm-prog-detail-btn"
            aria-expanded={ledger}
            onClick={() => setLedger((l) => !l)}
          >
            {ledger ? <ChevronUp size={12} aria-hidden /> : <ChevronDown size={12} aria-hidden />}{' '}
            {ledger ? t('progress.hideDetail') : t('progress.showDetail')}
          </button>
          {ledger && (
            <div className="sm-prog-detail-box">
              <div className="text-[11.5px] font-bold text-ink">
                {t('progress.levelsHint', { normal, good, excellent })}
              </div>
              <div className="sm-prog-note-strip">
                <ShieldCheck size={12} aria-hidden /> <span>{t('progress.starsNote')}</span>
              </div>
            </div>
          )}
        </Card>

        <Card
          icon={<Flame size={14} aria-hidden />}
          title={t('progress.streak')}
          pill={
            <span className={`sm-prog-pill ${d.label !== 'low' ? 'tone-sage' : 'tone-amber'}`}>
              {d.label !== 'low' ? t('progress.secured') : t('progress.reach', { n: normal })}
            </span>
          }
        >
          <div className="flex items-baseline gap-1.5">
            <span className="sm-prog-big-num">{d.streak}</span>
            <span className="sm-prog-big-unit">{t('progress.days')}</span>
          </div>
          <div className="sm-prog-streak-dots" aria-label={t('progress.streakWeek')}>
            {week.map((day) => {
              const state = day.rest_day ? 'is-rest' : day.label !== 'low' ? 'is-hit' : ''
              const today = day.on_date === isoDate()
              return (
                <div
                  key={day.on_date}
                  className={`sm-prog-sdot ${state} ${today ? 'is-today' : ''}`}
                >
                  <span className="sm-prog-sdot-circle">
                    {day.rest_day ? 'R' : day.label !== 'low' ? '✓' : '·'}
                  </span>
                  <span>{wd.format(new Date(`${day.on_date}T00:00:00`))}</span>
                </div>
              )
            })}
          </div>
          <div className="sm-prog-note-strip">{t('progress.streakRule', { n: normal })}</div>
        </Card>
      </div>

      <div className="sm-prog-metrics-grid">
        <Card
          icon={<Clock size={14} aria-hidden />}
          title={t('progress.hours')}
          pill={<span className="sm-prog-pill">{t('dashboard.today')}</span>}
        >
          <div>
            <span className="sm-prog-big-num">{(d.minutes / 60).toFixed(1)}</span>
            <span className="sm-prog-big-unit">{t('progress.hrs')}</span>
          </div>
          <div className="sm-prog-card-sub">
            {t('progress.confidence', { pct: Math.round(d.minutes_confidence * 100) })}
          </div>
        </Card>
        <Card
          icon={<HelpCircle size={14} aria-hidden />}
          title={t('progress.questions')}
          pill={
            <span className="sm-prog-pill tone-sage">
              {t('progress.tests', { count: d.tests_done })}
            </span>
          }
        >
          <div>
            <span className="sm-prog-big-num">{d.questions}</span>
            <span className="sm-prog-big-unit">{t('progress.questionsUnit')}</span>
          </div>
        </Card>
        <Card
          icon={<BookOpen size={14} aria-hidden />}
          title={t('progress.assetsMade')}
          pill={<span className="sm-prog-pill tone-sage">{t('progress.verified')}</span>}
        >
          <div>
            <span className="sm-prog-big-num">{d.assets_made}</span>
            <span className="sm-prog-big-unit">{t('progress.assetsUnit')}</span>
          </div>
        </Card>
        <Card
          icon={<ListChecks size={14} aria-hidden />}
          title={t('progress.doneLeft')}
          pill={
            <span className="sm-prog-pill">
              {d.done.length}/{list.length}
            </span>
          }
        >
          {list.length === 0 ? (
            <div className="sm-prog-card-sub">{t('progress.nothingToday')}</div>
          ) : (
            (allLeft ? list : list.slice(0, 1)).map((x, i) => (
              <div key={`${x.kind}${x.id}`} className="sm-prog-task-item">
                <span className={`sm-prog-task-text ${x.done ? 'line-through' : ''}`}>
                  {i + 1}. {x.title}
                </span>
                <span className={`sm-prog-pill ${x.done ? 'tone-sage' : 'tone-amber'}`}>
                  {x.done ? t('schedule.done') : t('progress.left')}
                </span>
              </div>
            ))
          )}
          {list.length > 1 && (
            <button
              type="button"
              className="sm-prog-detail-btn"
              aria-expanded={allLeft}
              onClick={() => setAllLeft((a) => !a)}
            >
              {allLeft
                ? t('progress.hideDetail')
                : t('progress.showMore', { count: list.length - 1 })}
            </button>
          )}
        </Card>
      </div>
    </>
  )
}

function Weekly({ hidden }: { hidden: string[] }) {
  const { t, i18n } = useTranslation()
  const weekly = useWeekly()
  const week = useWeek()
  if (weekly.isPending || week.isPending) return <Loading />
  if (weekly.isError) return <ErrorState error={weekly.error} onRetry={() => weekly.refetch()} />
  const w = weekly.data
  const days = week.data?.days ?? []
  const max = Math.max(60, ...days.map((d) => Math.max(d.planned_minutes, d.actual_minutes)))
  const wd = new Intl.DateTimeFormat(i18n.language, { weekday: 'short' })
  const show = (k: string) => !hidden.includes(k)
  const change = (v: number | null | undefined) =>
    v == null ? null : (
      <span className={`sm-prog-pill ${v >= 0 ? 'tone-sage' : 'tone-amber'}`}>
        {v >= 0 ? <TrendingUp size={11} aria-hidden /> : <TrendingDown size={11} aria-hidden />}{' '}
        {v >= 0 ? '+' : ''}
        {Math.round(v * 100)}%
      </span>
    )

  return (
    <>
      {show('hours') && (
        <Card
          icon={<Clock size={14} aria-hidden />}
          title={t('progress.weekHours')}
          pill={change(w.minutes_change)}
        >
          <div className="sm-prog-chart-wrap">
            <div className="sm-prog-chart-area" role="img" aria-label={t('progress.weekChart')}>
              {days.map((d) => (
                <div key={d.on_date} className="sm-prog-bar-col">
                  <span className="sm-prog-bar-val">{(d.actual_minutes / 60).toFixed(1)}h</span>
                  <div className="sm-prog-dual-bar" style={{ height: 120 }}>
                    <div
                      className="sm-prog-bar-rect"
                      style={{ height: `${(d.actual_minutes / max) * 100}%` }}
                    />
                    <div
                      className="sm-prog-dual-line"
                      style={{ bottom: `${(d.planned_minutes / max) * 100}%` }}
                    />
                  </div>
                  <span className="sm-prog-bar-day">
                    {wd.format(new Date(`${d.on_date}T00:00:00`))}
                  </span>
                </div>
              ))}
            </div>
          </div>
          <div className="sm-prog-card-sub">
            {t('progress.weekTotal', { h: (w.minutes / 60).toFixed(1) })}
          </div>
        </Card>
      )}
      <div className="sm-prog-weekly-grid">
        {show('stars') && (
          <Card
            icon={<Star size={14} aria-hidden />}
            title={t('progress.weekStars')}
            pill={change(w.stars_change)}
          >
            <span className="sm-prog-big-num">{Math.round(w.stars)}</span>{' '}
            <span className="sm-prog-big-unit">{t(`stars.label.${w.label}`)}</span>
          </Card>
        )}
        {show('questions') && (
          <Card icon={<HelpCircle size={14} aria-hidden />} title={t('progress.questions')}>
            <span className="sm-prog-big-num">{w.questions}</span>
          </Card>
        )}
        {show('tests') && (
          <Card icon={<ListChecks size={14} aria-hidden />} title={t('progress.testsDone')}>
            <span className="sm-prog-big-num">{w.tests_done}</span>
          </Card>
        )}
        {show('assets') && (
          <Card icon={<BookOpen size={14} aria-hidden />} title={t('progress.assetsMade')}>
            <span className="sm-prog-big-num">{w.assets_made}</span>
          </Card>
        )}
        {show('tasks') && (
          <Card icon={<ListChecks size={14} aria-hidden />} title={t('progress.tasksDone')}>
            <span className="sm-prog-big-num">{w.tasks_done}</span>
          </Card>
        )}
        {show('keep') && w.keep_rate != null && (
          <Card icon={<ShieldCheck size={14} aria-hidden />} title={t('progress.keepRate')}>
            <span className="sm-prog-big-num">{Math.round(w.keep_rate * 100)}%</span>
            <div className="sm-prog-card-sub">{t('progress.keepHint')}</div>
          </Card>
        )}
      </div>
      {show('weak') && (
        <Card icon={<TrendingDown size={14} aria-hidden />} title={t('progress.weakWeek')}>
          {w.weak_topics.length === 0 ? (
            <div className="sm-prog-card-sub">{t('progress.noWeak')}</div>
          ) : (
            <TopicList items={w.weak_topics} />
          )}
        </Card>
      )}
    </>
  )
}

function TopicList({ items }: { items: Model<'TopicState'>[] }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <div className="flex flex-col gap-2">
      {items.map((x) => (
        <div key={x.asset_id} className="sm-prog-topic-item">
          <div className="sm-prog-topic-top">
            <span className="sm-prog-topic-name">{x.title}</span>
            <span className={`sm-prog-pill ${x.weak ? 'tone-amber' : x.strong ? 'tone-sage' : ''}`}>
              {Math.round(x.mastery * 100)}%
            </span>
          </div>
          <div className="sm-prog-bar-mini">
            <div
              className="sm-prog-bar-mini-fill"
              style={{ width: `${Math.round(x.mastery * 100)}%` }}
            />
          </div>
          <div className="sm-prog-topic-meta">{t('progress.answers', { count: x.answers })}</div>
          <div className="sm-prog-topic-actions">
            {x.book_id && (
              <button
                type="button"
                className="sm-prog-btn"
                onClick={() => navigate(`/books/${x.book_id}/assets/${x.asset_id}`)}
              >
                {t('progress.openAsset')}
              </button>
            )}
            {x.weak && (
              <button
                type="button"
                className="sm-prog-btn"
                onClick={() =>
                  navigate(`/exams?weak=1${x.course_id ? `&course=${x.course_id}` : ''}`)
                }
              >
                {t('progress.practise')}
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function Topics() {
  const { t } = useTranslation()
  const mastery = useQuery({
    queryKey: ['progress', 'mastery'],
    queryFn: () => api<Model<'TopicState'>[]>('/progress/mastery'),
  })
  if (mastery.isPending) return <Loading />
  if (mastery.isError) return <ErrorState error={mastery.error} onRetry={() => mastery.refetch()} />
  const weak = mastery.data.filter((x) => x.weak).sort((a, b) => a.mastery - b.mastery)
  const strong = mastery.data.filter((x) => x.strong).sort((a, b) => b.mastery - a.mastery)
  if (mastery.data.length === 0)
    return <Empty title={t('progress.noTopics')} hint={t('progress.noTopicsHint')} />
  return (
    <div className="sm-prog-two-col">
      <Card
        icon={<TrendingDown size={14} aria-hidden />}
        title={t('progress.weak')}
        pill={<span className="sm-prog-pill tone-amber">{weak.length}</span>}
      >
        {weak.length ? (
          <TopicList items={weak} />
        ) : (
          <div className="sm-prog-card-sub">{t('progress.noWeak')}</div>
        )}
      </Card>
      <Card
        icon={<TrendingUp size={14} aria-hidden />}
        title={t('progress.strong')}
        pill={<span className="sm-prog-pill tone-sage">{strong.length}</span>}
      >
        {strong.length ? (
          <TopicList items={strong} />
        ) : (
          <div className="sm-prog-card-sub">{t('progress.noStrong')}</div>
        )}
      </Card>
    </div>
  )
}

function Evidence() {
  const { t } = useTranslation()
  const end = isoDate()
  const start = isoDate(new Date(Date.now() - 6 * 86_400_000))
  const events = useQuery({
    queryKey: ['progress', 'study-time', start, end],
    queryFn: () => api<Model<'StudyTimeEvent'>[]>(`/study-time?start=${start}&end=${end}`),
  })
  if (events.isPending) return <Loading />
  if (events.isError) return <ErrorState error={events.error} onRetry={() => events.refetch()} />
  if (events.data.length === 0)
    return <Empty title={t('progress.noEvidence')} hint={t('progress.noEvidenceHint')} />
  return (
    <Card icon={<ShieldCheck size={14} aria-hidden />} title={t('progress.evidence')}>
      <div className="sm-prog-card-sub mb-2">{t('progress.evidenceHint')}</div>
      {[...events.data].reverse().map((e) => (
        <div key={e.id} className="sm-prog-ledger-row">
          <div className="sm-prog-ledger-main">
            <span className="sm-prog-ledger-title">
              {t(`progress.source.${e.source}`, { defaultValue: e.source })}
            </span>
            <span className="sm-prog-ledger-sub">
              {e.on_date} ·{' '}
              {new Date(e.started_at).toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit',
              })}
              –{new Date(e.ended_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>
          <span className="sm-prog-pill tone-terracotta">
            {Math.round(e.minutes)} {t('studio.min')}
          </span>
        </div>
      ))}
    </Card>
  )
}
