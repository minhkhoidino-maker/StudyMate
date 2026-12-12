import {
  BarChart3,
  Bell,
  BookOpen,
  CalendarDays,
  ChevronLeft,
  Library,
  ListChecks,
  Settings,
  User,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useLocation } from 'react-router'

import { useToday } from '../api/hooks/dashboard'
import { useNotifications } from '../api/hooks/notifications'
import { ButlerPanel } from '../components/butler/ButlerPanel'
import { NotificationPopover } from '../components/NotificationPopover'
import { Ticker } from '../components/Ticker'
import '../styles/modules/butler.css'
import '../styles/modules/dashboard.css'
import { NAV, pageName } from './pages'
import { ShellContext, type ShellApi, type Toast } from './shellContext'

const ICONS: Record<(typeof NAV)[number], LucideIcon> = {
  courses: Library,
  schedule: CalendarDays,
  lecture: BookOpen,
  exams: ListChecks,
  progress: BarChart3,
  account: User,
}

const NAV_KEY = 'studymate.navCollapsed'

/**
 * The studio shell of the design prototype: header (wordmark home button, live ticker, bell,
 * page settings), the collapsible module rail, the page stage, the Butler and the settings drawer.
 */
export function Shell() {
  const { t } = useTranslation()
  const location = useLocation()
  const page = pageName(location.pathname)
  const today = useToday()
  const notifications = useNotifications()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(NAV_KEY) === '1')
  const [bellOpen, setBellOpen] = useState(false)
  const [butlerOpen, setButlerOpen] = useState(false)
  const [prefill, setPrefill] = useState<{ text: string; n: number } | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [settings, setSettings] = useState<{ title: string; body: ReactNode } | null>(null)
  const [toasts, setToasts] = useState<Toast[]>([])
  const toastId = useRef(1)
  const drawerRef = useRef<HTMLElement>(null)

  const unread = (notifications.data ?? []).filter((n) => !n.read).length
  const missionsLeft = (today.data?.sessions ?? []).filter((s) => s.status === 'planned').length

  useEffect(() => {
    localStorage.setItem(NAV_KEY, collapsed ? '1' : '0')
  }, [collapsed])

  useEffect(() => {
    setBellOpen(false)
    setDrawerOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!drawerOpen) return
    drawerRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setDrawerOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [drawerOpen])

  const toast = useCallback((text: string, opts?: { star?: boolean }) => {
    const id = toastId.current++
    setToasts((list) => [...list, { id, text, star: opts?.star }])
    window.setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), 2600)
  }, [])

  const api = useMemo<ShellApi>(
    () => ({
      toast,
      setPageSettings: setSettings,
      askButler: (text) => {
        setButlerOpen(true)
        setPrefill({ text, n: Date.now() })
      },
    }),
    [toast],
  )

  const stageMode =
    page === 'book' ? 'whiteboard-mode' : page === 'dashboard' ? 'dashboard-mode' : ''

  return (
    <ShellContext.Provider value={api}>
      <div className={`app-shell ${collapsed ? 'nav-collapsed' : ''}`}>
        <a href="#moduleStage" className="sm-skip-link">
          {t('common.skipToContent')}
        </a>
        <header className="room-header">
          <Link to="/" className="brand-home-btn" aria-label={t('nav.dashboard')}>
            <span className="brand-icon" aria-hidden>
              <BookOpen size={14} />
            </span>
            <span className="brand-wordmark">StudyMate</span>
          </Link>

          <Ticker today={today.data} />

          <div className="header-actions">
            <div className="relative">
              <button
                type="button"
                className="ctrl-pill btn"
                aria-label={t('notifications.open', { count: unread })}
                aria-expanded={bellOpen}
                onClick={() => {
                  setBellOpen((o) => !o)
                  setButlerOpen(false)
                }}
              >
                <Bell size={14} aria-hidden />
                {unread > 0 && <span className="bell-badge">{unread > 99 ? '99+' : unread}</span>}
              </button>
            </div>
            <button
              type="button"
              className="ctrl-pill btn"
              aria-expanded={drawerOpen}
              disabled={!settings}
              onClick={() => setDrawerOpen(true)}
            >
              <Settings size={14} aria-hidden />
              <span>{t('common.settings')}</span>
            </button>
          </div>
        </header>

        <div className={`floating-nav-wrap ${collapsed ? 'collapsed' : ''}`}>
          <button
            type="button"
            className="nav-toggle-btn"
            aria-expanded={!collapsed}
            aria-controls="floatingModules"
            onClick={() => setCollapsed((c) => !c)}
          >
            <ChevronLeft className="toggle-chevron" aria-hidden />
            <span className="toggle-label">{collapsed ? t('nav.show') : t('nav.hide')}</span>
          </button>
          <nav className="floating-modules" id="floatingModules" aria-label={t('nav.label')}>
            {NAV.map((key) => {
              const Icon = ICONS[key]
              return (
                <NavLink
                  key={key}
                  to={`/${key}`}
                  className={({ isActive }) =>
                    `mod-btn ${isActive || page === key ? 'active' : ''}`
                  }
                  tabIndex={collapsed ? -1 : 0}
                >
                  <span className="flex items-center gap-2">
                    <Icon className="mod-icon" aria-hidden />
                    <span className="mod-label">{t(`nav.${key}`)}</span>
                  </span>
                  {key === 'schedule' && missionsLeft > 0 && (
                    <span
                      className="mod-dot"
                      aria-label={t('nav.missionsLeft', { count: missionsLeft })}
                    >
                      {missionsLeft}
                    </span>
                  )}
                </NavLink>
              )
            })}
          </nav>
        </div>

        <main id="moduleStage" key={page} className={`${stageMode} sm-trans-zoom`} tabIndex={-1}>
          <Outlet />
        </main>

        <div id="smToastHost" aria-live="polite">
          {toasts.map((x) => (
            <div key={x.id} className={`sm-toast ${x.star ? 'star' : ''}`}>
              {x.text}
            </div>
          ))}
        </div>

        <div className="sm-bs-root">
          <ButlerPanel
            open={butlerOpen}
            onOpenChange={(o) => {
              setButlerOpen(o)
              if (o) setBellOpen(false)
            }}
            prefill={prefill}
          />
          {bellOpen && (
            <NotificationPopover
              items={notifications.data ?? []}
              onClose={() => setBellOpen(false)}
            />
          )}
          {drawerOpen && settings && (
            <>
              <div className="sm-drawer-backdrop" onClick={() => setDrawerOpen(false)} />
              <aside
                className="sm-drawer is-open"
                role="dialog"
                aria-modal="true"
                aria-labelledby="sm-drawer-title"
                ref={drawerRef}
                tabIndex={-1}
              >
                <div className="sm-drawer-head">
                  <div className="sm-drawer-title-wrap">
                    <span className="sm-drawer-icon">
                      <Settings size={14} aria-hidden />
                    </span>
                    <h3 className="serif-display sm-drawer-title" id="sm-drawer-title">
                      {t('common.settingsFor', { page: settings.title })}
                    </h3>
                  </div>
                  <button
                    type="button"
                    className="sm-bt-icon-btn"
                    aria-label={t('common.close')}
                    onClick={() => setDrawerOpen(false)}
                  >
                    <X size={14} aria-hidden />
                  </button>
                </div>
                <div className="sm-drawer-body">{settings.body}</div>
              </aside>
            </>
          )}
        </div>
      </div>
    </ShellContext.Provider>
  )
}
