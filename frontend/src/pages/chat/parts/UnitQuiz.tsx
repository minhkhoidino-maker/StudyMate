import { Check, X } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../../api/client'
import { useSubmitQuiz } from '../../../api/hooks/lesson'
import type { QuizResult } from '../../../api/lessonTypes'
import { penguinReact } from '../../../components/aquarium/penguinBus'
import { Button } from '../../../components/ui/Button'
import type { OnChoice } from './SmallParts'
import { errorText } from '../../../lib/apiError'

type Part = Model<'UnitQuizPart'>
type Item = Model<'QuizItemPublic'>

/**
 * A short check after a unit (message-parts.md 2.4). The part carries no answers; code grades
 * the submit (POST /chat/lessons/{id}/quiz) and only then the right answer and its source
 * sentence appear, item by item, then the score. Pass: the penguin cheers; otherwise it comforts.
 * Then the next turn is asked for with a normal send carrying choice {part_id, value}.
 * `result` lets a reopened chat (or a test) show a graded quiz.
 */
export function UnitQuiz({
  part,
  onChoice,
  result: initialResult = null,
}: {
  part: Part
  onChoice: OnChoice
  result?: QuizResult | null
}) {
  const { t } = useTranslation()
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [result, setResult] = useState<QuizResult | null>(initialResult)
  const submit = useSubmitQuiz(part.lesson_id)
  const complete = part.items.every((i) => (answers[i.item_id] ?? '').trim() !== '')

  async function grade() {
    const res = await submit.mutateAsync({
      quiz_id: part.quiz_id,
      answers: part.items.map((i) => ({ item_id: i.item_id, answer: answers[i.item_id] ?? '' })),
    })
    setResult(res)
    penguinReact(res.passed ? 'cheer' : 'love')
  }

  return (
    <section
      aria-label={t('chat.parts.quiz')}
      className="flex flex-col gap-3 rounded-md bg-surface-2 p-3"
    >
      <h3 className="text-sm font-semibold">{t('chat.parts.quiz')}</h3>
      <ol className="flex flex-col gap-3">
        {part.items.map((item, n) => (
          <QuizItem
            key={item.item_id}
            n={n + 1}
            item={item}
            value={answers[item.item_id] ?? ''}
            onChange={(v) => setAnswers((prev) => ({ ...prev, [item.item_id]: v }))}
            result={result?.results.find((r) => r.item_id === item.item_id)}
            index={n}
          />
        ))}
      </ol>
      {result ? (
        <div
          className="part-enter flex flex-wrap items-center gap-3"
          style={{ ['--i' as string]: part.items.length }}
        >
          <p role="status" className="text-sm font-semibold">
            {t('chat.parts.score', { n: Math.round(result.score * 100) })} ·{' '}
            {result.passed ? t('chat.parts.passed') : t('chat.parts.notPassed')}
          </p>
          <Button
            variant="secondary"
            onClick={() =>
              onChoice(t('chat.parts.continue'), {
                part_id: part.id,
                value: result.passed ? 'continue' : 'review',
              })
            }
          >
            {result.passed ? t('chat.parts.continue') : t('chat.parts.reviewAgain')}
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void grade()} disabled={!complete || submit.isPending}>
            {submit.isPending ? t('chat.parts.checking') : t('chat.parts.checkAnswers')}
          </Button>
          {submit.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, submit.error)}
            </p>
          )}
        </div>
      )}
    </section>
  )
}

function QuizItem({
  n,
  item,
  value,
  onChange,
  result,
  index,
}: {
  n: number
  item: Item
  value: string
  onChange: (v: string) => void
  result?: QuizResult['results'][number]
  index: number
}) {
  const { t } = useTranslation()
  const name = useId()
  const graded = result !== undefined
  const options =
    item.type === 'true_false'
      ? [t('chat.parts.true'), t('chat.parts.false')]
      : (item.options ?? [])
  return (
    <li className="flex flex-col gap-2">
      <p className="text-sm">
        <span className="mr-1 font-semibold tabular-nums">{n}.</span>
        {item.text}
        {item.from_earlier_unit && (
          <span className="ml-2 rounded-full bg-surface px-2 py-0.5 text-xs text-muted">
            {t('chat.parts.fromEarlier')}
          </span>
        )}
      </p>
      {options.length > 0 ? (
        <div role="radiogroup" aria-label={item.text} className="flex flex-wrap gap-2">
          {options.map((o) => (
            <label
              key={o}
              className={`pressable flex cursor-pointer items-center gap-2 rounded-md px-3 py-1.5 text-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-focus ${
                value === o ? 'bg-accent-soft font-medium' : 'bg-surface hover:bg-surface-3'
              } ${graded ? 'pointer-events-none' : ''}`}
            >
              <input
                type="radio"
                name={name}
                value={o}
                checked={value === o}
                disabled={graded}
                onChange={() => onChange(o)}
                className="sr-only"
              />
              {o}
            </label>
          ))}
        </div>
      ) : (
        <input
          type="text"
          value={value}
          disabled={graded}
          onChange={(e) => onChange(e.target.value)}
          aria-label={t('chat.parts.yourAnswer', { n })}
          placeholder={t('chat.parts.fillBlank')}
          className="h-9 max-w-sm rounded-md border border-line bg-surface px-3 text-sm placeholder:text-muted"
        />
      )}
      {result && (
        <p
          className={`part-enter flex items-start gap-1.5 text-sm ${result.correct ? 'text-ok' : 'text-ink'}`}
          style={{ ['--i' as string]: index }}
        >
          {result.correct ? (
            <Check size={16} strokeWidth={2} aria-hidden className="mt-0.5 shrink-0" />
          ) : (
            <X size={16} strokeWidth={2} aria-hidden className="mt-0.5 shrink-0 text-muted" />
          )}
          <span className="min-w-0">
            {result.correct
              ? t('chat.parts.correct')
              : t('chat.parts.answerWas', { answer: result.answer })}
            {result.explanation && <span className="block text-muted">{result.explanation}</span>}
            {result.source && (
              <span className="block text-xs text-muted">
                {t('chat.parts.sourcePage', {
                  file: result.source.file_name,
                  page: result.source.page,
                })}
              </span>
            )}
          </span>
        </p>
      )}
    </li>
  )
}
