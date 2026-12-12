import { AlertTriangle, Flame, LayoutGrid, Plus, Star } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useBookCards } from '../../api/hooks/books'
import { useDaily, useReadiness, useToday } from '../../api/hooks/dashboard'
import { useTasks, useWeek } from '../../api/hooks/planner'
import { usePageSettings } from '../../app/shellContext'
import { BookSpread } from '../../components/BookSpread'
import { IngestModal } from '../../components/IngestModal'
import { Loading } from '../../components/ui/States'
import { daysUntil } from '../../lib/time'
import '../../styles/modules/dashboard.css'
import {
  BAY_COUNT,
  createShelf,
  placeBooks,
  saveMove,
  type Shelf,
  type ShelfBook,
} from './shelfEngine'

const SORT_KEY = 'studymate.dashboard.sort'
const HUD_KEY = 'studymate.dashboard.hud'

/**
 * The Dashboard (Q4 main page): Book cards on the 3D study shelf, and the HUD on the right —
 * daily progress, the weekly ring, exam readiness with the mock exam hint, and Add material.
 */
export default function DashboardPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [sort, setSort] = useState(() => localStorage.getItem(SORT_KEY) ?? 'deadline')
  const [hudOpen, setHudOpen] = useState(() => localStorage.getItem(HUD_KEY) !== '0')
  const cards = useBookCards(undefined, sort)
  const daily = useDaily()
  const week = useWeek()
  const readiness = useReadiness()
  const today = useToday()
  const tasks = useTasks()
  const [openId, setOpenId] = useState<number | null>(null)
  const [ingest, setIngest] = useState<{ label?: string } | null>(null)
  const [bay, setBay] = useState(-1)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const shelfRef = useRef<Shelf | null>(null)

  const books = useMemo(() => (cards.data ?? []).filter((c) => !c.book.deleted_at), [cards.data])
  const [places, setPlaces] = useState(() => new Map<number, { bay: number; slot: number }>())
  useEffect(() => {
    setPlaces(placeBooks(books.map((c) => ({ id: c.book.id, courseId: c.book.course_id }))))
  }, [books])

  const shelfBooks = useMemo<ShelfBook[]>(
    () =>
      books.flatMap((c) => {
        const p = places.get(c.book.id)
        if (!p) return []
        return [
          {
            id: c.book.id,
            title: c.book.name,
            code: c.course_code,
            stars: c.stars,
            status: c.book.status,
            theme: c.book.course_id,
            bay: p.bay,
            slot: p.slot,
          },
        ]
      }),
    [books, places],
  )
  const latest = useRef({ shelfBooks, hudOpen, books })
  latest.current = { shelfBooks, hudOpen, books }

  useEffect(() => {
    if (!canvasRef.current) return
    const shelf = createShelf(canvasRef.current, {
      books: () => latest.current.shelfBooks,
      hudOpen: () => latest.current.hudOpen,
      navCollapsed: () =>
        document.querySelector('.app-shell')?.classList.contains('nav-collapsed') ?? false,
      dark: () => document.documentElement.dataset.theme === 'dark',
      onOpen: (id) => setOpenId(id),
      onEmptySlot: (b, s) =>
        setIngest({ label: t('dashboard.slotLabel', { bay: b + 1, slot: s + 1 }) }),
      onMove: (id, b, s, swapped) => setPlaces((p) => saveMove(p, id, b, s, swapped)),
    })
    shelfRef.current = shelf
    return () => shelf.destroy()
  }, [t])

  usePageSettings(
    t('nav.dashboard'),
    <div className="sm-set-group">
      <div className="sm-set-card">
        <div className="sm-set-title">{t('dashboard.sortTitle')}</div>
        <div className="sm-set-sub">{t('dashboard.sortHint')}</div>
        <div className="sm-set-seg">
          {['deadline', 'created', 'name'].map((s) => (
            <button
              key={s}
              type="button"
              className={sort === s ? 'is-active' : ''}
              aria-pressed={sort === s}
              onClick={() => {
                setSort(s)
                localStorage.setItem(SORT_KEY, s)
              }}
            >
              {t(`dashboard.sort.${s}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="sm-set-card">
        <div className="sm-set-row">
          <div>
            <div className="sm-set-title" id="hud-default">
              {t('dashboard.hudDefault')}
            </div>
            <div className="sm-set-sub">{t('dashboard.hudDefaultHint')}</div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={hudOpen}
            aria-labelledby="hud-default"
            className={`sm-switch ${hudOpen ? 'is-on' : ''}`}
            onClick={() => toggleHud()}
          />
        </div>
      </div>
      <div className="sm-set-card">
        <div className="sm-set-title">{t('dashboard.resetShelf')}</div>
        <div className="sm-set-sub">{t('dashboard.resetShelfHint')}</div>
        <button
          type="button"
          className="sm-dash-btn-sm mt-2"
          onClick={() => {
            localStorage.removeItem('studymate.shelf')
            setPlaces(placeBooks(books.map((c) => ({ id: c.book.id, courseId: c.book.course_id }))))
          }}
        >
          {t('dashboard.resetShelfButton')}
        </button>
      </div>
    </div>,
    [sort, hudOpen, books],
  )

  function toggleHud() {
    setHudOpen((o) => {
      localStorage.setItem(HUD_KEY, o ? '0' : '1')
      return !o
    })
  }

  function focusBay(b: number) {
    const next = bay === b && b !== -1 ? -1 : b
    setBay(next)
    shelfRef.current?.focusBay(next)
  }

  const d = daily.data
  const missions = today.data?.sessions ?? []
  const done = missions.filter((s) => s.status === 'done').length
  const planned = (week.data?.days ?? []).reduce((n, x) => n + x.planned_minutes, 0)
  const studied = (week.data?.days ?? []).reduce((n, x) => n + x.actual_minutes, 0)
  const pct = planned ? Math.min(100, Math.round((studied / planned) * 100)) : 0
  const r = 23
  const circ = 2 * Math.PI * r
  const todayMin =
    (week.data?.days ?? []).find((x) => x.on_date === today.data?.on_date)?.actual_minutes ?? 0

  const nextExam = (tasks.data ?? [])
    .filter((x) => x.type === 'exam' && x.status !== 'done')
    .map((x) => ({ task: x, days: daysUntil(x.deadline) }))
    .filter((x) => x.days >= 0 && x.days <= 3)
    .sort((a, b) => a.days - b.days)[0]
  const risky = (today.data?.deadlines ?? []).filter((x) => x.risk === 'red')
  const hidden = books.length - shelfBooks.length
  const openCard = books.find((c) => c.book.id === openId)

  return (
    <div className="relative h-full w-full">
      <canvas ref={canvasRef} id="studioCanvas" aria-hidden />

      {/* The shelf for keyboards and screen readers: the same Books as a list. */}
      <nav className="sm-visually-hidden" aria-label={t('dashboard.shelfList')}>
        <ul>
          {books.map((c) => (
            <li key={c.book.id}>
              <button type="button" onClick={() => setOpenId(c.book.id)}>
                {c.book.name} · {c.course_code} · {t(`book.status.${c.book.status}`)}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <div id="dashboardHudHost">
        <div className={`sm-dash-overlay ${hudOpen ? '' : 'hud-closed'}`}>
          <div className="sm-dash-top-row">
            {risky.length > 0 ? (
              <div className="sm-dash-banner" role="status">
                <span className="sm-dash-banner-icon">
                  <AlertTriangle size={14} aria-hidden />
                </span>
                <div className="sm-dash-banner-body">
                  <span className="sm-dash-banner-tag">{t('dashboard.riskTag')}</span>
                  <span>
                    {t('dashboard.riskText', { title: risky[0].title, count: risky.length })}
                  </span>
                </div>
                <div className="sm-dash-banner-actions">
                  <button
                    type="button"
                    className="sm-dash-btn-sm"
                    onClick={() => navigate('/schedule')}
                  >
                    {t('dashboard.openSchedule')}
                  </button>
                </div>
              </div>
            ) : (
              <span />
            )}
          </div>
          {cards.isPending && <Loading label={t('dashboard.loadingShelf')} />}
          {!cards.isPending && books.length === 0 && (
            <div className="sm-dash-empty pointer-events-auto mx-auto max-w-sm rounded-2xl border border-line bg-surface p-5 text-center shadow-lg">
              <p className="text-sm font-semibold text-ink">{t('dashboard.emptyTitle')}</p>
              <p className="mt-1 text-xs text-muted">{t('dashboard.emptyHint')}</p>
              <button type="button" className="sm-btn-primary mt-3" onClick={() => setIngest({})}>
                <Plus size={12} aria-hidden /> {t('dashboard.addMaterial')}
              </button>
            </div>
          )}
          {hidden > 0 && (
            <button
              type="button"
              className="sm-dash-btn-sm pointer-events-auto self-center"
              onClick={() => navigate('/courses')}
            >
              {t('dashboard.moreOnCourses', { count: hidden })}
            </button>
          )}
        </div>

        <div className="sm-dash-dock-wrap">
          <button
            type="button"
            className={`sm-dash-hud-toggle ${hudOpen ? 'is-open' : ''}`}
            aria-expanded={hudOpen}
            onClick={toggleHud}
          >
            <LayoutGrid size={13} aria-hidden />
            <span>{t('dashboard.hud')}</span>
          </button>
          {hudOpen && (
            <div className="sm-dash-dock">
              <button
                type="button"
                className="sm-dash-card is-clickable text-left"
                onClick={() => navigate('/progress')}
              >
                <div className="sm-dash-card-head">
                  <span className="sm-dash-card-title">{t('dashboard.daily')}</span>
                  {d && (
                    <span
                      className={`sm-dash-pill ${d.label === 'good' || d.label === 'excellent' ? 'sage' : ''}`}
                    >
                      {t(`stars.label.${d.label}`)}
                    </span>
                  )}
                </div>
                <div className="sm-dash-stars-row">
                  <span className="sm-dash-big-num">
                    <Star size={16} aria-hidden /> {Math.round(d?.stars ?? 0)}
                  </span>
                  <span className="sm-dash-pill amber">
                    <Flame size={11} aria-hidden />{' '}
                    {t('dashboard.streak', { count: d?.streak ?? 0 })}
                  </span>
                </div>
                <div className="sm-dash-meta-row">
                  <span>
                    {t('dashboard.missions')}:{' '}
                    <strong>{t('dashboard.done', { count: done })}</strong> ·{' '}
                    {t('dashboard.left', { count: missions.length - done })}
                  </span>
                  <span className="font-semibold text-accent-strong" aria-hidden>
                    →
                  </span>
                </div>
              </button>

              <div className="sm-dash-card">
                <div className="sm-dash-card-head">
                  <span className="sm-dash-card-title">{t('dashboard.weekly')}</span>
                  <span className="text-[11px] font-bold text-ok">{pct}%</span>
                </div>
                <div className="sm-dash-ring-row">
                  <svg
                    className="sm-dash-ring-svg"
                    viewBox="0 0 58 58"
                    role="img"
                    aria-label={t('dashboard.weeklyAria', { pct })}
                  >
                    <circle
                      cx="29"
                      cy="29"
                      r={r}
                      fill="none"
                      stroke="var(--sm-surface-3)"
                      strokeWidth="5.5"
                    />
                    <circle
                      cx="29"
                      cy="29"
                      r={r}
                      fill="none"
                      stroke="var(--sm-accent)"
                      strokeWidth="5.5"
                      strokeLinecap="round"
                      strokeDasharray={circ.toFixed(2)}
                      strokeDashoffset={(circ * (1 - pct / 100)).toFixed(2)}
                      transform="rotate(-90 29 29)"
                    />
                    <text
                      x="29"
                      y="33"
                      textAnchor="middle"
                      fontSize="11.5"
                      fontWeight="700"
                      fill="var(--sm-ink)"
                    >
                      {pct}%
                    </text>
                  </svg>
                  <div className="sm-dash-ring-info">
                    <div className="sm-dash-ring-val">
                      {(studied / 60).toFixed(1)} / {(planned / 60).toFixed(1)}h
                    </div>
                    <div className="sm-dash-ring-sub">
                      {t('dashboard.today')}: <strong>{(todayMin / 60).toFixed(1)}h</strong>
                    </div>
                  </div>
                </div>
              </div>

              <div className="sm-dash-card">
                <div className="sm-dash-card-head">
                  <span className="sm-dash-card-title">{t('dashboard.readiness')}</span>
                  <span className="text-[11px] text-muted">
                    {t('dashboard.courses', { count: readiness.data?.length ?? 0 })}
                  </span>
                </div>
                <div className="sm-dash-readiness-list">
                  {(readiness.data ?? [])
                    .filter((c) => c.percent !== null)
                    .slice(0, 4)
                    .map((c) => {
                      const p = c.percent ?? 0
                      const color =
                        p >= 75 ? 'var(--sm-ok)' : p >= 50 ? 'var(--sm-accent)' : 'var(--sm-bad)'
                      return (
                        <div key={c.code} className="sm-dash-readiness-item">
                          <div className="sm-dash-readiness-label">
                            <span className="max-w-[175px] truncate">{c.name}</span>
                            <span className="font-bold" style={{ color }}>
                              {p}%
                            </span>
                          </div>
                          <div className="sm-dash-bar-track">
                            <div
                              className="sm-dash-bar-fill"
                              style={{ width: `${p}%`, background: color }}
                            />
                          </div>
                        </div>
                      )
                    })}
                  {(readiness.data ?? []).every((c) => c.percent === null) && (
                    <div className="sm-set-sub">{t('dashboard.noReadiness')}</div>
                  )}
                </div>
                {nextExam && (
                  <button
                    type="button"
                    className="sm-dash-exam-cta"
                    onClick={() => navigate(`/exams?course=${nextExam.task.course_id}`)}
                  >
                    <span>
                      {t('dashboard.mockExam', {
                        title: nextExam.task.title,
                        count: nextExam.days,
                      })}
                    </span>
                    <span aria-hidden>→</span>
                  </button>
                )}
              </div>

              <button type="button" className="sm-dash-primary-cta" onClick={() => setIngest({})}>
                <Plus size={13} aria-hidden /> {t('dashboard.addMaterial')}
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="bay-chips" aria-label={t('dashboard.bays')}>
        <button
          type="button"
          className={`bay-chip ${bay === -1 ? 'active' : ''}`}
          aria-pressed={bay === -1}
          onClick={() => focusBay(-1)}
        >
          {t('dashboard.allBays', { count: BAY_COUNT })}
        </button>
        {Array.from({ length: BAY_COUNT }, (_, b) => (
          <button
            key={b}
            type="button"
            className={`bay-chip ${bay === b ? 'active' : ''}`}
            aria-pressed={bay === b}
            onClick={() => focusBay(b)}
          >
            0{b + 1}
          </button>
        ))}
      </div>

      {openCard && <BookSpread card={openCard} onClose={() => setOpenId(null)} />}
      {ingest && <IngestModal shelfLabel={ingest.label} onClose={() => setIngest(null)} />}
    </div>
  )
}
