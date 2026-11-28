import { RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import type { Model } from '../../api/client'
import {
  useAddQuestion,
  useDeleteQuestion,
  useExam,
  useQuestions,
  useRegenerateQuestion,
  useResolveQuestion,
  useStartAttempt,
  useUpdateQuestion,
  type AttemptMode,
  type QuestionReview,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Chip, Select, TextArea } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { ReportDialog, type Reportable } from './ReportDialog'
import { RubricList } from './Rubric'
import { SourceChip } from './SourceChip'
import { usePracticeMode } from '../../lib/practiceMode'
import { StopToggle } from './StopToggle'
import { letter, shownAnswer } from '../../lib/exams'
import { errorText } from '../../lib/apiError'

/** A question whose answer the student has already seen: it can be shown, edited and reported. */
type Seen = QuestionReview & { correct_answer: string; explanation: string }
const isSeen = (q: QuestionReview): q is Seen => q.correct_answer !== null
const STATUS_TONE = {
  unverified: 'neutral',
  verified: 'ok',
  reported: 'warn',
  rejected: 'neutral',
} as const

/**
 * Review an exam's questions before and after practice (EXM-04, EXM-05, EXM-16, EXM-17).
 * A question that was not practised yet shows its text only: no answer, no editing. After
 * practice it shows the answer and can be edited, reported, fixed, dropped or restored.
 */
export default function ExamReviewPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const examId = Number(useParams().examId)
  const exam = useExam(examId)
  const questions = useQuestions(examId)
  const start = useStartAttempt()
  const [reporting, setReporting] = useState<Reportable | null>(null)
  const [starting, setStarting] = useState<AttemptMode | null>(null)
  const { stopAt3, setStopAt3, practiceMode } = usePracticeMode()

  if (exam.isLoading || questions.isLoading) return <Loading />
  if (exam.isError) return <ErrorState message={errorText(t, exam.error)} />
  const list = questions.data ?? []
  const hidden = list.filter((q) => q.status === 'unverified').length
  const waiting = list.filter((q) => q.status === 'reported').length
  const verified = exam.data?.verified_count ?? 0
  const total = exam.data?.question_count ?? 0

  async function take(mode: AttemptMode) {
    setStarting(mode)
    try {
      navigate(`/exams/take/${(await start.mutateAsync({ examId, mode })).id}`)
    } catch {
      // shown through start.isError
    } finally {
      setStarting(null)
    }
  }

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <Link to="/exams" className="text-sm text-muted hover:text-ink">
            ← {t('pages.exams')}
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight">{exam.data?.title}</h1>
          <p className="text-sm text-muted tabular-nums">
            {t('exams.meta', { count: total })} · {t('exams.verifiedOf', { verified, total })}
            {waiting > 0 && ` · ${t('exams.waitingCount', { count: waiting })}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <StopToggle value={stopAt3} onChange={setStopAt3} />
          <Button onClick={() => void take(practiceMode)} disabled={start.isPending || total === 0}>
            {t('exams.modes.practice')}
          </Button>
          <Button
            variant="secondary"
            onClick={() => void take('exam')}
            disabled={start.isPending || verified === 0}
          >
            {starting === 'exam' ? t('exams.preparing') : t('exams.modes.exam')}
          </Button>
        </div>
      </header>
      {start.isError && <ErrorState message={errorText(t, start.error)} />}

      {hidden > 0 && (
        <div className="flex flex-col gap-1 rounded-md bg-accent-soft p-4">
          <h2 className="font-medium">{t('exams.hiddenTitle')}</h2>
          <p className="max-w-prose text-sm">{t('exams.hiddenBody')}</p>
        </div>
      )}
      {verified > 0 && (
        <p className="text-sm text-muted">{t('exams.realExamUses', { count: verified })}</p>
      )}

      {list.length === 0 && (
        <EmptyState title={t('exams.noQuestions')} body={t('exams.noQuestionsBody')} />
      )}
      <ol className="flex flex-col gap-3">
        {list.map((q, i) => (
          <QuestionCard
            key={`${q.id}-${q.text}`}
            question={q}
            index={i}
            onReport={(seen) => setReporting(seen)}
          />
        ))}
      </ol>
      <AddQuestion examId={examId} />
      <ReportDialog question={reporting} onClose={() => setReporting(null)} />
    </section>
  )
}

function QuestionCard({
  question,
  index,
  onReport,
}: {
  question: QuestionReview
  index: number
  onReport: (question: Reportable) => void
}) {
  const { t } = useTranslation()
  const regenerate = useRegenerateQuestion()
  const remove = useDeleteQuestion()
  const resolve = useResolveQuestion()
  const [editing, setEditing] = useState(false)
  const shown = (value: string) => shownAnswer(question, value, t)

  return (
    <li
      className={`flex flex-col gap-3 rounded-md bg-surface-2 p-4 ${
        question.status === 'rejected' ? 'opacity-70' : ''
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium tabular-nums">{index + 1}.</span>
        <Chip>{t(`exams.typeNames.${question.type}`)}</Chip>
        {question.topic && <Chip tone="accent">{question.topic}</Chip>}
        <Chip tone={STATUS_TONE[question.status]}>
          {t(`exams.questionStatus.${question.status}`)}
        </Chip>
        {question.edited && <Chip tone="warn">{t('exams.edited')}</Chip>}
        <div className="ml-auto flex gap-1">
          {question.source_chunk_id !== null && (
            <button
              type="button"
              aria-label={t('exams.regenerate')}
              title={t('exams.regenerate')}
              onClick={() => regenerate.mutate(question.id)}
              disabled={regenerate.isPending}
              className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
            >
              <RefreshCw size={16} strokeWidth={1.5} aria-hidden />
            </button>
          )}
          <button
            type="button"
            aria-label={t('exams.deleteQuestion')}
            title={t('exams.deleteQuestion')}
            onClick={() => remove.mutate(question.id)}
            className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-danger"
          >
            <Trash2 size={16} strokeWidth={1.5} aria-hidden />
          </button>
        </div>
      </div>
      {regenerate.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, regenerate.error)}
        </p>
      )}

      {editing && isSeen(question) ? (
        <QuestionEditor question={question} onDone={() => setEditing(false)} />
      ) : (
        <>
          <p className="font-medium">{question.text}</p>
          {question.type === 'multiple_choice' && (
            <ol className="grid gap-1.5 sm:grid-cols-2">
              {question.options.map((o, i) => {
                const right = o === question.correct_answer
                return (
                  <li
                    key={o}
                    className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm ${
                      right ? 'bg-ok-soft font-medium text-ok' : 'bg-surface'
                    }`}
                  >
                    <span
                      aria-hidden
                      className={`grid size-6 shrink-0 place-items-center rounded-full text-xs font-semibold ${
                        right ? 'bg-ok text-surface' : 'bg-surface-2 text-muted'
                      }`}
                    >
                      {letter(i)}
                    </span>
                    <span className="sr-only">{letter(i)}.</span>
                    <span className="min-w-0 flex-1">{o}</span>
                  </li>
                )
              })}
            </ol>
          )}
          {question.type === 'essay' && <RubricList rubric={question.rubric} />}
          {isSeen(question) ? (
            <div className="flex flex-col gap-1 text-sm">
              <p>
                <span className="text-muted">{t('exams.correct')}: </span>
                <span className="font-medium">{shown(question.correct_answer)}</span>
              </p>
              {question.original_answer && (
                <p className="text-muted">
                  {t('exams.originalAnswer', { answer: shown(question.original_answer) })}
                </p>
              )}
              {question.explanation && <p>{question.explanation}</p>}
            </div>
          ) : (
            <p className="text-sm text-muted">{t('exams.answerHidden')}</p>
          )}
          {isSeen(question) && (
            <div className="flex flex-wrap items-center gap-2">
              <SourceChip questionId={question.id} hasSource={question.source_chunk_id !== null} />
              <button
                type="button"
                onClick={() => setEditing(true)}
                className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm hover:bg-surface-3"
              >
                {t('exams.edit')}
              </button>
              {question.status === 'rejected' ? (
                <button
                  type="button"
                  onClick={() =>
                    resolve.mutate({ id: question.id, body: { action: 'keep', force: false } })
                  }
                  disabled={resolve.isPending}
                  className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm hover:bg-surface-3"
                >
                  {t('exams.restore')}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => onReport(question)}
                  className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm hover:bg-surface-3"
                >
                  {question.status === 'reported' ? t('exams.decideNow') : t('exams.reportWrong')}
                </button>
              )}
            </div>
          )}
        </>
      )}
    </li>
  )
}

/** Edit a question whose answer the student has seen (EXM-04). */
function QuestionEditor({ question, onDone }: { question: Seen; onDone: () => void }) {
  const { t } = useTranslation()
  const update = useUpdateQuestion()
  const [draft, setDraft] = useState(question)

  async function saveDraft() {
    try {
      await update.mutateAsync({
        id: question.id,
        body: {
          text: draft.text,
          options: draft.options,
          correct_answer: draft.correct_answer,
          explanation: draft.explanation,
          topic: draft.topic,
        },
      })
      onDone()
    } catch {
      // shown through update.isError
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <TextArea
        label={t('exams.questionText')}
        value={draft.text}
        onChange={(e) => setDraft({ ...draft, text: e.target.value })}
      />
      {draft.type === 'multiple_choice' && (
        <div className="grid gap-2 sm:grid-cols-2">
          {draft.options.map((o, i) => (
            <Field
              key={i}
              label={t('exams.option', { n: i + 1 })}
              value={o}
              onChange={(e) => {
                const options = [...draft.options]
                const wasCorrect = draft.correct_answer === options[i]
                options[i] = e.target.value
                setDraft({
                  ...draft,
                  options,
                  correct_answer: wasCorrect ? e.target.value : draft.correct_answer,
                })
              }}
            />
          ))}
          <Select
            label={t('exams.correct')}
            value={draft.correct_answer}
            onChange={(e) => setDraft({ ...draft, correct_answer: e.target.value })}
          >
            {draft.options.map((o, i) => (
              <option key={i} value={o}>
                {o}
              </option>
            ))}
          </Select>
        </div>
      )}
      {draft.type === 'true_false' && (
        <Select
          label={t('exams.correct')}
          value={draft.correct_answer}
          onChange={(e) => setDraft({ ...draft, correct_answer: e.target.value })}
        >
          <option value="true">{t('exams.true')}</option>
          <option value="false">{t('exams.false')}</option>
        </Select>
      )}
      {draft.type === 'essay' && (
        <TextArea
          label={t('exams.modelAnswer')}
          value={draft.correct_answer}
          onChange={(e) => setDraft({ ...draft, correct_answer: e.target.value })}
        />
      )}
      {(draft.type === 'fill_blank' || draft.type === 'short_answer') && (
        <Field
          label={t('exams.correct')}
          hint={draft.type === 'fill_blank' ? t('exams.alternativesHint') : undefined}
          value={draft.correct_answer}
          onChange={(e) => setDraft({ ...draft, correct_answer: e.target.value })}
        />
      )}
      <TextArea
        label={t('exams.explanation')}
        value={draft.explanation}
        onChange={(e) => setDraft({ ...draft, explanation: e.target.value })}
      />
      {update.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, update.error)}
        </p>
      )}
      <div className="flex gap-2">
        <Button className="h-8" onClick={() => void saveDraft()} disabled={update.isPending}>
          {t('common.save')}
        </Button>
        <Button variant="ghost" className="h-8 hover:bg-surface-3!" onClick={onDone}>
          {t('common.cancel')}
        </Button>
      </div>
    </div>
  )
}

/** Write an own question; same checks as generated ones, no source rule (EXM-05). */
function AddQuestion({ examId }: { examId: number }) {
  const { t } = useTranslation()
  const add = useAddQuestion()
  const empty: Model<'QuestionCreate'> = {
    type: 'true_false',
    text: '',
    options: [],
    correct_answer: 'true',
    explanation: '',
    topic: '',
    rubric: [], // EXM-24: an essay without its own rubric is graded by the default one
  }
  const [q, setQ] = useState(empty)

  function setType(type: Model<'QuestionCreate'>['type']) {
    setQ({
      ...q,
      type,
      options: type === 'multiple_choice' ? ['', '', '', ''] : [],
      correct_answer: type === 'true_false' ? 'true' : '',
    })
  }

  return (
    <section aria-labelledby="add-q-h" className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <h2 id="add-q-h" className="text-lg font-semibold">
        {t('exams.addOwn')}
      </h2>
      <Select
        label={t('tasks.type')}
        value={q.type}
        onChange={(e) => setType(e.target.value as Model<'QuestionCreate'>['type'])}
      >
        {(['true_false', 'multiple_choice', 'fill_blank', 'short_answer', 'essay'] as const).map(
          (type) => (
            <option key={type} value={type}>
              {t(`exams.typeNames.${type}`)}
            </option>
          ),
        )}
      </Select>
      <TextArea
        label={t('exams.questionText')}
        hint={q.type === 'fill_blank' ? t('exams.blankHint') : undefined}
        value={q.text}
        onChange={(e) => setQ({ ...q, text: e.target.value })}
      />
      {q.type === 'multiple_choice' &&
        (q.options ?? []).map((o, i) => (
          <Field
            key={i}
            label={t('exams.option', { n: i + 1 })}
            value={o}
            onChange={(e) => {
              const options = [...(q.options ?? [])]
              options[i] = e.target.value
              setQ({ ...q, options })
            }}
          />
        ))}
      {q.type === 'true_false' ? (
        <Select
          label={t('exams.correct')}
          value={q.correct_answer}
          onChange={(e) => setQ({ ...q, correct_answer: e.target.value })}
        >
          <option value="true">{t('exams.true')}</option>
          <option value="false">{t('exams.false')}</option>
        </Select>
      ) : q.type === 'multiple_choice' ? (
        <Select
          label={t('exams.correct')}
          value={q.correct_answer}
          onChange={(e) => setQ({ ...q, correct_answer: e.target.value })}
        >
          <option value="">—</option>
          {(q.options ?? []).filter(Boolean).map((o, i) => (
            <option key={i} value={o}>
              {o}
            </option>
          ))}
        </Select>
      ) : q.type === 'essay' ? (
        <TextArea
          label={t('exams.modelAnswer')}
          hint={t('exams.modelAnswerHint')}
          value={q.correct_answer}
          onChange={(e) => setQ({ ...q, correct_answer: e.target.value })}
        />
      ) : (
        <Field
          label={t('exams.correct')}
          value={q.correct_answer}
          onChange={(e) => setQ({ ...q, correct_answer: e.target.value })}
        />
      )}
      <TextArea
        label={t('exams.explanation')}
        value={q.explanation ?? ''}
        onChange={(e) => setQ({ ...q, explanation: e.target.value })}
      />
      {add.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, add.error)}
        </p>
      )}
      <Button
        variant="secondary"
        className="self-start bg-surface! hover:bg-surface-3!"
        disabled={!q.text.trim() || !q.correct_answer.trim() || add.isPending}
        onClick={async () => {
          await add.mutateAsync({ examId, body: q })
          setQ(empty)
        }}
      >
        {t('exams.addQuestion')}
      </Button>
    </section>
  )
}
