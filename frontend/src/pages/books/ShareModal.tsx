import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { useInvite, useMembers, useRemoveMember, useSetRole } from '../../api/hooks/assets'
import { useMe } from '../../api/hooks/auth'
import type { Book } from '../../api/hooks/books'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'

/** Share & co-edit (WP17): invite by email as editor or viewer, change roles, remove; each
 *  member chooses for themself whether the Book is on their own schedule. */
export function ShareModal({
  book,
  myRole,
  onClose,
}: {
  book: Book
  myRole: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const me = useMe()
  const members = useMembers(book.id, true)
  const invite = useInvite(book.id)
  const remove = useRemoveMember(book.id)
  const setRole = useSetRole(book.id)
  const [email, setEmail] = useState('')
  const [role, setNewRole] = useState<'editor' | 'viewer'>('editor')
  const owner = myRole === 'owner'
  const mine = members.data?.find((m) => m.user_id === me.data?.id)

  function submit(e: FormEvent) {
    e.preventDefault()
    invite.mutate(
      { email: email.trim(), role },
      {
        onSuccess: () => {
          setEmail('')
          toast(t('share.invited'))
        },
        onError: (err) => toast(errorText(t, err)),
      },
    )
  }

  return (
    <div
      className="sm-wb-popover-backdrop"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        className="sm-wb-modal-card w-[440px] max-w-[94vw]"
        role="dialog"
        aria-modal="true"
        aria-labelledby="share-title"
      >
        <h3 className="sm-wb-modal-title" id="share-title">
          {t('share.title', { name: book.name })}
        </h3>
        {owner && (
          <form className="mb-3 flex flex-wrap gap-2" onSubmit={submit}>
            <label className="sm-visually-hidden" htmlFor="share-email">
              {t('auth.email')}
            </label>
            <input
              id="share-email"
              type="email"
              required
              className="sm-wb-input min-w-0 flex-1"
              placeholder={t('share.emailHint')}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <select
              className="sm-wb-select"
              aria-label={t('share.role')}
              value={role}
              onChange={(e) => setNewRole(e.target.value as 'editor' | 'viewer')}
            >
              <option value="editor">{t('roles.editor')}</option>
              <option value="viewer">{t('roles.viewer')}</option>
            </select>
            <button type="submit" className="sm-wb-btn primary" disabled={invite.isPending}>
              {t('share.invite')}
            </button>
          </form>
        )}
        <div className="flex flex-col gap-2">
          {(members.data ?? []).map((m) => (
            <div key={m.id} className="sm-wb-list-card flex items-center justify-between gap-2">
              <span className="text-xs">
                <strong>
                  {m.user_id === me.data?.id
                    ? t('share.you')
                    : t('share.member', { id: m.user_id })}
                </strong>{' '}
                · {t(`roles.${m.role}`)}
              </span>
              {owner && m.role !== 'owner' && (
                <span className="flex gap-1.5">
                  <select
                    className="sm-wb-select"
                    aria-label={t('share.role')}
                    value={m.role}
                    onChange={(e) =>
                      setRole.mutate({
                        userId: m.user_id,
                        role: e.target.value as 'editor' | 'viewer',
                      })
                    }
                  >
                    <option value="editor">{t('roles.editor')}</option>
                    <option value="viewer">{t('roles.viewer')}</option>
                  </select>
                  <button
                    type="button"
                    className="sm-wb-btn rust"
                    onClick={() => remove.mutate(m.user_id)}
                  >
                    {t('share.remove')}
                  </button>
                </span>
              )}
            </div>
          ))}
        </div>
        {mine && (
          <label className="mt-3 flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              defaultChecked={mine.schedule}
              onChange={(e) =>
                void api(`/books/${book.id}/my-schedule`, {
                  method: 'PUT',
                  body: { schedule: e.target.checked },
                }).then(
                  () => toast(t('share.scheduleSaved')),
                  (err) => toast(errorText(t, err)),
                )
              }
            />
            {t('share.mySchedule')}
          </label>
        )}
        <div className="mt-3 flex justify-between gap-2">
          {!owner && mine ? (
            <button
              type="button"
              className="sm-wb-btn rust"
              onClick={() =>
                remove.mutate(mine.user_id, { onSuccess: () => (window.location.href = '/') })
              }
            >
              {t('share.leave')}
            </button>
          ) : (
            <span />
          )}
          <button type="button" className="sm-wb-btn" onClick={onClose}>
            {t('common.close')}
          </button>
        </div>
      </div>
    </div>
  )
}
