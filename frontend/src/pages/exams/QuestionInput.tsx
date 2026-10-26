import { useTranslation } from 'react-i18next'

import type { QuestionPublic } from '../../api/hooks/exams'

/** Answer control for one question: radios for MC/TF, text for fill-in and short answer (EXM-06). */
export function QuestionInput({
  question,
  value,
  onChange,
  disabled = false,
}: {
  question: QuestionPublic
  value: string
  onChange: (value: string) => void
  disabled?: boolean
}) {
  const { t } = useTranslation()
  const options =
    question.type === 'true_false'
      ? [
          { value: 'true', label: t('exams.true') },
          { value: 'false', label: t('exams.false') },
        ]
      : question.options.map((o) => ({ value: o, label: o }))

  if (question.type === 'multiple_choice' || question.type === 'true_false') {
    return (
      <fieldset className="flex flex-col gap-2" disabled={disabled}>
        <legend className="sr-only">{question.text}</legend>
        {options.map((o) => (
          <label
            key={o.value}
            className={`pressable flex cursor-pointer items-center gap-3 rounded-md px-4 py-3 ${
              value === o.value ? 'bg-accent-soft' : 'bg-surface-2 hover:bg-surface-3'
            }`}
          >
            <input
              type="radio"
              name={`q-${question.id}`}
              value={o.value}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              className="accent-(--color-accent)"
            />
            {o.label}
          </label>
        ))}
      </fieldset>
    )
  }
  if (question.type === 'fill_blank') {
    return (
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">{t('exams.yourAnswer')}</span>
        <input
          value={value}
          disabled={disabled}
          maxLength={200}
          onChange={(e) => onChange(e.target.value)}
          className="h-10 rounded-md border border-line bg-surface px-3"
        />
      </label>
    )
  }
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">{t('exams.yourAnswer')}</span>
      <textarea
        value={value}
        disabled={disabled}
        maxLength={2000}
        rows={5}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-line bg-surface px-3 py-2"
      />
    </label>
  )
}
