import { Camera } from 'lucide-react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { usePhotoAnswer, type QuestionPublic } from '../../api/hooks/exams'
import { letter } from '../../lib/exams'
import { errorText } from '../../lib/apiError'

const LOW_READ = 0.6 // below this the photo text needs a careful look

/**
 * Answer control for one question: radios for MC/TF, text for fill-in and short answer, a long
 * text with "read a photo of my work" for essays (EXM-06, EXM-24, EXM-25). Options a 50/50 hint
 * removed are greyed out (PRG-07).
 * With `reveal` (the correct answer of a checked question) the right option turns green and a
 * wrong choice red, so the feedback is on the options themselves (EXM-16).
 */
export function QuestionInput({
  question,
  value,
  onChange,
  disabled = false,
  reveal = null,
  hints = false,
  hidden = [],
  attemptId,
}: {
  question: QuestionPublic
  value: string
  onChange: (value: string) => void
  disabled?: boolean
  reveal?: string | null
  /** Show the 1-4 key next to each option (pages that bind those keys). */
  hints?: boolean
  /** Options greyed out by a 50/50 hint. */
  hidden?: string[]
  /** Needed for reading a photo of an essay answer. */
  attemptId?: number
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
        {options.map((o, i) => {
          const chosen = value === o.value
          const gone = hidden.includes(o.value) && reveal === null
          const badge =
            reveal !== null && o.value === reveal
              ? 'bg-ok text-surface'
              : reveal !== null && chosen
                ? 'bg-danger text-surface'
                : chosen
                  ? 'bg-accent text-accent-ink'
                  : 'bg-surface text-muted'
          const tone =
            reveal !== null && o.value === reveal
              ? 'bg-ok-soft'
              : reveal !== null && chosen
                ? 'bg-danger-soft'
                : chosen
                  ? 'bg-accent-soft'
                  : disabled
                    ? 'bg-surface-2'
                    : 'bg-surface-2 hover:bg-surface-3'
          return (
            <label
              key={o.value}
              className={`pressable flex items-center gap-3 rounded-md px-4 py-3 has-focus-visible:outline-2 has-focus-visible:outline-(--color-focus) ${tone} ${
                disabled || gone ? '' : 'cursor-pointer'
              } ${gone ? 'opacity-40 line-through' : ''}`}
            >
              <input
                type="radio"
                name={`q-${question.id}`}
                value={o.value}
                disabled={gone}
                checked={chosen}
                onChange={() => onChange(o.value)}
                className="sr-only"
              />
              <span
                aria-hidden
                className={`grid size-7 shrink-0 place-items-center rounded-full text-sm font-semibold ${badge}`}
              >
                {question.type === 'multiple_choice' ? letter(i) : i === 0 ? '✓' : '✕'}
              </span>
              <span className="min-w-0 flex-1">{o.label}</span>
              {hints && (
                <kbd aria-hidden className="hidden font-sans text-sm text-muted md:block">
                  {i + 1}
                </kbd>
              )}
            </label>
          )
        })}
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
          name={`q-${question.id}`}
          autoComplete="off"
          maxLength={200}
          onChange={(e) => onChange(e.target.value)}
          className="h-10 rounded-md border border-line bg-surface px-3"
        />
      </label>
    )
  }
  const essay = question.type === 'essay'
  return (
    <div className="flex flex-col gap-2">
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">{t('exams.yourAnswer')}</span>
        <textarea
          value={value}
          disabled={disabled}
          name={`q-${question.id}`}
          autoComplete="off"
          maxLength={essay ? 8000 : 2000}
          rows={essay ? 10 : 5}
          placeholder={essay ? t('exams.essayPlaceholder') : undefined}
          onChange={(e) => onChange(e.target.value)}
          className="rounded-md border border-line bg-surface px-3 py-2 leading-relaxed"
        />
      </label>
      {essay && !disabled && attemptId !== undefined && (
        <PhotoAnswer
          attemptId={attemptId}
          questionId={question.id}
          onText={(text) => onChange(value.trim() ? [value.trimEnd(), text].join('\n\n') : text)}
        />
      )}
    </div>
  )
}

/**
 * "Photo of my work": the AI reads a handwritten answer (theory or a math solution) into the
 * text box, where the student checks it before grading. The photo itself is not kept (EXM-25).
 */
function PhotoAnswer({
  attemptId,
  questionId,
  onText,
}: {
  attemptId: number
  questionId: number
  onText: (text: string) => void
}) {
  const { t } = useTranslation()
  const read = usePhotoAnswer(attemptId)
  const input = useRef<HTMLInputElement>(null)
  const [note, setNote] = useState<'ok' | 'unclear' | 'empty' | null>(null)

  async function pick(file: File | undefined) {
    if (!file) return
    setNote(null)
    try {
      const result = await read.mutateAsync({ questionId, file })
      if (!result.text.trim()) return setNote('empty')
      onText(result.text.trim())
      setNote(result.confidence < LOW_READ ? 'unclear' : 'ok')
    } catch {
      // shown through read.isError
    } finally {
      if (input.current) input.current.value = ''
    }
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={read.isPending}
          className="pressable inline-flex h-9 items-center gap-2 rounded-full bg-sea-soft px-4 text-sm font-medium text-sea hover:brightness-95 disabled:opacity-60"
        >
          <Camera size={16} strokeWidth={1.75} aria-hidden />
          {read.isPending ? t('exams.photoReading') : t('exams.photoButton')}
        </button>
        <span className="text-xs text-muted">{t('exams.photoPrivacy')}</span>
      </div>
      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-label={t('exams.photoButton')}
        onChange={(e) => void pick(e.target.files?.[0])}
      />
      {note && (
        <p role="status" className={`text-sm ${note === 'ok' ? 'text-muted' : 'text-warn'}`}>
          {t(`exams.photoNote.${note}`)}
        </p>
      )}
      {read.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, read.error)}
        </p>
      )}
    </div>
  )
}
