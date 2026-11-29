import { CalendarHeart, Coins, Flame, Shield, Sparkles, Split, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import { useBuyItem, useEquip, useShop, type ShopItem, type Wallet } from '../../api/hooks/progress'
import { Mascot } from '../../components/Mascot'
import { Button } from '../../components/ui/Button'
import { ErrorState, Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { shortDate } from '../../lib/dates'

const STREAK_STEP = 10 // same as src/progress/rewards.py

/** "1/12" (vi) or "1 Dec" (en): a season's dates without the weekday. */
function dayMonth(iso: string, language: string): string {
  const [, month, day] = iso.split('-').map(Number)
  if (language === 'vi') return `${day}/${month}`
  return new Date(2000, month - 1, day).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
  })
}
const BOOST_ICONS: Record<string, LucideIcon> = {
  streak_shield: Shield,
  double_coins: Sparkles,
  fifty_fifty: Split,
}

/**
 * The penguin's shop: coins and the answer streak, boosts, outfits and limited holiday items,
 * with a try-on preview on the big penguin (PRG-06, PRG-07, PRG-08).
 */
export default function ShopPage() {
  const { t, i18n } = useTranslation()
  const shop = useShop()
  const buy = useBuyItem()
  const equip = useEquip()
  const [trying, setTrying] = useState<string | null>(null)

  if (shop.isLoading) return <Loading />
  if (shop.isError || !shop.data)
    return (
      <ErrorState
        onRetry={() => void shop.refetch()}
        message={shop.error ? errorText(t, shop.error) : undefined}
      />
    )

  const { items, wallet } = shop.data
  const owned = new Map(wallet.owned.map((o) => [o.item_id, o.quantity]))
  const bySlot = (id: string) => items.find((i) => i.id === id)?.slot
  const dressed = (extra: string | null) => {
    if (!extra) return wallet.equipped
    const slot = bySlot(extra)
    return [...wallet.equipped.filter((id) => bySlot(id) !== slot), extra]
  }
  const toNext = STREAK_STEP - (wallet.answer_streak % STREAK_STEP)
  const seasonal = items.filter((i) => i.season)
  const skins = items.filter((i) => i.kind === 'skin' && !i.season)
  const boosts = items.filter((i) => i.kind === 'boost')
  const error = buy.error ?? equip.error

  function wear(item: ShopItem) {
    const on = wallet.equipped.includes(item.id)
    equip.mutate(on ? wallet.equipped.filter((id) => id !== item.id) : dressed(item.id))
  }

  const card = (item: ShopItem) => (
    <ItemCard
      key={item.id}
      item={item}
      have={owned.get(item.id) ?? 0}
      wallet={wallet}
      busy={buy.isPending || equip.isPending}
      onBuy={() => buy.mutate(item.id)}
      onWear={() => wear(item)}
      onTry={(on) => setTrying(on && item.kind === 'skin' ? item.id : null)}
      language={i18n.language}
    />
  )

  return (
    <section className="flex flex-col gap-8">
      <h1 className="text-2xl font-semibold tracking-tight">{t('shop.title')}</h1>

      <div className="grid items-center gap-6 rounded-sheet bg-sea-soft p-6 md:grid-cols-[auto_1fr]">
        <div className="mx-auto">
          <Mascot
            wearing={dressed(trying)}
            mood={trying ? 'cheer' : 'happy'}
            size={190}
            label={t('shop.mascotName')}
            greet
            className="bob"
          />
        </div>
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-3">
            <Stat
              icon={Coins}
              tone="bg-sun-soft text-sun-ink"
              value={wallet.coins}
              label={t('shop.coins')}
            />
            <Stat
              icon={Flame}
              tone="bg-coral-soft text-coral"
              value={wallet.answer_streak}
              label={t('shop.streak', { best: wallet.best_answer_streak })}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <p className="text-sm font-medium">
              {t('shop.nextBonus', {
                count: toNext,
                bonus: Math.min(5 * Math.ceil((wallet.answer_streak + 1) / STREAK_STEP), 25),
              })}
            </p>
            <div className="h-3 overflow-hidden rounded-full bg-surface" aria-hidden>
              <div
                className="h-full origin-left rounded-full bg-coral transition-transform duration-(--dur-panel) ease-(--ease-out)"
                style={{
                  transform: `scaleX(${(wallet.answer_streak % STREAK_STEP) / STREAK_STEP})`,
                }}
              />
            </div>
          </div>
          <p className="text-sm text-muted">{t('shop.howToEarn')}</p>
        </div>
      </div>

      {error && (
        <p role="alert" className="rounded-md bg-danger-soft px-4 py-3 text-sm text-danger">
          {error instanceof ApiError && error.code === 'NOT_ENOUGH_COINS'
            ? t('shop.notEnough', {
                missing: (error.details as { missing?: number })?.missing ?? 0,
              })
            : errorText(t, error)}
        </p>
      )}

      {seasonal.length > 0 && (
        <section aria-labelledby="season-h" className="flex flex-col gap-3">
          <h2 id="season-h" className="flex items-center gap-2 text-lg font-semibold">
            <CalendarHeart size={18} strokeWidth={1.75} className="text-coral" aria-hidden />
            {t('shop.limited')}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{seasonal.map(card)}</ul>
        </section>
      )}

      <section aria-labelledby="skins-h" className="flex flex-col gap-3">
        <h2 id="skins-h" className="text-lg font-semibold">
          {t('shop.outfits')}
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{skins.map(card)}</ul>
      </section>

      <section aria-labelledby="boosts-h" className="flex flex-col gap-3">
        <h2 id="boosts-h" className="text-lg font-semibold">
          {t('shop.boosts')}
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{boosts.map(card)}</ul>
      </section>

      <section aria-labelledby="history-h" className="flex flex-col gap-3">
        <h2 id="history-h" className="text-lg font-semibold">
          {t('shop.history')}
        </h2>
        {wallet.recent.length === 0 ? (
          <p className="text-muted">{t('shop.noHistory')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {wallet.recent.map((e) => (
              <li
                key={e.id}
                className="flex items-center gap-3 rounded-md px-3 py-2 text-sm hover:bg-surface-2"
              >
                <span className="min-w-0 flex-1 truncate">
                  {e.item_id
                    ? t('shop.boughtItem', { item: t(`shop.items.${e.item_id}.name`) })
                    : t(`shop.reasons.${e.reason}`)}
                </span>
                <span className="text-muted tabular-nums">
                  {shortDate(e.created_at, i18n.language)}
                </span>
                <span
                  className={`w-16 text-right font-semibold tabular-nums ${e.amount > 0 ? 'text-ok' : 'text-muted'}`}
                >
                  {e.amount > 0 ? `+${e.amount}` : e.amount}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  )
}

function Stat({
  icon: Icon,
  tone,
  value,
  label,
}: {
  icon: LucideIcon
  tone: string
  value: number
  label: string
}) {
  return (
    <div className={`flex items-center gap-3 rounded-md px-4 py-3 ${tone}`}>
      <Icon size={26} strokeWidth={2} aria-hidden />
      <div>
        <p className="text-2xl font-bold leading-none tabular-nums">{value}</p>
        <p className="text-sm font-medium">{label}</p>
      </div>
    </div>
  )
}

function ItemCard({
  item,
  have,
  wallet,
  busy,
  onBuy,
  onWear,
  onTry,
  language,
}: {
  item: ShopItem
  have: number
  wallet: Wallet
  busy: boolean
  onBuy: () => void
  onWear: () => void
  onTry: (on: boolean) => void
  language: string
}) {
  const { t } = useTranslation()
  const skin = item.kind === 'skin'
  const wearing = wallet.equipped.includes(item.id)
  const full = have >= (item.max_owned ?? 1)
  const Icon = BOOST_ICONS[item.id] ?? Sparkles
  const window =
    item.available_from && item.available_until
      ? `${dayMonth(item.available_from, language)} – ${dayMonth(item.available_until, language)}`
      : null

  return (
    <li
      onMouseEnter={() => onTry(true)}
      onMouseLeave={() => onTry(false)}
      onFocus={() => onTry(true)}
      onBlur={() => onTry(false)}
      className={`flex gap-3 rounded-md p-4 ${item.season ? 'bg-coral-soft' : 'bg-surface-2'}`}
    >
      <div
        className={`grid size-20 shrink-0 place-items-center rounded-md ${skin ? 'bg-sea-soft' : 'bg-mint-soft text-mint'}`}
      >
        {skin ? (
          <Mascot wearing={[item.id]} size={72} />
        ) : (
          <Icon size={32} strokeWidth={1.75} aria-hidden />
        )}
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <h3 className="font-semibold">{t(`shop.items.${item.id}.name`)}</h3>
        <p className="text-sm text-muted">{t(`shop.items.${item.id}.desc`)}</p>
        {item.season && window && (
          <p className="text-xs font-semibold text-coral">
            {t(`shop.seasons.${item.season}`)} · {window}
          </p>
        )}
        {!skin && have > 0 && (
          <p className="text-xs font-medium text-mint">
            {t('shop.owned', { count: have, max: item.max_owned })}
          </p>
        )}
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
          {skin && have > 0 ? (
            <Button
              variant={wearing ? 'secondary' : 'primary'}
              className="h-8"
              disabled={busy}
              onClick={onWear}
            >
              {wearing ? t('shop.takeOff') : t('shop.wear')}
            </Button>
          ) : !item.on_sale ? (
            <span className="text-sm font-medium text-muted">{t('shop.comingSoon')}</span>
          ) : (
            <Button
              className="h-8 bg-sun! text-sun-on! [--chunky-edge:var(--color-warn)] hover:brightness-95"
              disabled={busy || full || wallet.coins < item.price}
              onClick={onBuy}
            >
              <Coins size={14} strokeWidth={2} aria-hidden />
              {full ? t('shop.full') : t('shop.buy', { price: item.price })}
            </Button>
          )}
        </div>
      </div>
    </li>
  )
}
