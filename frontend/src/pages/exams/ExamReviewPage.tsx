import { RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import type { Model } from '../../api/client'
import {
  useAddQuestion,
  useDeleteQuestion,
  useExam,
  usePublishExam,
  useQuestions,
  useRegenerateQuestion,
  useStartAttempt,
  useUpdateQuestion,
  type Question,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Chip, Select, TextArea } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'

/** Review, edit, regenerate, delete and add questions, then publish (EXM-04, EXM-05). */
export default function ExamReviewPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const examId = Number(useParams().examId)
  const exam = useExam(examId)
  const questions = useQuestions(examId)
  const publish = usePublishExam()
  const start = useStartAttempt()

  if (exam.isLoading || questions.isLoading) return <Loading />
  if (exam.isError) return <ErrorState message={exam.error.message} />

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <Link to="/exams" className="text-sm text-muted hover:text-ink">
            ← {t('pages.exams')}
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight">{exam.data?.title}</h1>
        </div>
        <div className="flex gap-2">
          {exam.data?.status === 'draft' ? (
            <Button onClick={() => publish.mutate(examId)} disabled={publish.isPending}>
              {t('exams.publish')}
            </Button>
          ) : (
            <Button
              onClick={async () => navigate(`/exams/take/${(await start.mutateAsync(examId)).id}`)}
              disabled={start.isPending}
            >
              {t('exams.take')}
            </Button>
          )}
        </div>
      </header>
      {publish.isError && <ErrorState message={publish.error.message} />}
      {questions.data?.length === 0 && (
        <EmptyState title={t('exams.noQuestions')} body={t('exams.noQuestionsBody')} />
      )}
      <ol className="flex flex-col gap-4">
        {questions.data?.map((q, i) => (
          <QuestionEditor key={`${q.id}-${q.text}`} question={q} index={i} />
        ))}
      </ol>
      <AddQuestion examId={examId} />
    </section>
  )
}

function QuestionEditor({ question, index }: { question: Question; index: number }) {
  const { t } = useTranslation()
  const update = useUpdateQuestion()
  const regenerate = useRegenerateQuestion()
  const remove = useDeleteQuestion()
  const [draft, setDraft] = useState(question)
  const changed = JSON.stringify(draft) !== JSON.stringify(question)

  return (
    <li className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium tabular-nums">{index + 1}.</span>
        <Chip>{t(`exams.typeNames.${question.type}`)}</Chip>
        {question.topic && <Chip tone="accent">{question.topic}</Chip>}
        <Chip tone={question.edited ? 'warn' : 'neutral'}>
          {question.edited
            ? t('exams.edited')
            : question.source_chunk_id
              ? t('exams.fromFiles')
              : t('exams.sourceDeleted')}
        </Chip>
        <div className="ml-auto flex gap-1">
          {question.source_chunk_id && (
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
            onClick={() => remove.mutate(question.id)}
            className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-danger"
          >
            <Trash2 size={16} strokeWidth={1.5} aria-hidden />
          </button>
        </div>
      </div>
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
          {update.error.message}
        </p>
      )}
      {changed && (
        <div className="flex gap-2">
          <Button
            className="h-8"
            onClick={() =>
              update.mutate({
                id: question.id,
                body: {
                  text: draft.text,
                  options: draft.options,
                  correct_answer: draft.correct_answer,
                  explanation: draft.explanation,
                  topic: draft.topic,
                },
              })
            }
          >
            {t('common.save')}
          </Button>
          <Button variant="ghost" className="h-8" onClick={() => setDraft(question)}>
            {t('common.cancel')}
          </Button>
        </div>
      )}
    </li>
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
        {(['true_false', 'multiple_choice', 'fill_blank', 'short_answer'] as const).map((type) => (
          <option key={type} value={type}>
            {t(`exams.typeNames.${type}`)}
          </option>
        ))}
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
          {add.error.message}
        </p>
      )}
      <Button
        variant="secondary"
        className="self-start"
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
