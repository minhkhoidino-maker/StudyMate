import { useTranslation } from 'react-i18next'

import { Empty } from '../../components/ui/States'

/** Placeholder until this page is ported from the design prototype. */
export default function ProgressPage() {
  const { t } = useTranslation()
  return <Empty title={t('common.comingSoon')} />
}
