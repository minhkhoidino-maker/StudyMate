import { Bell } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useMarkAllRead, useMarkRead, useNotifications } from '../api/hooks/notifications'
import { dateTime, useTimeFormat } from '../lib/dates'
import { fastIn, fastOut } from '../lib/motion'

const SHOWN_KEY = 'studymate.notified'

/** Bell with unread count, dropdown center, and browser notifications after permission (NTF-01..03). */
export function NotificationBell() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const { data = [] } = useNotifications()
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const unread = data.filter((n) => !n.read)

  // NTF-01: browser notification once per item, only when the user allowed it
  useEffect(() => {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return
    let shown: number[] = []
    try {
      shown = JSON.parse(sessionStorage.getItem(SHOWN_KEY) ?? '[]') as number[]
    } catch {
      shown = []
    }
    const fresh = unread.filter((n) => !shown.includes(n.id))
    fresh.forEach((n) => new Notification('StudyMate', { body: n.text, tag: String(n.id) }))
    if (fresh.length) {
      try {
        sessionStorage.setItem(SHOWN_KEY, JSON.stringify([...shown, ...fresh.map((n) => n.id)]))
      } catch {
        // storage blocked: may show again after reload
      }
    }
  }, [unread])

  useEffect(() => {
    if (!open) return
    function onDown(e: PointerEvent) {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('pointerdown', onDown)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('pointerdown', onDown)
      window.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-label={t('topbar.notificationsCount', { count: unread.length })}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="pressable relative grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
      >
        <Bell size={16} strokeWidth={1.5} aria-hidden />
        {unread.length > 0 && (
          <span className="absolute right-1 top-1 size-2 rounded-full bg-danger" aria-hidden />
        )}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            role="dialog"
            aria-label={t('topbar.notifications')}
            initial={{ opacity: 0, scale: 0.96, y: -4 }}
            animate={{ opacity: 1, scale: 1, y: 0, transition: fastIn }}
            exit={{ opacity: 0, scale: 0.96, y: -4, transition: fastOut }}
            style={{ transformOrigin: 'top right' }}
            className="absolute right-0 top-10 z-40 flex max-h-[70vh] w-80 flex-col rounded-md bg-surface shadow-xl"
          >
            <div className="flex items-center justify-between px-4 py-3">
              <h2 className="font-semibold">{t('topbar.notifications')}</h2>
              {unread.length > 0 && (
                <button
                  type="button"
                  onClick={() => markAll.mutate()}
                  className="pressable rounded-md px-2 py-1 text-sm text-accent hover:bg-surface-2"
                >
                  {t('notifications.markAll')}
                </button>
              )}
            </div>
            {data.length === 0 ? (
              <p className="px-4 pb-4 text-sm text-muted">{t('notifications.empty')}</p>
            ) : (
              <ul className="overflow-y-auto pb-2">
                {data.map((n) => (
                  <li key={n.id}>
                    <button
                      type="button"
                      onClick={() => {
                        if (!n.read) markRead.mutate(n.id)
                        setOpen(false)
                        navigate(n.link)
                      }}
                      className="flex w-full flex-col gap-0.5 px-4 py-2 text-left hover:bg-surface-2"
                    >
                      <span className={`text-sm ${n.read ? 'text-muted' : 'font-medium'}`}>
                        {n.text}
                      </span>
                      <span className="text-xs text-muted">
                        {dateTime(n.created_at, i18n.language, timeFormat)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
