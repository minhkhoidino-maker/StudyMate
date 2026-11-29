import { Undo2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { undoLast, useSaveDrafts, useScheduleDrafts } from '../../api/hooks/scheduleDrafts'
import { draftSummary } from '../../pages/chat/ChatActionCards'
import { errorText } from '../../lib/apiError'
import { Button } from '../ui/Button'

/**
 * CHT-02, ADR 0019: "N unsaved changes · Undo · Save". Sticky on the schedule page while the
 * chat has drafts waiting. Nothing is written until Save; a failed one stays with its reason.
 */
export function ScheduleDraftBar() {
  const { t, i18n } = useTranslation()
  const drafts = useScheduleDrafts()
  const save = useSaveDrafts()
  const failed = drafts.filter((d) => d.error)

  return (
    <div
      aria-live="polite"
      className={drafts.length === 0 ? 'sr-only' : 'sticky bottom-20 z-30 md:bottom-4'}
    >
      {drafts.length > 0 && (
        <div
          role="region"
          aria-label={t('scheduleDraft.bar')}
          className="flex flex-col gap-2 rounded-xl border border-dashed border-accent bg-surface p-3 shadow-lg"
        >
          <div className="flex flex-wrap items-center gap-2">
            <p className="min-w-0 flex-1 text-sm font-semibold">
              {t('scheduleDraft.unsaved', { count: drafts.length })}
            </p>
            <Button
              variant="ghost"
              className="h-9 px-3"
              onClick={() => undoLast()}
              disabled={save.isPending}
              aria-label={t('scheduleDraft.undoLast')}
            >
              <Undo2 size={16} strokeWidth={1.5} aria-hidden />
              {t('scheduleDraft.undo')}
            </Button>
            <Button className="h-9 px-4" onClick={() => save.mutate()} disabled={save.isPending}>
              {save.isPending ? t('scheduleDraft.saving') : t('scheduleDraft.save')}
            </Button>
          </div>
          <ul className="flex flex-col gap-1 text-sm text-muted">
            {drafts.map((d) => (
              <li key={d.id} className="min-w-0 break-words">
                {draftSummary(t, d.draft, i18n.language)}
                {d.error && (
                  <span role="alert" className="block text-danger">
                    {d.error}
                  </span>
                )}
              </li>
            ))}
          </ul>
          {failed.length === 0 && save.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, save.error)}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
