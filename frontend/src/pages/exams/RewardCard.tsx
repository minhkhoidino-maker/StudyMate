import { Coins, Flame, Shield, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { AttemptReward } from '../../api/hooks/progress'
import { useWallet } from '../../api/hooks/progress'
import { Mascot, type MascotMood } from '../../components/Mascot'

/** The penguin cheers (or comforts) and shows the coins this attempt earned (PRG-06, PRG-08). */
export function RewardCard({
  reward,
  score,
}: {
  reward: AttemptReward | null | undefined
  score: number
}) {
  const { t } = useTranslation()
  const wallet = useWallet()
  const mood: MascotMood = score >= 80 ? 'cheer' : score >= 50 ? 'happy' : 'sad'
  const message = score >= 80 ? 'great' : score >= 50 ? 'good' : 'tryAgain'

  return (
    <section
      aria-labelledby="reward-h"
      className="flex flex-col items-center gap-4 rounded-sheet bg-sea-soft p-5 sm:flex-row"
    >
      <Mascot
        wearing={wallet.data?.equipped ?? []}
        mood={mood}
        size={120}
        className="pop-in shrink-0"
      />
      <div className="flex min-w-0 flex-1 flex-col gap-2 text-center sm:text-left">
        <h2 id="reward-h" className="text-lg font-bold">
          {t(`shop.cheer.${message}`)}
        </h2>
        {reward && reward.total > 0 ? (
          <>
            <p className="pop-in pop-later inline-flex items-center gap-2 self-center text-3xl font-bold text-sun-ink sm:self-start">
              <Coins size={28} strokeWidth={2} className="fill-sun text-sun-ink" aria-hidden />+
              {reward.total}
              <span className="text-base font-semibold">{t('shop.coins')}</span>
            </p>
            <ul className="flex flex-wrap justify-center gap-1.5 text-sm sm:justify-start">
              <li className="rounded-full bg-surface px-3 py-1">
                {t('shop.rewardBase', { count: reward.base })}
              </li>
              <li className="rounded-full bg-surface px-3 py-1">
                {t('shop.rewardRight', { count: reward.right_answers })}
              </li>
              {reward.streak_bonus > 0 && (
                <li className="inline-flex items-center gap-1 rounded-full bg-coral-soft px-3 py-1 font-semibold text-coral">
                  <Flame size={13} strokeWidth={2} aria-hidden />
                  {t('shop.rewardStreak', { count: reward.streak_bonus })}
                </li>
              )}
              {reward.doubled && (
                <li className="inline-flex items-center gap-1 rounded-full bg-mint-soft px-3 py-1 font-semibold text-mint">
                  <Sparkles size={13} strokeWidth={2} aria-hidden />
                  {t('shop.rewardDouble')}
                </li>
              )}
              {reward.shield_used > 0 && (
                <li className="inline-flex items-center gap-1 rounded-full bg-mint-soft px-3 py-1 font-semibold text-mint">
                  <Shield size={13} strokeWidth={2} aria-hidden />
                  {t('shop.rewardShield', { count: reward.shield_used })}
                </li>
              )}
            </ul>
          </>
        ) : (
          <p className="text-sm text-muted">{t('shop.rewardNone')}</p>
        )}
        <p className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-sm sm:justify-start">
          {reward && (
            <span className="inline-flex items-center gap-1 font-semibold text-coral">
              <Flame size={14} strokeWidth={2} aria-hidden />
              {t('shop.streakNow', { count: reward.streak_after })}
            </span>
          )}
          <Link to="/shop" className="font-semibold text-sea underline-offset-4 hover:underline">
            {t('shop.goShop')}
          </Link>
        </p>
      </div>
    </section>
  )
}
