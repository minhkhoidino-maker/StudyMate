import { Check, ChevronDown, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useQuestionSource, useWhy, type Answer, type Question } from '../../api/hooks/exams'
import { shownAnswer } from '../../lib/exams'
import { CrossReferenceList } from './CrossReferenceList'
import { GradedBy, RubricScores } from './Rubric'
import { SourceChip } from './SourceChip'
import { errorText, serverText } from '../../lib/apiError'

const LOW_CONFIDENCE = 0.6 // EXM-09: below this the grade says "check yourself"

/**
 * Feedback for one checked answer: right or wrong, the correct answer, the explanation, the
 * source sentence, "ask why" and the way to dispute the answer (EXM-16, EXM-17, EXM-21, EXM-22).
 * `newTab` opens the source and the chat beside an attempt that is still running.
 */
export function AnswerFeedback({
  question,
  answer,
  current = null,
  onReport,
  newTab = false,
}: {
  question: Question
  answer: Answer
  /** The question's answer today, when it changed after this answer was given (EXM-17). */
  current?: string | null
  onReport?: () => void
  newTab?: boolean
}) {
  const { t } = useTranslation()
  const hasSource = question.source_chunk_id !== null
  const source = useQuestionSource(question.id, hasSource)
  const right = answer.credit === 1
  const tone = answer.reported
    ? 'bg-surface-2'
    : right
      ? 'bg-ok-soft'
      : answer.credit > 0
        ? 'bg-warn-soft'
        : 'bg-danger-soft'
  const ink = right ? 'text-ok' : answer.credit > 0 ? 'text-warn' : 'text-danger'
  const correct = shownAnswer(question, question.correct_answer, t)
  const [whyOpen, setWhyOpen] = useState(false)
  const prompt = t('exams.askWhyPrompt', { question: question.text, answer: correct })
  const chat = `/chat?prompt=${encodeURIComponent(prompt)}${source.data ? `&file=${source.data.file_id}` : ''}`

  return (
    <div role="status" className={`flex flex-col gap-2 rounded-md p-4 ${tone}`}>
      {answer.reported ? (
        <p className="font-semibold">{t('exams.reportedExcluded')}</p>
      ) : (
        <p className={`flex items-center gap-1.5 font-semibold ${ink}`}>
          {right ? (
            <Check size={16} strokeWidth={2} aria-hidden />
          ) : (
            <X size={16} strokeWidth={2} aria-hidden />
          )}
          {right ? t('exams.right') : answer.credit > 0 ? t('exams.partial') : t('exams.wrong')}
        </p>
      )}
      {answer.reported ? (
        <p>
          <span className="text-muted">
            {current != null ? t('exams.answerNow') : t('exams.answerThen')}:{' '}
          </span>
          <span className="font-medium">
            {shownAnswer(question, current ?? question.correct_answer, t)}
          </span>
        </p>
      ) : (
        !right &&
        (question.type === 'essay' ? (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium">{t('exams.modelAnswer')}</summary>
            <p className="mt-1 whitespace-pre-line">{correct}</p>
          </details>
        ) : (
          <p>
            <span className="text-muted">{t('exams.correct')}: </span>
            <span className="font-medium">{correct}</span>
          </p>
        ))
      )}
      {question.explanation && <p>{question.explanation}</p>}
      {answer.grade_reason && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <span>{serverText(t, answer.grade_reason)}</span>
          <GradedBy by={answer.graded_by} />
          {answer.grade_confidence != null && answer.grade_confidence < LOW_CONFIDENCE && (
            <span className="font-medium text-warn">{t('exams.checkYourself')}</span>
          )}
        </p>
      )}
      <RubricScores scores={answer.rubric_scores ?? []} />
      {!right && !answer.reported && (
        <CrossReferenceList questionId={question.id} newTab={newTab} />
      )}
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <SourceChip questionId={question.id} hasSource={hasSource} newTab={newTab} />
        {!answer.reported && (
          <button
            type="button"
            aria-expanded={whyOpen}
            onClick={() => setWhyOpen((open) => !open)}
            className="pressable inline-flex h-8 items-center gap-1 rounded-md bg-surface px-3 text-sm hover:bg-surface-3"
          >
            {t('exams.askWhy')}
            <ChevronDown
              size={14}
              strokeWidth={1.5}
              aria-hidden
              className={`transition-transform duration-(--dur-fast) ${whyOpen ? 'rotate-180' : ''}`}
            />
          </button>
        )}
        {onReport && !answer.reported && (
          <button
            type="button"
            onClick={onReport}
            className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm underline-offset-4 hover:underline"
          >
            {t('exams.reportWrong')}
          </button>
        )}
      </div>
      {whyOpen && (
        <WhyPanel
          questionId={question.id}
          answer={right ? '' : answer.answer}
          chat={chat}
          newTab={newTab}
        />
      )}
    </div>
  )
}

/**
 * "Ask why" answered in place: a green panel with the AI's explanation from the source passage
 * and the sentence it rests on; the chat stays one click away for follow-up questions (EXM-22).
 */
function WhyPanel({
  questionId,
  answer,
  chat,
  newTab,
}: {
  questionId: number
  answer: string
  chat: string
  newTab: boolean
}) {
  const { t } = useTranslation()
  const why = useWhy(questionId, answer, true)
  return (
    <div className="flex flex-col gap-2 rounded-md border border-ok/30 bg-ok-soft p-4 text-sm">
      <p className="font-semibold text-ok">{t('exams.whyTitle')}</p>
      {why.isLoading && <p className="text-muted">{t('exams.whyLoading')}</p>}
      {why.isError && <p role="alert">{errorText(t, why.error)}</p>}
      {why.data && (
        <>
          {why.data.text && <p className="leading-relaxed">{why.data.text}</p>}
          {why.data.sentence && why.data.sentence.trim() !== why.data.text.trim() && (
            <p>
              <span className="text-muted">{t('exams.sourceSays')}: </span>
              <q>{why.data.sentence}</q>
            </p>
          )}
          {!why.data.from_ai && <p className="text-muted">{t('exams.whyNoAi')}</p>}
        </>
      )}
      <Link
        to={chat}
        target={newTab ? '_blank' : undefined}
        rel={newTab ? 'noreferrer' : undefined}
        className="self-start font-medium text-ok underline-offset-4 hover:underline"
      >
        {t('exams.whyMore')}
      </Link>
    </div>
  )
}
