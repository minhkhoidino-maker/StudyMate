import { Coins, Flame } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useWallet } from '../api/hooks/progress'
import { Mascot } from './Mascot'

const STREAK_STEP = 10 // same as src/progress/rewards.py

/** Dashboard card: the penguin in its outfit, coins, and how far the next streak bonus is (DSH, PRG-06). */
export function MascotCard() {
  const { t } = useTranslation()
  const wallet = useWallet()
  if (!wallet.data) return null
  const { coins, answer_streak: streak, equipped } = wallet.data
  return (
    <section
      aria-labelledby="mascot-h"
      className="flex items-center gap-3 rounded-sheet bg-sea-soft p-4"
    >
      {/* A still picture: the penguin on the Ask button is this screen's only actor (F2) */}
      <Mascot wearing={equipped} size={84} className="shrink-0" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <h2 id="mascot-h" className="font-bold">
          {t('shop.mascotName')}
        </h2>
        <p className="flex items-center gap-3 text-sm font-semibold tabular-nums">
          <span className="flex items-center gap-1 text-sun-ink">
            <Coins size={14} strokeWidth={2} className="fill-sun text-sun-ink" aria-hidden />
            {coins}
          </span>
          <span className="flex items-center gap-1 text-coral">
            <Flame size={14} strokeWidth={2} aria-hidden />
            {streak}
          </span>
        </p>
        <p className="text-xs text-muted">
          {t('shop.toBonus', { count: STREAK_STEP - (streak % STREAK_STEP) })}
        </p>
        <Link
          to="/shop"
          className="self-start text-sm font-semibold text-sea underline-offset-4 hover:underline"
        >
          {t('shop.goShop')}
        </Link>
      </div>
    </section>
  )
}
