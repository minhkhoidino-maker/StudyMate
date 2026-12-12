import { AlertTriangle, Inbox, Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { errorText } from '../../lib/apiError'

/** Loading state for a page or a widget (AGENTS.md 7.5). */
export function Loading({ full = false, label }: { full?: boolean; label?: string }) {
  const { t } = useTranslation()
  return (
    <div
      role="status"
      className={`flex items-center justify-center gap-2 text-sm text-muted ${full ? 'h-full min-h-40' : 'py-8'}`}
    >
      <Loader2 className="size-4 animate-spin" aria-hidden />
      <span>{label ?? t('common.loading')}</span>
    </div>
  )
}

/** Empty state: what is missing and, when there is one, the action that fills it. */
export function Empty({
  title,
  hint,
  action,
}: {
  title: string
  hint?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-line px-4 py-8 text-center">
      <Inbox className="size-5 text-muted" aria-hidden />
      <p className="text-sm font-semibold text-ink">{title}</p>
      {hint && <p className="max-w-sm text-xs text-muted">{hint}</p>}
      {action}
    </div>
  )
}

/** Error state with a retry button. */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation()
  return (
    <div
      role="alert"
      className="flex flex-col items-center gap-2 rounded-xl border border-bad/30 bg-bad-soft px-4 py-6 text-center"
    >
      <AlertTriangle className="size-5 text-bad" aria-hidden />
      <p className="text-sm text-ink">{errorText(t, error)}</p>
      {onRetry && (
        <button type="button" className="sm-pill-btn" onClick={onRetry}>
          {t('common.retry')}
        </button>
      )}
    </div>
  )
}
