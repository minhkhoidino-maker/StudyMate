import { Gauge } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useAiUsage, type AiFeatureUsage, type AiProviderUsage } from '../../api/hooks/settings'
import { ErrorState, Loading } from '../../components/ui/States'

const OWN_KEY = 'own:'

type Row = {
  key: string
  name: string
  brand: boolean // a service name, never machine-translated
  requests: number
  tokensIn: number
  tokensOut: number
}

/** How many tokens StudyMate used for the student, per AI service and per feature, next to the
 *  free limits (SET-05). */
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

  function limits(rows: AiProviderUsage[]): Record<string, number> {
    const found: Record<string, number> = {}
    for (const row of rows)
      if (row.tokens_per_minute != null) found[row.provider] = row.tokens_per_minute
    return found
  }

  function byService(rows: AiProviderUsage[]): Row[] {
    return rows.map((row) => ({
      key: row.provider,
      brand: true,
      name: providerName(row.provider),
      requests: row.requests,
      tokensIn: row.tokens_in,
      tokensOut: row.tokens_out,
    }))
  }

  function byFeature(rows: AiFeatureUsage[]): Row[] {
    return rows.map((row) => ({
      key: row.feature,
      brand: false,
      name: t(`aiUsage.features.${row.feature}`),
      requests: row.requests,
      tokensIn: row.tokens_in,
      tokensOut: row.tokens_out,
    }))
  }

  function list(rows: Row[], limit: Record<string, number> = {}) {
    return (
      <ul className="flex flex-col divide-y divide-line">
        {rows.map((row) => (
          <li key={row.key} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
            <span className="font-medium" translate={row.brand ? 'no' : undefined}>
              {row.name}
            </span>
            <span className="text-sm text-muted">
              {t('aiUsage.requests', { count: row.requests })}
            </span>
            <span className="ml-auto text-sm tabular-nums">
              {t('aiUsage.tokens', {
                total: number.format(row.tokensIn + row.tokensOut),
                sent: number.format(row.tokensIn),
                answered: number.format(row.tokensOut),
              })}
            </span>
            {limit[row.key] != null && (
              <span className="w-full text-xs text-muted">
                {t('aiUsage.limit', { limit: number.format(limit[row.key]) })}
              </span>
            )}
          </li>
        ))}
      </ul>
    )
  }

  function period(title: string, services: AiProviderUsage[], features: AiFeatureUsage[]) {
    return (
      <div className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
        <h3 className="text-sm font-medium">{title}</h3>
        {services.length === 0 ? (
          <p className="text-sm text-muted">{t('aiUsage.none')}</p>
        ) : (
          <>
            <div className="flex flex-col gap-1">
              <h4 className="text-xs text-muted">{t('aiUsage.byService')}</h4>
              {list(byService(services), limits(services))}
            </div>
            {features.length > 0 && (
              <div className="flex flex-col gap-1">
                <h4 className="text-xs text-muted">{t('aiUsage.byFeature')}</h4>
                {list(byFeature(features))}
              </div>
            )}
          </>
        )}
      </div>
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
      {period(t('aiUsage.today'), usage.data?.today ?? [], usage.data?.today_by_feature ?? [])}
      {period(
        t('aiUsage.week'),
        usage.data?.last_7_days ?? [],
        usage.data?.last_7_days_by_feature ?? [],
      )}
    </div>
  )
}
