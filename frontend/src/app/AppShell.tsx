import {
  BookOpen,
  CalendarDays,
  ChartLine,
  ClipboardCheck,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  MessageCircle,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Store,
  type LucideIcon,
} from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { useMe, useSignOut } from '../api/hooks/auth'
import { TankWindow } from '../components/aquarium/TankWindow'
import { useChatBackdrop, useSceneLevel } from '../components/aquarium/sceneSettings'
import { sceneFor } from '../components/aquarium/scenes'
import { CoinBadge } from '../components/CoinBadge'
import { FocusTimer } from '../components/FocusTimer'
import { NotificationBell } from '../components/NotificationBell'
import { Mascot } from '../components/Mascot'
import { panelIn, panelOut } from '../lib/motion'
import { ChatThread } from '../pages/chat/ChatThread'
import { LessonTab, type TreeJump } from '../pages/chat/LessonTree'
import { tabListKeys, trapTab, useDialogFocus } from './askPanelA11y'
import { subscribeAskPanel } from './askPanelBus'
import { applyTheme } from './theme'

// tone: the section's own icon color (tokens --color-icon-*), a full class so Tailwind keeps it
type NavItem = { to: string; key: string; icon: LucideIcon; tone: string }

const NAV: NavItem[] = [
  { to: '/dashboard', key: 'nav.dashboard', icon: LayoutDashboard, tone: 'text-icon-dashboard' },
  { to: '/chat', key: 'nav.chat', icon: MessageCircle, tone: 'text-icon-chat' },
  { to: '/courses', key: 'nav.courses', icon: GraduationCap, tone: 'text-accent' },
  { to: '/schedule', key: 'nav.schedule', icon: CalendarDays, tone: 'text-icon-schedule' },
  { to: '/exams', key: 'nav.exams', icon: ClipboardCheck, tone: 'text-icon-exams' },
  { to: '/library', key: 'nav.library', icon: BookOpen, tone: 'text-icon-library' },
  { to: '/progress', key: 'nav.progress', icon: ChartLine, tone: 'text-icon-progress' },
  { to: '/shop', key: 'nav.shop', icon: Store, tone: 'text-icon-shop' }, // PRG-07
]

const NAV_COLLAPSED_KEY = 'studymate.navCollapsed'

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(NAV_COLLAPSED_KEY) === '1'
  } catch {
    return false // storage blocked: the full sidebar
  }
}

function navClass(collapsed: boolean) {
  return ({ isActive }: { isActive: boolean }) =>
    `group/nav pressable relative flex h-8 items-center gap-2.5 rounded-md text-sm ${
      collapsed ? 'justify-center px-0' : 'px-2.5'
    } ${
      isActive
        ? 'bg-surface-2 font-medium text-ink'
        : 'text-muted hover:bg-surface-2 hover:text-ink'
    }`
}

/** A sidebar label: plain text, or in the folded sidebar a name that shows beside the icon on
 *  hover and keyboard focus. Hidden, it is not read; screen readers get the name from the
 *  link's or button's `aria-label`, which is set while the sidebar is folded. */
function NavLabel({ text, collapsed }: { text: string; collapsed: boolean }) {
  if (!collapsed) return <>{text}</>
  return (
    <span className="pointer-events-none absolute left-full z-30 ml-2 hidden rounded-md bg-ink px-2 py-1 text-xs font-medium whitespace-nowrap text-surface shadow-lg group-hover/nav:block group-focus-visible/nav:block max-md:hidden">
      {text}
    </span>
  )
}

/** Page context for the Ask panel, e.g. "/library?file=7" → "file:7" (spec: Global layout). */
function pageContext(pathname: string, search: string): string | null {
  const params = new URLSearchParams(search)
  for (const key of ['file', 'exam', 'session']) {
    const value = params.get(key)
    if (value) return `${key}:${value}`
  }
  return pathname.split('/')[1] || null
}

export function AppShell() {
  const { t } = useTranslation()
  const { data: user } = useMe()
  const signOut = useSignOut()
  const navigate = useNavigate()
  const location = useLocation()
  const [askOpen, setAskOpen] = useState(false)
  // CHT-17: the side chat has a Chat tab and a Lesson tab (the lesson's plan as a tree)
  const [askTab, setAskTab] = useState<'chat' | 'lesson'>('chat')
  const askPanelRef = useRef<HTMLElement>(null)
  useDialogFocus(askOpen, askPanelRef)
  const [askConversation, setAskConversation] = useState<number | null>(null)
  const [askFileId, setAskFileId] = useState<number | null>(null)
  const [askSessionKey, setAskSessionKey] = useState(0)
  const [jump, setJump] = useState<{ id: number; label: string; value: string } | null>(null)
  const [startLesson, setStartLesson] = useState<{ id: number; text: string } | null>(null)

  useEffect(() => {
    return subscribeAskPanel(({ fileId = null }) => {
      setAskFileId(fileId)
      setAskConversation(null)
      setAskTab('chat')
      setAskSessionKey((k) => k + 1)
      setAskOpen(true)
    })
  }, [])
  function startLessonFromFile() {
    setStartLesson((prev) => ({ id: (prev?.id ?? 0) + 1, text: t('chat.lesson.startPrompt') }))
    setAskTab('chat') // the lesson is started in the chat, with the file picker open
  }
  function jumpTo(to: TreeJump) {
    setJump((prev) => ({ id: (prev?.id ?? 0) + 1, ...to }))
    setAskTab('chat') // the jump is answered in the chat
  }
  const [collapsed, setCollapsed] = useState(readCollapsed) // folded sidebar, this device
  const onChat = location.pathname.startsWith('/chat')
  const onShop = location.pathname.startsWith('/shop') // the shop already has the big penguin
  const scene = sceneFor(location.pathname, location.search)
  const [sceneLevel] = useSceneLevel()
  const [chatBackdrop] = useChatBackdrop()
  // One actor per screen: the band's penguin while the band is on screen, else the seat penguin
  const [bandInView, setBandInView] = useState(false)
  const showBand = scene !== null && scene !== 'chat' && sceneLevel !== 'off'

  useEffect(() => {
    if (user) applyTheme(user.theme)
  }, [user])

  function toggleSidebar() {
    const next = !collapsed
    setCollapsed(next)
    try {
      localStorage.setItem(NAV_COLLAPSED_KEY, next ? '1' : '0')
    } catch {
      // storage blocked: the choice lasts until reload
    }
  }

  async function handleSignOut() {
    await signOut.mutateAsync()
    navigate('/', { replace: true })
  }

  return (
    <div className="flex h-full bg-frame">
      {/* Sidebar (md and up) */}
      <aside
        className={`hidden shrink-0 flex-col gap-6 py-4 md:flex ${collapsed ? 'w-16 px-3' : 'w-58 px-3'}`}
      >
        <div
          className={`flex items-center gap-1.5 text-base font-bold ${collapsed ? 'justify-center' : 'px-1.5'}`}
        >
          <Mascot size={30} />
          {collapsed ? <span className="sr-only">{t('app.name')}</span> : t('app.name')}
        </div>
        <nav aria-label={t('nav.main')} className="flex flex-col gap-0.5">
          {NAV.map(({ to, key, icon: Icon, tone }) => (
            <NavLink
              key={to}
              to={to}
              aria-label={collapsed ? t(key) : undefined}
              className={navClass(collapsed)}
            >
              <Icon
                size={16}
                strokeWidth={1.75}
                aria-hidden
                className={`nav-icon shrink-0 ${tone}`}
              />
              <NavLabel text={t(key)} collapsed={collapsed} />
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto flex flex-col gap-0.5">
          <NavLink
            to="/settings"
            aria-label={collapsed ? t('nav.settings') : undefined}
            className={navClass(collapsed)}
          >
            <Settings size={16} strokeWidth={1.5} aria-hidden className="shrink-0" />
            <NavLabel text={t('nav.settings')} collapsed={collapsed} />
          </NavLink>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-expanded={!collapsed}
            aria-label={collapsed ? t('nav.expand') : undefined}
            className={navClass(collapsed)({ isActive: false })}
          >
            {collapsed ? (
              <PanelLeftOpen size={16} strokeWidth={1.5} aria-hidden className="shrink-0" />
            ) : (
              <PanelLeftClose size={16} strokeWidth={1.5} aria-hidden className="shrink-0" />
            )}
            <NavLabel
              text={collapsed ? t('nav.expand') : t('nav.collapse')}
              collapsed={collapsed}
            />
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="flex h-12 shrink-0 items-center gap-3 px-4 md:pl-0 md:pr-6">
          <form
            role="search"
            className="relative flex max-w-md flex-1 items-center"
            onSubmit={(e) => {
              e.preventDefault()
              const q = new FormData(e.currentTarget).get('q')?.toString().trim()
              if (q) navigate(`/library?q=${encodeURIComponent(q)}`)
            }}
          >
            <label className="relative flex flex-1 items-center">
              <span className="sr-only">{t('topbar.search')}</span>
              <Search
                size={16}
                strokeWidth={1.5}
                className="absolute left-3 text-muted"
                aria-hidden
              />
              <input
                type="search"
                name="q"
                placeholder={t('topbar.search')}
                className="h-8 w-full rounded-md bg-surface-2 pl-9 pr-3 text-sm placeholder:text-muted"
              />
            </label>
          </form>
          <div className="ml-auto flex items-center gap-1">
            <CoinBadge />
            <NotificationBell />
            <span className="hidden px-2 text-sm text-muted sm:inline">{user?.name}</span>
            <button
              type="button"
              onClick={handleSignOut}
              aria-label={t('topbar.signOut')}
              className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
            >
              <LogOut size={16} strokeWidth={1.5} aria-hidden />
            </button>
          </div>
        </header>

        {/* Page sheet */}
        <main className="@container relative mb-16 min-h-0 flex-1 overflow-y-auto bg-surface px-4 py-6 md:mb-2 md:mr-2 md:rounded-sheet md:px-8 md:py-9">
          {/* The tank window: this page's aquarium scene (decorative, scrolls away with the page) */}
          {showBand && scene && <TankWindow key={scene} scene={scene} onInView={setBandInView} />}
          {scene === 'chat' && chatBackdrop && <TankWindow scene="chat" mode="backdrop" />}
          {/* F9: every page enters the same way (CSS, so it stays smooth while the page loads) */}
          <div key={location.pathname} className="page-enter relative mx-auto max-w-6xl pb-20">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Bottom tab bar (phones) */}
      <nav
        aria-label={t('nav.main')}
        className="fixed inset-x-0 bottom-0 z-20 flex h-16 items-stretch justify-around bg-frame md:hidden"
      >
        {[...NAV, { to: '/settings', key: 'nav.settings', icon: Settings, tone: 'text-muted' }].map(
          ({ to, key, icon: Icon, tone }) => (
            <NavLink
              key={to}
              to={to}
              aria-label={t(key)}
              className="flex min-w-0 flex-1 items-center justify-center"
            >
              {({ isActive }) => (
                <span
                  className={`grid h-8 w-10 place-items-center rounded-full ${tone} ${isActive ? 'bg-surface-3' : ''}`}
                >
                  <Icon
                    size={20}
                    strokeWidth={isActive ? 2 : 1.5}
                    aria-hidden
                    className="nav-icon"
                  />
                </span>
              )}
            </NavLink>
          ),
        )}
      </nav>

      <FocusTimer />

      {/* Floating Ask StudyMate (every page except Chat). Page bottom padding keeps it off content. */}
      {!onChat && (
        <div className="fixed bottom-20 right-4 z-30 md:bottom-6 md:right-6">
          {/* Phones: a round icon button, so it covers as little of the page as possible */}
          <button
            type="button"
            onClick={() => setAskOpen(true)}
            aria-label={t('common.askStudyMate')}
            className="pressable relative flex size-11 items-center justify-center gap-2 rounded-full bg-accent text-sm font-medium text-accent-ink shadow-lg hover:bg-accent-hover md:w-auto md:px-4"
          >
            <MessageCircle size={16} strokeWidth={1.5} aria-hidden />
            <span className="hidden md:inline">{t('common.askStudyMate')}</span>
          </button>
          {/* Cánh Cụt sits on the button, sways, and now and then says something to ask (PRG-08).
              Not on phones: with its speech bubble it covered page content at 360 px. */}
          {!onShop && !askOpen && !(showBand && bandInView) && (
            <span className="hidden md:block">
              <Mascot
                size={76}
                pose="sit"
                className={`pointer-events-none absolute right-2 bottom-[calc(100%-6px)] ${
                  sceneLevel === 'lively' ? 'sway' : ''
                }`}
              />
            </span>
          )}
        </div>
      )}

      <AnimatePresence>
        {askOpen && (
          <motion.aside
            ref={askPanelRef}
            role="dialog"
            aria-modal="true"
            tabIndex={-1}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                setAskOpen(false)
                setAskConversation(null)
                setAskFileId(null)
                setAskTab('chat')
              } else trapTab(e)
            }}
            aria-label={t('common.askStudyMate')}
            initial={{ x: 24, opacity: 0 }}
            animate={{ x: 0, opacity: 1, transition: panelIn }}
            exit={{ x: 24, opacity: 0, transition: panelOut }}
            className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col bg-surface shadow-2xl"
          >
            <div className="flex h-12 items-center justify-between gap-2 px-4">
              {/* F6: the penguin moves from the button into the panel while it is open */}
              <h2 className="flex items-center gap-2 font-semibold">
                <Mascot size={28} pose="sit" />
                <span className="sr-only md:not-sr-only">{t('common.askStudyMate')}</span>
              </h2>
              <div
                role="tablist"
                aria-label={t('chat.lesson.tabs')}
                className="mr-auto inline-flex rounded-md bg-surface-2 p-0.5"
                onKeyDown={(e) =>
                  tabListKeys(
                    e,
                    ['chat', 'lesson'] as const,
                    askTab,
                    setAskTab,
                    (x) => `ask-tab-${x}`,
                  )
                }
              >
                {(['chat', 'lesson'] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    role="tab"
                    id={`ask-tab-${tab}`}
                    aria-selected={askTab === tab}
                    tabIndex={askTab === tab ? 0 : -1}
                    aria-controls={`ask-panel-${tab}`}
                    onClick={() => setAskTab(tab)}
                    className={`pressable h-8 rounded-sm px-3 text-sm ${
                      askTab === tab
                        ? 'bg-surface font-medium text-ink'
                        : 'text-muted hover:text-ink'
                    }`}
                  >
                    {t(`chat.lesson.tab.${tab}`)}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => {
                  setAskOpen(false)
                  setAskConversation(null) // the reopened chat is new: its lesson tab must match
                  setAskFileId(null)
                  setAskTab('chat')
                }}
                className="pressable rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2"
              >
                {t('common.close')}
              </button>
            </div>
            {/* both stay mounted so switching tabs keeps the conversation and the draft */}
            <div
              id="ask-panel-chat"
              role="tabpanel"
              aria-labelledby="ask-tab-chat"
              hidden={askTab !== 'chat'}
              className="flex min-h-0 flex-1 flex-col"
            >
              <ChatThread
                key={askSessionKey}
                pageContext={
                  askFileId
                    ? `file:${askFileId}`
                    : pageContext(location.pathname, location.search)
                }
                initialFileId={askFileId}
                compact
                onConversation={setAskConversation}
                choiceRequest={
                  jump
                    ? {
                        id: jump.id,
                        label: jump.label,
                        choice: { part_id: 'tree', value: jump.value },
                      }
                    : null
                }
                startRequest={startLesson}
                onOpenTree={() => setAskTab('lesson')}
              />
            </div>
            <div
              id="ask-panel-lesson"
              role="tabpanel"
              aria-labelledby="ask-tab-lesson"
              hidden={askTab !== 'lesson'}
              className="page-enter flex min-h-0 flex-1 flex-col"
            >
              {askTab === 'lesson' && (
                <LessonTab
                  conversationId={askConversation}
                  onJump={jumpTo}
                  onStart={startLessonFromFile}
                />
              )}
            </div>
          </motion.aside>
        )}
      </AnimatePresence>
    </div>
  )
}
