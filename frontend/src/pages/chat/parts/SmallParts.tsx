import { Phone } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../../api/client'
import { ActionCardView } from '../ActionCards'

type ChoiceAnswer = Model<'ChoiceAnswer'>
export type OnChoice = (label: string, choice: ChoiceAnswer) => void

/** "Part 2/3 · Step 1/4 · title · ~45 min left" with a line that fills as steps get done
 *  (message-parts.md 2.3). weak and retaught use the same neutral tone as pending: no red. */
export function UnitProgress({
  part,
  onOpenTree,
}: {
  part: Model<'UnitProgressPart'>
  onOpenTree?: () => void
}) {
  const { t } = useTranslation()
  const steps = Math.max(part.sub_unit_count, 1)
  const units = Math.max(part.unit_count, 1)
  // done units plus the share of the current unit already taught
  const doneSteps = part.status === 'done' ? part.sub_unit_index : part.sub_unit_index - 1
  const share = Math.min(1, (part.unit_index - 1 + Math.max(doneSteps, 0) / steps) / units)
  const label =
    part.sub_unit_count > 0
      ? t('chat.parts.progress', {
          u: part.unit_index,
          units: part.unit_count,
          s: part.sub_unit_index,
          steps: part.sub_unit_count,
        })
      : t('chat.parts.progressUnitOnly', { u: part.unit_index, units: part.unit_count })
  return (
    <div className="flex flex-col gap-1.5">
      <p className="flex flex-wrap items-center gap-x-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted">· {part.title}</span>
        {part.minutes_left != null && (
          <span className="text-muted">
            · {t('chat.parts.minutesLeft', { n: part.minutes_left })}
          </span>
        )}
        {onOpenTree && (
          <button
            type="button"
            onClick={onOpenTree}
            className="pressable rounded-md px-1.5 text-sm text-accent hover:bg-surface-2"
          >
            {t('chat.parts.seePlan')}
          </button>
        )}
      </p>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(share * 100)}
        className="h-1.5 overflow-hidden rounded-full bg-surface-3"
      >
        <div
          className="h-full origin-left rounded-full bg-accent transition-transform duration-(--dur-celebrate) ease-(--ease-out)"
          style={{ transform: `scaleX(${share})` }}
        />
      </div>
    </div>
  )
}

/** Chips that carry a value (message-parts.md 2.7): the label is sent as the message text and
 *  the value as ChatSend.choice, so code reads the value, not the wording. */
export function Choices({
  part,
  onChoice,
  disabled,
}: {
  part: Model<'ChoicesPart'>
  onChoice: OnChoice
  disabled?: boolean
}) {
  const { t } = useTranslation()
  return (
    <div
      role="group"
      aria-label={t(`chat.parts.purpose.${part.purpose}`)}
      className="flex flex-wrap gap-2"
    >
      {part.options.map((o, i) => (
        <button
          key={o.value}
          type="button"
          disabled={disabled}
          onClick={() => onChoice(o.label, { part_id: part.id, value: o.value })}
          className="part-stagger pressable rounded-full bg-accent-soft px-3 py-1.5 text-sm hover:bg-surface-3 disabled:opacity-50"
          style={{ ['--i' as string]: Math.min(i, 5) }}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** "Shall we review this on Thursday 19:00?" after the answer (message-parts.md 2.6). Accept is
 *  the card's own save button; decline sends choice {part_id, value: "decline"}. */
export function RevisitOffer({
  part,
  onChoice,
  disabled,
}: {
  part: Model<'RevisitOfferPart'>
  onChoice: OnChoice
  disabled?: boolean
}) {
  const { t } = useTranslation()
  return (
    <section
      aria-label={t('chat.parts.revisit')}
      className="part-enter flex flex-col gap-2 rounded-md bg-sea-soft p-3"
    >
      <p className="text-sm">{part.text}</p>
      <ActionCardView card={part.card} />
      <button
        type="button"
        disabled={disabled}
        onClick={() => onChoice(t('chat.parts.noThanks'), { part_id: part.id, value: 'decline' })}
        className="pressable self-start rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2 disabled:opacity-50"
      >
        {t('chat.parts.noThanks')}
      </button>
    </section>
  )
}

/** Crisis help, fixed by code (message-parts.md 2.9): prominent and calm, no animation, no
 *  penguin; numbers are tel: links. */
export function SafetyBanner({ part }: { part: Model<'SafetyBannerPart'> }) {
  const { t } = useTranslation()
  return (
    <section
      role="region"
      aria-label={t('chat.parts.safetyTitle')}
      className="flex flex-col gap-2 rounded-md border-2 border-accent bg-surface p-4"
    >
      <h3 className="font-semibold">{t('chat.parts.safetyTitle')}</h3>
      <p className="text-sm">{t('chat.parts.safetyBody')}</p>
      <ul className="flex flex-wrap gap-2">
        {part.contacts.map((c) => (
          <li key={c.number}>
            <a
              href={`tel:${c.number}`}
              className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-semibold text-accent-ink hover:bg-accent-hover"
            >
              <Phone size={16} strokeWidth={1.75} aria-hidden />
              <span>{c.label}</span>
              <span className="tabular-nums" translate="no">
                {c.number}
              </span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  )
}
