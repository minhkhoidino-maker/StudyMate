import { Bell, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import {
  useNotificationPrefs,
  useReadAllNotifications,
  useReadNotification,
  useUpdateNotificationPrefs,
  type Notification,
} from '../api/hooks/notifications'

const DOT: Record<string, string> = {
  deadline_alert: 'is-rust',
  deadline_risk: 'is-rust',
  plan_changed: 'is-terra',
  file_ready: 'is-sage',
  review_due: 'is-sage',
}

/** The bell's pop-up: latest notifications and, at the bottom, every notification setting
 *  (kept in one place, Q4 decision 2026-12-10). */
export function NotificationPopover({
  items,
  onClose,
}: {
  items: Notification[]
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const read = useReadNotification()
  const readAll = useReadAllNotifications()
  const prefs = useNotificationPrefs()
  const updatePrefs = useUpdateNotificationPrefs()
  const ref = useRef<HTMLDivElement>(null)
  const unread = items.filter((n) => !n.read).length

  useEffect(() => {
    ref.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  function open(n: Notification) {
    if (!n.read) read.mutate(n.id)
    if (n.link) {
      onClose()
      navigate(n.link)
    }
  }

  const fmt = new Intl.DateTimeFormat(i18n.language, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })

  return (
    <div
      className="sm-ntf-popover"
      role="dialog"
      aria-label={t('notifications.title')}
      ref={ref}
      tabIndex={-1}
    >
      <div className="sm-ntf-head">
        <div className="sm-ntf-title-row">
          <span className="sm-ntf-bell">
            <Bell size={13} aria-hidden />
          </span>
          <span className="serif-display sm-ntf-title">{t('notifications.title')}</span>
          {unread > 0 && (
            <span className="sm-bt-badge sm-bt-badge-warm">
              {t('notifications.new', { count: unread })}
            </span>
          )}
        </div>
        <div className="sm-ntf-head-right">
          <button
            type="button"
            className="sm-ntf-link"
            onClick={() => readAll.mutate()}
            disabled={unread === 0}
          >
            {t('notifications.markAll')}
          </button>
          <button
            type="button"
            className="sm-bt-icon-btn"
            aria-label={t('common.close')}
            onClick={onClose}
          >
            <X size={13} aria-hidden />
          </button>
        </div>
      </div>

      <div className="sm-ntf-list">
        {items.length === 0 ? (
          <div className="sm-bt-empty">{t('notifications.empty')}</div>
        ) : (
          items.slice(0, 12).map((n) => (
            <div key={n.id} className={`sm-ntf-item ${n.read ? 'is-read' : ''}`}>
              <span className={`sm-ntf-dot ${DOT[n.type] ?? 'is-amber'}`} />
              <div className="sm-ntf-item-body">
                <span className="sm-ntf-tag">{t(`notifications.type.${n.type}`)}</span>
                <div className="sm-ntf-item-text">{n.text}</div>
                <div className="sm-ntf-actions">
                  {n.link ? (
                    <button type="button" className="sm-ntf-act-btn" onClick={() => open(n)}>
                      {t('common.open')} →
                    </button>
                  ) : (
                    !n.read && (
                      <button
                        type="button"
                        className="sm-ntf-detail-btn"
                        onClick={() => read.mutate(n.id)}
                      >
                        {t('notifications.markRead')}
                      </button>
                    )
                  )}
                </div>
                <div className="sm-ntf-item-time">{fmt.format(new Date(n.created_at))}</div>
              </div>
            </div>
          ))
        )}
      </div>

      <div className="sm-ntf-settings">
        <div className="sm-ntf-settings-head">{t('notifications.settings')}</div>
        {prefs.data && (
          <>
            <label className="sm-toggle-row">
              <span>{t('notifications.sessionReminder')}</span>
              <input
                type="checkbox"
                className="sm-switch"
                checked={prefs.data.session_reminder}
                onChange={(e) => updatePrefs.mutate({ session_reminder: e.target.checked })}
              />
            </label>
            <label className="sm-toggle-row">
              <span>{t('notifications.deadlineAlert')}</span>
              <input
                type="checkbox"
                className="sm-switch"
                checked={prefs.data.deadline_alert}
                onChange={(e) => updatePrefs.mutate({ deadline_alert: e.target.checked })}
              />
            </label>
            <label className="sm-toggle-row">
              <span>{t('notifications.leadMinutes')}</span>
              <select
                className="sm-ntf-select"
                value={prefs.data.reminder_lead_minutes}
                onChange={(e) =>
                  updatePrefs.mutate({ reminder_lead_minutes: Number(e.target.value) })
                }
              >
                {[5, 10, 15, 30, 60].map((m) => (
                  <option key={m} value={m}>
                    {t('common.minutes', { count: m })}
                  </option>
                ))}
              </select>
            </label>
            <label className="sm-toggle-row">
              <span>{t('notifications.emailDigest')}</span>
              <input
                type="checkbox"
                className="sm-switch"
                checked={prefs.data.email_digest}
                onChange={(e) => updatePrefs.mutate({ email_digest: e.target.checked })}
              />
            </label>
          </>
        )}
      </div>
    </div>
  )
}
