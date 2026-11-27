import {
  Cable,
  BookOpen,
  CalendarDays,
  ChartLine,
  ClipboardCheck,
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
import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { useMe, useSignOut } from '../api/hooks/auth'
import { CoinBadge } from '../components/CoinBadge'
import { FocusTimer } from '../components/FocusTimer'
import { NotificationBell } from '../components/NotificationBell'
import { Mascot } from '../components/Mascot'
import { ChatThread } from '../pages/chat/ChatThread'
import { applyTheme } from './theme'

// tone: the section's own icon color (tokens --color-icon-*), a full class so Tailwind keeps it
type NavItem = { to: string; key: string; icon: LucideIcon; tone: string }

const NAV: NavItem[] = [
  { to: '/dashboard', key: 'nav.dashboard', icon: LayoutDashboard, tone: 'text-icon-dashboard' },
  { to: '/chat', key: 'nav.chat', icon: MessageCircle, tone: 'text-icon-chat' },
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
  const [capturedText, setCapturedText] = useState<{
    text: string
    id: number
  } | null>(null)

  type Line = {
    x1: number
    y1: number
    x2: number
    y2: number
  }

  const [dragLine, setDragLine] = useState<Line | null>(null)
  const [fixedLine, setFixedLine] = useState<Line | null>(null)
  const [target, setTarget] = useState<HTMLElement | null>(null)

  const dragRef = useRef<Line | null>(null)
  const pointerRef = useRef<number | null>(null)
  const selectedTargetRef = useRef<HTMLElement | null>(null)
  const captureId = useRef(0)

  const startDrag = (e: ReactPointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0 || !e.isPrimary) return

    e.preventDefault()
    window.getSelection()?.removeAllRanges()

    selectedTargetRef.current = null
    setFixedLine(null)
    setTarget(null)

    const rect = e.currentTarget.getBoundingClientRect()

    const line = {
      x1: rect.left + rect.width / 2,
      y1: rect.top + rect.height / 2,
      x2: e.clientX,
      y2: e.clientY,
    }

    pointerRef.current = e.pointerId
    dragRef.current = line
    setDragLine(line)
  }

  useEffect(() => {
    const blocked =
      'button, a, input, textarea, select, label, form, [role="button"], [role="dialog"], [contenteditable="true"]'

    let selectionPointer: number | null = null
    let startNode: Node | null = null
    let startOffset = 0
    let startX = 0
    let startY = 0
    let suppressClick = false

    function cancel() {
      dragRef.current = null
      pointerRef.current = null
      selectedTargetRef.current = null
      selectionPointer = null
      startNode = null
      setDragLine(null)
      setFixedLine(null)
      setTarget(null)
    }

    function findTarget(x: number, y: number) {
      const element = document.elementFromPoint(x, y)

      if (!element) return null
      if (element.closest(blocked)) return null

      const main = element.closest('main')

      if (!(main instanceof HTMLElement)) return null

      const content =
        element.closest('article, section, [data-selectable]') ||
        main

      if (!(content instanceof HTMLElement)) return null
      if (!main.contains(content)) return null
      if (!content.textContent?.trim()) return null

      return content
    }

    function getCaret(x: number, y: number) {
      const position = document.caretPositionFromPoint?.(x, y)

      if (position) {
        return {
          node: position.offsetNode,
          offset: position.offset,
        }
      }

      const range = document.caretRangeFromPoint?.(x, y)

      return range
        ? { node: range.startContainer, offset: range.startOffset }
        : null
    }

    function updateSelection(x: number, y: number) {
      const content = selectedTargetRef.current
      const caret = getCaret(x, y)

      if (!content || !startNode || !caret) return
      if (!content.contains(startNode) || !content.contains(caret.node)) return

      try {
        window.getSelection()?.setBaseAndExtent(
          startNode,
          startOffset,
          caret.node,
          caret.offset,
        )
      } catch {
        // The page content may have changed during selection.
      }
    }

    function handleDown(e: PointerEvent) {
      suppressClick = false

      const content = selectedTargetRef.current
      if (!content || e.button !== 0 || !e.isPrimary) return

      if (!(e.target instanceof Element)) return

      if (!content.contains(e.target) || e.target.closest(blocked)) {
        cancel()
        return
      }

      const caret = getCaret(e.clientX, e.clientY)
      if (!caret || !content.contains(caret.node)) return

      e.preventDefault()
      e.stopPropagation()

      window.getSelection()?.removeAllRanges()

      selectionPointer = e.pointerId
      startNode = caret.node
      startOffset = caret.offset
      startX = e.clientX
      startY = e.clientY
      suppressClick = true
    }

    function handleMove(e: PointerEvent) {
      const line = dragRef.current

      if (line && pointerRef.current === e.pointerId) {
        const next = {
          ...line,
          x2: e.clientX,
          y2: e.clientY,
        }

        dragRef.current = next
        setDragLine(next)
        setTarget(findTarget(e.clientX, e.clientY))
        return
      }

      if (selectionPointer === e.pointerId) {
        e.preventDefault()
        updateSelection(e.clientX, e.clientY)
      }
    }

    function handleUp(e: PointerEvent) {
      const line = dragRef.current

      if (line && pointerRef.current === e.pointerId) {
        const content = findTarget(e.clientX, e.clientY)

        dragRef.current = null
        pointerRef.current = null
        setDragLine(null)

        if (!content) {
          cancel()
          return
        }

        selectedTargetRef.current = content
        setTarget(content)

        setFixedLine({
          ...line,
          x2: e.clientX,
          y2: e.clientY,
        })

        return
      }

      if (selectionPointer !== e.pointerId) return

      e.preventDefault()
      e.stopPropagation()

      updateSelection(e.clientX, e.clientY)
      selectionPointer = null

      const moved =
        Math.abs(e.clientX - startX) > 3 ||
        Math.abs(e.clientY - startY) > 3

      const selection = window.getSelection()
      const content = selectedTargetRef.current

      if (!moved || !selection || !content) return

      if (
        !content.contains(selection.anchorNode) ||
        !content.contains(selection.focusNode)
      ) {
        cancel()
        return
      }

      const value = selection.toString().trim()

      if (!value) return

      captureId.current += 1

      setCapturedText({
        text: value,
        id: captureId.current,
      })

      setAskOpen(true)
      selection.removeAllRanges()
      cancel()
    }

    function handleClick(e: MouseEvent) {
      if (!suppressClick) return

      suppressClick = false
      e.preventDefault()
      e.stopPropagation()
    }

    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') cancel()
    }

    window.addEventListener('pointerdown', handleDown, true)
    window.addEventListener('pointermove', handleMove, true)
    window.addEventListener('pointerup', handleUp, true)
    window.addEventListener('pointercancel', cancel)
    window.addEventListener('click', handleClick, true)
    window.addEventListener('keydown', handleKey)
    window.addEventListener('blur', cancel)
    window.addEventListener('resize', cancel)
    function handleScroll() {
      const content = selectedTargetRef.current

      if (!content || !content.isConnected) return

      const rect = content.getBoundingClientRect()

      setFixedLine((line) => {
        if (!line) return null

        return {
          ...line,
          x2: Math.max(rect.left, Math.min(line.x2, rect.right)),
          y2: Math.max(rect.top, Math.min(line.y2, rect.bottom)),
        }
      })

      setTarget(content)
    }

    window.addEventListener('scroll', handleScroll, true)

    return () => {
      window.removeEventListener('pointerdown', handleDown, true)
      window.removeEventListener('pointermove', handleMove, true)
      window.removeEventListener('pointerup', handleUp, true)
      window.removeEventListener('pointercancel', cancel)
      window.removeEventListener('click', handleClick, true)
      window.removeEventListener('keydown', handleKey)
      window.removeEventListener('blur', cancel)
      window.removeEventListener('resize', cancel)
      window.removeEventListener('scroll', handleScroll, true)
    }
  }, [])

  useEffect(() => {
    dragRef.current = null
    pointerRef.current = null
    selectedTargetRef.current = null
    setDragLine(null)
    setFixedLine(null)
    setTarget(null)
  }, [location.pathname, location.search])

  const [collapsed, setCollapsed] = useState(readCollapsed) // folded sidebar, this device
  const onChat = location.pathname.startsWith('/chat')
  const onShop = location.pathname.startsWith('/shop') // the shop already has the big penguin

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
        <main className="mb-16 min-h-0 flex-1 overflow-y-auto bg-surface px-4 py-6 md:mb-2 md:mr-2 md:rounded-sheet md:px-8 md:py-9">
          <div className="mx-auto max-w-6xl pb-20">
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
              className="flex flex-1 items-center justify-center"
            >
              {({ isActive }) => (
                <span
                  className={`grid h-8 w-12 place-items-center rounded-full ${tone} ${isActive ? 'bg-surface-3' : ''}`}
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
        <div className="fixed bottom-20 right-4 z-30 flex items-center gap-2 md:bottom-6 md:right-6">
          <button
            type="button"
            onPointerDown={startDrag}
            title={t('chat.dragToAsk')}
            aria-label={t('chat.dragToAsk')}
            className="grid size-9 touch-none place-items-center rounded-full bg-white text-blue-600 hover:bg-blue-50"
          >
            <Cable size={18} />
          </button>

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
          {!onShop && (
            <span className="hidden md:block">
              <Mascot
                size={76}
                pose="sit"
                greet
                lines="shop.chatLines"
                bubble="left"
                className="sway pointer-events-none absolute right-2 bottom-[calc(100%-6px)]"
              />
            </span>
          )}
        </div>
      )}

      {dragLine && (
        <svg
          className="pointer-events-none fixed inset-0 z-[70] h-screen w-screen"
          aria-hidden="true"
        >
          <path
            d={`
              M ${dragLine.x1} ${dragLine.y1}
              Q ${(dragLine.x1 + dragLine.x2) / 2} ${dragLine.y2 - 40}
              ${dragLine.x2} ${dragLine.y2}
            `}
            stroke="#3b82f6"
            strokeWidth="3"
            strokeLinecap="round"
            strokeDasharray="8 5"
            fill="none"
          />

          <circle
            cx={dragLine.x2}
            cy={dragLine.y2}
            r="7"
            fill="#3b82f6"
            fillOpacity="0.4"
          />
        </svg>
      )}

      {fixedLine && (
        <svg
          className="pointer-events-none fixed inset-0 z-[70] h-screen w-screen"
          aria-hidden="true"
        >
          <path
            d={`
              M ${fixedLine.x1} ${fixedLine.y1}
              Q ${(fixedLine.x1 + fixedLine.x2) / 2} ${fixedLine.y2 - 40}
              ${fixedLine.x2} ${fixedLine.y2}
            `}
            stroke="#3b82f6"
            strokeWidth="3"
            strokeLinecap="round"
            fill="none"
          />

          <circle
            cx={fixedLine.x2}
            cy={fixedLine.y2}
            r="7"
            fill="#3b82f6"
          />
        </svg>
      )}

      {target && (dragLine || fixedLine) && (
        <div
          className="pointer-events-none fixed z-[65] rounded border-2 border-blue-500 bg-blue-400/10"
          style={{
            left: target.getBoundingClientRect().left,
            top: target.getBoundingClientRect().top,
            width: target.getBoundingClientRect().width,
            height: target.getBoundingClientRect().height,
          }}
        />
      )}

      <AnimatePresence>
        {askOpen && (
          <motion.aside
            role="dialog"
            aria-label={t('common.askStudyMate')}
            initial={{ x: 24, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 24, opacity: 0 }}
            transition={{ duration: 0.26, ease: [0.32, 0.72, 0, 1] }}
            className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col bg-surface shadow-2xl"
          >
            <div className="flex h-12 items-center justify-between px-4">
              <h2 className="font-semibold">{t('common.askStudyMate')}</h2>
              <button
                type="button"
                onPointerDown={startDrag}
                title={t('chat.dragToAskHint')}
                aria-label={t('chat.dragToExplain')}
                className="ml-auto mr-3 grid size-9 touch-none place-items-center rounded-full border-2 border-blue-500 bg-blue-50 text-blue-600 hover:bg-blue-100"
              >
                <Cable size={18} />
              </button>
              <button
                type="button"
                onClick={() => {
                  setAskOpen(false)
                  setCapturedText(null)
                }}
                className="pressable rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2"
              >
                {t('common.close')}
              </button>
            </div>
            <ChatThread
              pageContext={pageContext(location.pathname, location.search)}
              compact
              captureId={capturedText?.id}
              initialText={
                capturedText
                  ? t('chat.explainCapturedText', { text: capturedText.text })
                  : null
              }
            />
          </motion.aside>
        )}
      </AnimatePresence>
    </div>
  )
}
