import { Coins, Flame } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useWallet } from '../api/hooks/progress'

/** Coins and the answer streak in the top bar; opens the penguin's shop (PRG-06, PRG-07). */
export function CoinBadge() {
  const { t } = useTranslation()
  const wallet = useWallet()
  if (!wallet.data) return null
  const { coins, answer_streak: streak } = wallet.data
  return (
    <Link
      to="/shop"
      aria-label={t('shop.badge', { coins, streak })}
      className="pressable flex h-8 items-center gap-2 rounded-full bg-surface-2 px-3 text-sm font-semibold tabular-nums hover:bg-surface-3"
    >
      <span className="flex items-center gap-1 text-sun-ink">
        <Coins size={15} strokeWidth={2} className="fill-sun text-sun-ink" aria-hidden />
        {coins}
      </span>
      <span className="flex items-center gap-1 text-coral">
        <Flame size={15} strokeWidth={2} aria-hidden />
        {streak}
      </span>
    </Link>
  )
}
