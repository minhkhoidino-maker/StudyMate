import { CalendarDays, Clock, Flag, Layers, Presentation, Star, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useBookDone, useUpdateBook, type BookCard } from '../api/hooks/books'
import { useShell } from '../app/shellContext'
import { errorText } from '../lib/apiError'
import { duration } from '../lib/time'
import '../styles/modules/dashboard.css'

/**
 * A closed Book's "description paper" (Q4): the prototype's 3D book spread. Left page: course,
 * dates, asset count, time left, stars, linked tasks. Right page: schedule switch, the done flag,
 * Enter Whiteboard and Create Lecture.
 */
export function BookSpread({ card, onClose }: { card: BookCard; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const update = useUpdateBook()
  const done = useBookDone()
  const [coverOpen, setCoverOpen] = useState(false)
  const dialogRef = useRef<HTMLDivElement>(null)
  const book = card.book

  useEffect(() => {
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setCoverOpen(true)))
    dialogRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => {
      cancelAnimationFrame(id)
      document.removeEventListener('keydown', onKey)
    }
  }, [onClose])

  const fmt = (d: string | null | undefined) =>
    d ? new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(new Date(d)) : '—'
  const status =
    book.status === 'done'
      ? { label: t('book.status.done'), cls: 'sage' }
      : book.status === 'late'
        ? { label: t('book.status.late'), cls: 'rust' }
        : { label: t('book.status.active'), cls: 'amber' }

  function toggleSchedule() {
    update.mutate(
      { id: book.id, schedule: !book.schedule },
      {
        onSuccess: (b) =>
          toast(
            b.schedule
              ? t('book.scheduledOn', { name: b.name })
              : t('book.scheduledOff', { name: b.name }),
          ),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function markDone() {
    if (book.status === 'done') return
    done.mutate(book.id, {
      onSuccess: (b) =>
        toast(t('book.doneToast', { stars: Math.round(b.stars_total) }), { star: true }),
      onError: (e) => toast(errorText(t, e)),
    })
  }

  return (
    <div className="sm-modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="sm-spread-stage"
        role="dialog"
        aria-modal="true"
        aria-label={book.name}
        ref={dialogRef}
        tabIndex={-1}
      >
        <div className="sm-spread-topbar">
          <span>{t('book.spreadTitle')}</span>
          <div className="sm-spread-top-actions">
            <button
              type="button"
              className="sm-spread-ghost-btn"
              onClick={() => setCoverOpen((o) => !o)}
            >
              {coverOpen ? t('book.closeCover') : t('book.openCover')}
            </button>
            <button type="button" className="sm-spread-ghost-btn" onClick={onClose}>
              <X size={12} aria-hidden /> {t('common.close')}
            </button>
          </div>
        </div>

        <div className="sm-spread-book">
          <div className="sm-spread-spine" />
          <div className="sm-spread-page sm-spread-page-left">
            <div className="sm-spread-course-badge">
              <span
                className="sm-spread-dot"
                style={{ background: card.course_color || 'var(--sm-accent)' }}
              />
              <span>
                {card.course_code} · {card.course_name}
              </span>
            </div>
            <h2 className="sm-spread-title">{book.name}</h2>
            <p className="sm-spread-desc">{book.description || t('book.noDescription')}</p>
            <div className="mb-3.5 flex flex-wrap items-center gap-2">
              <span className={`sm-dash-pill ${status.cls}`}>{status.label}</span>
              {book.schedule && (
                <span className="sm-dash-pill">
                  <CalendarDays size={11} aria-hidden /> {t('book.scheduled')}
                </span>
              )}
              {card.members_count > 1 && (
                <span className="sm-dash-pill">
                  {t('book.shared', { count: card.members_count })}
                </span>
              )}
            </div>
            <div className="sm-spread-meta-grid">
              <Meta k={t('book.created')} v={fmt(book.created_at)} />
              <Meta k={t('book.deadline')} v={fmt(book.deadline)} />
              <Meta
                k={t('book.assets')}
                v={
                  <>
                    <Layers size={12} aria-hidden /> {card.assets_done}/{card.assets_count}
                  </>
                }
              />
              <Meta
                k={t('book.timeLeft')}
                v={
                  <>
                    <Clock size={12} aria-hidden /> {duration(card.minutes_left)}
                  </>
                }
              />
              <Meta
                k={t('book.stars')}
                v={
                  <span className="text-accent-strong">
                    <Star size={12} aria-hidden /> {Math.round(card.stars)}
                  </span>
                }
              />
              <Meta k={t('book.linkedTasks')} v={t('book.tasks', { count: card.linked_tasks })} />
            </div>
          </div>

          <div className="sm-spread-page sm-spread-page-right">
            <div>
              <div className="sm-dash-card-title mb-2.5">{t('book.actionsTitle')}</div>
              <div className="sm-spread-action-box">
                <div className="sm-spread-toggle-row">
                  <div>
                    <div className="sm-set-title" id={`sched-${book.id}`}>
                      {t('book.addToSchedule')}
                    </div>
                    <div className="sm-set-sub">
                      {book.schedule ? t('book.scheduleOnHint') : t('book.scheduleOffHint')}
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={book.schedule}
                    aria-labelledby={`sched-${book.id}`}
                    className={`sm-switch ${book.schedule ? 'is-on' : ''}`}
                    disabled={update.isPending}
                    onClick={toggleSchedule}
                  />
                </div>
              </div>
              <div className="sm-spread-action-box">
                <div className="sm-set-title mb-1.5">{t('book.completionFlag')}</div>
                <button
                  type="button"
                  className="sm-btn-sage w-full"
                  onClick={markDone}
                  disabled={done.isPending || book.status === 'done'}
                >
                  <Flag size={12} aria-hidden />{' '}
                  {book.status === 'done' ? t('book.doneLabel') : t('book.markDone')}
                </button>
                <div className="sm-note-muted">{t('book.doneHint')}</div>
              </div>
            </div>
            <div className="sm-spread-btn-stack">
              <button
                type="button"
                className="sm-btn-primary"
                onClick={() => navigate(`/books/${book.id}`)}
              >
                {t('book.enterWhiteboard')} →
              </button>
              <button
                type="button"
                className="sm-btn-secondary"
                onClick={() => navigate(`/lecture?book=${book.id}`)}
              >
                <Presentation size={12} aria-hidden /> {t('book.createLecture')}
              </button>
            </div>
          </div>

          <div className={`sm-spread-cover ${coverOpen ? 'is-open' : ''}`} aria-hidden>
            <div
              className="sm-spread-cover-front"
              style={{ borderLeft: `6px solid ${card.course_color || 'var(--sm-accent)'}` }}
            >
              <div className="text-[11px] tracking-[0.08em] uppercase opacity-80">
                {card.course_code}
              </div>
              <div>
                <div className="mb-2 text-2xl leading-tight">{book.name}</div>
                <div className="text-xs opacity-80">
                  {t('book.assetsCount', { count: card.assets_count })} ·{' '}
                  {duration(card.minutes_left)}
                </div>
              </div>
              <div className="text-[11px] opacity-70">StudyMate</div>
            </div>
            <div className="sm-spread-cover-back" />
          </div>
        </div>
      </div>
    </div>
  )
}

function Meta({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="sm-spread-meta-cell">
      <div className="sm-spread-meta-k">{k}</div>
      <div className="sm-spread-meta-v">{v}</div>
    </div>
  )
}
