import { CheckCircle2, Scale, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useQuestions, type QuestionReview } from '../../api/hooks/exams'
import { shownAnswer } from '../../lib/exams'
import { DisputePanel } from './ReportDialog'
import { SourceChip } from './SourceChip'

/**
 * A reported question pinned above the chat (EXM-17): the student argues it with the AI in the
 * conversation below, then settles it here. The student decides; the AI only advises.
 */
export function DisputeCard({
  questionId,
  examId,
  mine,
  onClose,
}: {
  questionId: number
  examId: number
  mine: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const questions = useQuestions(examId)
  const [done, setDone] = useState<QuestionReview | null>(null)
  const question = questions.data?.find((q) => q.id === questionId)
  if (questions.isLoading) return null
  if (!question || question.correct_answer === null) return null
  const reportable = { ...question, correct_answer: question.correct_answer }

  return (
    <section
      aria-labelledby="dispute-h"
      className="flex max-h-[45vh] flex-col gap-3 overflow-y-auto rounded-md border border-warn/30 bg-warn-soft p-4"
    >
      <div className="flex items-start gap-2">
        <Scale size={18} strokeWidth={1.75} className="mt-0.5 shrink-0 text-warn" aria-hidden />
        <div className="min-w-0 flex-1">
          <h2 id="dispute-h" className="font-semibold">
            {t('exams.disputeTitle')}
          </h2>
          <p className="text-sm text-muted">{t('exams.disputeBody')}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={t('common.close')}
          className="pressable grid size-8 shrink-0 place-items-center rounded-full hover:bg-surface/60"
        >
          <X size={16} strokeWidth={1.75} aria-hidden />
        </button>
      </div>
      {mine && (
        <p className="text-sm">
          <span className="text-muted">{t('exams.yourAnswer')}: </span>
          <span className="font-medium">{shownAnswer(question, mine, t)}</span>
        </p>
      )}
      {done ? (
        <div className="flex flex-col gap-2 rounded-md bg-surface p-4">
          <p className="flex items-center gap-1.5 font-semibold text-ok">
            <CheckCircle2 size={16} strokeWidth={2} aria-hidden />
            {done.status === 'rejected' ? t('exams.disputeDropped') : t('exams.disputeSaved')}
          </p>
          {done.status !== 'rejected' && done.correct_answer && (
            <p className="text-sm">
              <span className="text-muted">{t('exams.answerNow')}: </span>
              <span className="font-medium">{shownAnswer(done, done.correct_answer, t)}</span>
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <SourceChip questionId={question.id} hasSource={question.source_chunk_id !== null} />
            <Link
              to={`/exams/${examId}`}
              className="font-medium text-accent underline-offset-4 hover:underline"
            >
              {t('exams.disputeBack')}
            </Link>
          </div>
        </div>
      ) : (
        <div className="rounded-md bg-surface p-4">
          <DisputePanel question={reportable} mine={mine} onDone={setDone} />
        </div>
      )}
    </section>
  )
}
