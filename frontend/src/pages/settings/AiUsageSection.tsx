import { Gauge } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useAiUsage, type AiProviderUsage } from '../../api/hooks/settings'
import { ErrorState, Loading } from '../../components/ui/States'

const OWN_KEY = 'own:'

/** How many tokens the student's chats used, per AI service, next to the free limits (SET-05). */
export function AiUsageSection() {
  const { t, i18n } = useTranslation()
  const usage = useAiUsage()
  const number = new Intl.NumberFormat(i18n.language)

  if (usage.isLoading) return <Loading />
  if (usage.isError) return <ErrorState onRetry={() => usage.refetch()} />

  function providerName(provider: string): string {
    const own = provider.startsWith(OWN_KEY)
    const id = own ? provider.slice(OWN_KEY.length) : provider
    const name = t(`aiKey.providers.${id}`, { defaultValue: id })
    return own ? t('aiUsage.ownKey', { name }) : name
  }

  function rowsOf(rows: AiProviderUsage[]) {
    if (rows.length === 0) return <p className="text-sm text-muted">{t('aiUsage.none')}</p>
    return (
      <ul className="flex flex-col divide-y divide-line">
        {rows.map((row) => (
          <li key={row.provider} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
            <span className="font-medium" translate="no">
              {providerName(row.provider)}
            </span>
            <span className="text-sm text-muted">
              {t('aiUsage.requests', { count: row.requests })}
            </span>
            <span className="ml-auto text-sm tabular-nums">
              {t('aiUsage.tokens', {
                total: number.format(row.tokens_in + row.tokens_out),
                sent: number.format(row.tokens_in),
                answered: number.format(row.tokens_out),
              })}
            </span>
            {row.tokens_per_minute != null && (
              <span className="w-full text-xs text-muted">
                {t('aiUsage.limit', { limit: number.format(row.tokens_per_minute) })}
              </span>
            )}
          </li>
        ))}
      </ul>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <h2 className="flex items-center gap-2 font-medium">
          <Gauge size={16} strokeWidth={1.5} aria-hidden />
          {t('aiUsage.title')}
        </h2>
        <p className="text-sm text-muted">{t('aiUsage.intro')}</p>
      </div>
      <div className="flex flex-col gap-1 rounded-md bg-surface-2 p-4">
        <h3 className="text-sm font-medium">{t('aiUsage.today')}</h3>
        {rowsOf(usage.data?.today ?? [])}
      </div>
      <div className="flex flex-col gap-1 rounded-md bg-surface-2 p-4">
        <h3 className="text-sm font-medium">{t('aiUsage.week')}</h3>
        {rowsOf(usage.data?.last_7_days ?? [])}
      </div>
    </div>
  )
}
