import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from './Button'

/** Every page and data widget shows one of these while it has no data (AGENTS.md 7.5). */
export function Loading() {
  const { t } = useTranslation()
  return (
    <p role="status" className="p-6 text-muted">
      {t('common.loading')}
    </p>
  )
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string
  body?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-md bg-surface-2 p-6">
      <h2 className="text-lg font-semibold">{title}</h2>
      {body && <p className="max-w-prose text-muted">{body}</p>}
      {action}
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message?: string; onRetry?: () => void }) {
  const { t } = useTranslation()
  return (
    <div role="alert" className="flex flex-col items-start gap-3 rounded-md bg-danger-soft p-6">
      <p className="font-medium text-danger">{message ?? t('common.error')}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          {t('common.retry')}
        </Button>
      )}
    </div>
  )
}

/** Placeholder for pages that a teammate has not built yet. Delete when the page is real. */
export function NotBuilt({ title, useCases }: { title: string; useCases: string }) {
  const { t } = useTranslation()
  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <EmptyState title={t('common.notBuilt')} body={t('common.notBuiltBody', { useCases })} />
    </section>
  )
}
