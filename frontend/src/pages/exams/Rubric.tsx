import { Bot, Cpu, KeyRound } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'

type Criterion = Model<'RubricCriterion'>
type Score = Model<'RubricScore'>

/** An essay's marking scheme; the default one when the question has none (EXM-24). */
export function RubricList({ rubric }: { rubric: Criterion[] }) {
  const { t } = useTranslation()
  const shown = rubric.length
    ? rubric
    : [
        { name: t('exams.rubricDefault.content'), weight: 50 },
        { name: t('exams.rubricDefault.reasoning'), weight: 30 },
        { name: t('exams.rubricDefault.presentation'), weight: 20 },
      ]
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      <p className="text-muted">
        {rubric.length ? t('exams.rubric') : t('exams.rubricDefaultTitle')}
      </p>
      <ul className="flex flex-wrap gap-1.5">
        {shown.map((c) => (
          <li key={c.name} className="rounded-full bg-surface px-3 py-1">
            {c.name} <span className="font-semibold tabular-nums text-accent">{c.weight}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** How each criterion went for one essay answer, as small bars (EXM-24). */
export function RubricScores({ scores }: { scores: Score[] }) {
  const { t } = useTranslation()
  if (!scores.length) return null
  return (
    <ul aria-label={t('exams.rubric')} className="flex flex-col gap-2 rounded-md bg-surface/70 p-3">
      {scores.map((s) => {
        const pct = Math.round(s.score * 100)
        const tone = pct >= 75 ? 'bg-ok' : pct >= 40 ? 'bg-warn' : 'bg-danger'
        return (
          <li key={s.name} className="flex flex-col gap-1 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-medium">{s.name}</span>
              <span className="tabular-nums text-muted">{pct}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-surface-3" aria-hidden>
              <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
            </div>
            {s.comment && <p className="text-muted">{s.comment}</p>}
          </li>
        )
      })}
    </ul>
  )
}

const GRADERS = { rules: Cpu, ai: Bot, fallback: KeyRound } as const

/** Who decided a free-text grade: code alone, the AI, or key words without the AI (EXM-09). */
export function GradedBy({ by }: { by: Model<'GradedBy'> | null | undefined }) {
  const { t } = useTranslation()
  if (!by) return null
  const Icon = GRADERS[by]
  return (
    <span
      title={t(`exams.gradedByHint.${by}`)}
      className="inline-flex items-center gap-1 rounded-full bg-surface px-2.5 py-0.5 text-xs font-medium text-muted"
    >
      <Icon size={12} strokeWidth={1.75} aria-hidden />
      {t(`exams.gradedBy.${by}`)}
    </span>
  )
}
