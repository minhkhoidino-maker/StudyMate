import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { ApiError, type Model } from '../../api/client'
import {
  useQuestionSource,
  useRecheckQuestion,
  useReportQuestion,
  useResolveQuestion,
  type AnswerProposal,
  type Question,
  type QuestionReview,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Chip, TextArea } from '../../components/ui/Form'
import { disputeLink, shownAnswer, sourceLink } from '../../lib/exams'
import { errorText } from '../../lib/apiError'

type Reason = Model<'ReportReason'>
const REASONS: Reason[] = ['wrong_answer', 'unclear', 'not_in_source']
const LINK_TEXT = 600 // long essays are cut in the chat link; the full text stays in the exam

function clip(text: string): string {
  return text.length > LINK_TEXT ? `${text.slice(0, LINK_TEXT)}…` : text
}

/** What the dialog needs of a question whose answer the student has already seen. */
export type Reportable = Pick<
  Question,
  'id' | 'exam_id' | 'type' | 'text' | 'options' | 'correct_answer' | 'source_chunk_id' | 'status'
>

/**
 * Report a question, then argue it out in Chat: the chat opens with the student's answer, the
 * stored answer and the source, and the student settles it there (DisputePanel). The student
 * has the last word, not the AI, which can be wrong too (EXM-17).
 */
export function ReportDialog({
  question,
  attemptId,
  mine = '',
  newTab = false,
  onClose,
  onChanged,
}: {
  question: Reportable | null
  attemptId?: number
  /** The student's own answer, quoted in the chat. */
  mine?: string
  /** Open the chat in a new tab: an attempt in progress stays open. */
  newTab?: boolean
  onClose: () => void
  /** Called with the question as it is after the report. */
  onChanged?: (question: QuestionReview) => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={question !== null} onClose={onClose} title={t('exams.reportTitle')} wide>
      {question && (
        <ReportStep
          key={question.id}
          question={question}
          attemptId={attemptId}
          mine={mine}
          newTab={newTab}
          onClose={onClose}
          onChanged={onChanged}
        />
      )}
    </Dialog>
  )
}

function ReportStep({
  question,
  attemptId,
  mine,
  newTab,
  onClose,
  onChanged,
}: {
  question: Reportable
  attemptId?: number
  mine: string
  newTab: boolean
  onClose: () => void
  onChanged?: (question: QuestionReview) => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const report = useReportQuestion()
  const source = useQuestionSource(question.id, question.source_chunk_id !== null)
  const [reason, setReason] = useState<Reason>('wrong_answer')
  const reported = question.status === 'reported'
  const link = disputeLink({
    question,
    mine: clip(mine),
    fileId: source.data?.file_id ?? null,
    prompt: t('exams.disputePrompt', {
      question: clip(question.text),
      answer: clip(shownAnswer(question, question.correct_answer, t)),
      mine: mine ? clip(shownAnswer(question, mine, t)) : t('exams.disputeNoAnswer'),
    }),
  })

  function openChat() {
    onClose()
    if (newTab) window.open(link, '_blank', 'noopener')
    else navigate(link)
  }

  async function send() {
    const now = await report.mutateAsync({
      id: question.id,
      body: { reason, attempt_id: attemptId ?? null },
    })
    onChanged?.(now)
    openChat()
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="font-medium">{question.text}</p>
      {reported ? (
        <p className="rounded-md bg-warn-soft px-4 py-3 text-sm">{t('exams.reportedNote')}</p>
      ) : (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">{t('exams.reportWhy')}</legend>
          {REASONS.map((r) => (
            <label
              key={r}
              className={`pressable flex cursor-pointer items-center gap-3 rounded-md px-4 py-2.5 ${
                reason === r ? 'bg-accent-soft' : 'bg-surface-2 hover:bg-surface-3'
              }`}
            >
              <input
                type="radio"
                name="report-reason"
                checked={reason === r}
                onChange={() => setReason(r)}
                className="accent-(--color-accent)"
              />
              {t(`exams.reasons.${r}`)}
            </label>
          ))}
        </fieldset>
      )}
      <p className="text-sm text-muted">{t('exams.disputeHint')}</p>
      {report.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, report.error)}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button onClick={() => (reported ? openChat() : void send())} disabled={report.isPending}>
          {reported ? t('exams.disputeOpen') : t('exams.reportSend')}
        </Button>
      </div>
    </div>
  )
}

/**
 * Settle a reported question, shown in Chat next to the conversation: fix the answer yourself,
 * ask the AI to re-check it against the source, keep it or drop the question (EXM-17).
 * Nothing the AI proposes is saved until the student presses a button.
 */
export function DisputePanel({
  question,
  mine = '',
  onDone,
}: {
  question: Reportable
  /** The student's own answer: one click makes it the new answer. */
  mine?: string
  onDone: (question: QuestionReview) => void
}) {
  const { t } = useTranslation()
  const recheck = useRecheckQuestion()
  const resolve = useResolveQuestion()
  const [fixing, setFixing] = useState(true)
  const [answer, setAnswer] = useState('')
  const [unsupported, setUnsupported] = useState(false)
  const [proposal, setProposal] = useState<AnswerProposal | null>(null)
  const hasSource = question.source_chunk_id !== null
  const source = useQuestionSource(question.id, hasSource)
  const busy = resolve.isPending || recheck.isPending
  const shown = (value: string) => shownAnswer(question, value, t)

  async function decide(body: Model<'QuestionResolve'>) {
    let now: QuestionReview
    try {
      now = await resolve.mutateAsync({ id: question.id, body })
    } catch (error) {
      // Code could not find the new answer in the passage: ask once more before saving it
      if (error instanceof ApiError && error.code === 'ANSWER_NOT_SUPPORTED') setUnsupported(true)
      return
    }
    onDone(now)
  }

  async function askAi() {
    setFixing(false)
    setProposal(null)
    try {
      setProposal(await recheck.mutateAsync(question.id))
    } catch {
      // shown below through recheck.isError
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="font-medium">{question.text}</p>
      <dl className="flex flex-col gap-3 text-sm">
        <div>
          <dt className="text-muted">{t('exams.currentAnswer')}</dt>
          <dd className="font-medium">{shown(question.correct_answer)}</dd>
        </div>
        {source.data && (
          <div>
            <dt className="text-muted">{t('exams.sourceSays')}</dt>
            <dd>
              <q>{source.data.snippet}</q>{' '}
              <Link
                to={sourceLink(source.data)}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-accent"
              >
                {t('exams.openSource')}
              </Link>
            </dd>
          </div>
        )}
      </dl>

      {fixing && (
        <div className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
          {question.type === 'multiple_choice' || question.type === 'true_false' ? (
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium">{t('exams.newAnswer')}</legend>
              {(question.type === 'true_false' ? ['true', 'false'] : question.options).map((o) => (
                <label key={o} className="flex cursor-pointer items-center gap-3">
                  <input
                    type="radio"
                    name="new-answer"
                    checked={answer === o}
                    onChange={() => {
                      setAnswer(o)
                      setUnsupported(false)
                    }}
                    className="accent-(--color-accent)"
                  />
                  {shown(o)}
                </label>
              ))}
            </fieldset>
          ) : question.type === 'essay' ? (
            <TextArea
              label={t('exams.modelAnswer')}
              value={answer}
              name="new-answer"
              maxLength={4000}
              rows={5}
              onChange={(e) => {
                setAnswer(e.target.value)
                setUnsupported(false)
              }}
            />
          ) : (
            <Field
              label={t('exams.newAnswer')}
              hint={question.type === 'fill_blank' ? t('exams.alternativesHint') : undefined}
              value={answer}
              name="new-answer"
              autoComplete="off"
              maxLength={4000}
              onChange={(e) => {
                setAnswer(e.target.value)
                setUnsupported(false)
              }}
            />
          )}
          {mine && mine !== answer && (
            <button
              type="button"
              onClick={() => {
                setAnswer(mine)
                setUnsupported(false)
              }}
              className="pressable self-start text-sm font-medium text-accent underline-offset-4 hover:underline"
            >
              {t('exams.useMine')}
            </button>
          )}
          {unsupported && (
            <p role="alert" className="text-sm text-warn">
              {t('exams.notSupported')}
            </p>
          )}
          <Button
            className="self-start"
            disabled={busy || !answer.trim()}
            onClick={() =>
              void decide({ action: 'fix', correct_answer: answer, force: unsupported })
            }
          >
            {unsupported ? t('exams.saveAnyway') : t('exams.saveAnswer')}
          </Button>
        </div>
      )}

      {recheck.isPending && (
        <p role="status" className="text-sm text-muted">
          {t('exams.aiChecking')}
        </p>
      )}
      {recheck.isError && (
        <p role="alert" className="rounded-md bg-surface-2 px-4 py-3 text-sm">
          {t('exams.aiUnavailable')}
        </p>
      )}
      {proposal && (
        <div className="flex flex-col gap-2 rounded-md bg-surface-2 p-4 text-sm">
          <p>
            <span className="text-muted">{t('exams.aiSays')}: </span>
            <span className="font-medium">{shown(proposal.correct_answer)}</span>
          </p>
          <div className="flex flex-wrap gap-2">
            <Chip tone={proposal.agrees ? 'ok' : 'warn'}>
              {proposal.agrees ? t('exams.aiAgrees') : t('exams.aiDiffers')}
            </Chip>
            <Chip>{t('exams.aiConfidence', { pct: Math.round(proposal.confidence * 100) })}</Chip>
            {!proposal.supported && <Chip tone="warn">{t('exams.aiUnsupported')}</Chip>}
          </div>
          {!proposal.answerable && <p>{t('exams.aiNotAnswerable')}</p>}
          <p>{proposal.explanation}</p>
          {!proposal.agrees && (
            <Button
              className="self-start"
              disabled={busy}
              onClick={() =>
                void decide({
                  action: 'fix',
                  correct_answer: proposal.correct_answer,
                  explanation: proposal.explanation,
                  force: true, // the warning chip above already told the student
                })
              }
            >
              {t('exams.useThisAnswer')}
            </Button>
          )}
        </div>
      )}
      {resolve.isError && !unsupported && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, resolve.error)}
        </p>
      )}

      <div className="flex flex-col gap-2">
        <p className="text-sm font-medium">{t('exams.decide')}</p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => {
              setFixing(true)
              setProposal(null)
            }}
          >
            {t('exams.fixSelf')}
          </Button>
          {hasSource && (
            <Button variant="secondary" disabled={busy} onClick={() => void askAi()}>
              {t('exams.askAI')}
            </Button>
          )}
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => void decide({ action: 'keep', force: false })}
          >
            {t('exams.keepAnswer')}
          </Button>
          <Button
            variant="ghost"
            className="text-danger!"
            disabled={busy}
            onClick={() => void decide({ action: 'reject', force: false })}
          >
            {t('exams.dropQuestion')}
          </Button>
        </div>
      </div>
    </div>
  )
}
