import { Check, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Model } from '../../api/client'
import {
  useAttemptQuestions,
  useCheckAnswer,
  usePublishExam,
  useStartAttempt,
  useSubmitAttempt,
  type AnswerFeedback,
} from '../../api/hooks/exams'
import {
  useGeneratePlan,
  type ActionCard,
  type StudyPlan,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { TaskConfirmCard } from '../../components/cards/TaskConfirmCard'
import { Button } from '../../components/ui/Button'
import { ExamForm } from '../exams/ExamForm'
import { QuestionInput } from '../exams/QuestionInput'
import {
  CourseSaveCard,
  PickCard,
  SessionChangeCard,
  ScheduleDraftCard,
  SessionCreateCard,
  TaskDeleteCard,
  TaskUpdateCard,
} from './ChatActionCards'
import { errorText } from '../../lib/apiError'
import type { ScheduleDraft } from '../../api/hooks/scheduleDrafts'

/** Renders the confirm card of an answer. Nothing changes until the user presses its button. */
export function ActionCardView({ card }: { card: ActionCard }) {
  const payload = card.payload as Record<string, unknown>
  if (card.type === 'task_confirm') {
    return (
      <TaskThenPlan
        tasks={payload.tasks as Model<'TaskCreate'>[]}
        warnings={payload.warnings as string[]}
      />
    )
  }
  if (card.type === 'plan_preview') return <PlanPreview plan={payload.plan as StudyPlan} />
  if (card.type === 'exam_settings') {
    return (
      <ExamCard
        exam={payload.exam as Model<'ExamCreate'>}
        warnings={payload.warnings as string[]}
        quiz={Boolean(payload.quiz)}
      />
    )
  }
  if (card.type === 'task_update') {
    return (
      <TaskUpdateCard
        task={payload.task as Task}
        changes={payload.changes as Record<string, string | null>}
      />
    )
  }
  if (card.type === 'task_delete') {
    return <TaskDeleteCard task={payload.task as Task} sessions={Number(payload.sessions)} />
  }
  if (card.type === 'session_change') {
    return (
      <SessionChangeCard
        op={payload.op as 'session_move' | 'session_skip'}
        session={payload.session as StudySession}
        taskTitle={String(payload.task_title ?? '')}
        move={payload.move as { on_date: string; start: string | null; end: string | null } | null}
      />
    )
  }
  // S22 single-session creation card.
  if (card.type === 'session_create') {
    return (
      <SessionCreateCard
        taskId={typeof payload.task_id === 'number' ? payload.task_id : null}
        taskTitle={String(payload.task_title ?? '')}
        onDate={String(payload.on_date ?? '')}
        start={String(payload.start ?? '19:00:00')}
        end={String(payload.end ?? '20:00:00')}
      />
    )
  }
  // CHT-02, ADR 0019: a small change as a draft; the schedule page shows it, Save writes it
  if (card.type === 'schedule_draft') return <ScheduleDraftCard draft={payload as ScheduleDraft} />
  if (card.type === 'course_save') {
    return (
      <CourseSaveCard
        title={String(payload.title ?? '')}
        fileName={String(payload.file_name ?? 'giao-trinh.md')}
        folder={String(payload.folder ?? '')}
        markdown={String(payload.markdown ?? '')}
        chapters={Number(payload.chapters ?? 0)}
        sources={Array.isArray(payload.sources) ? payload.sources.length : 0}
      />
    )
  }
  if (card.type === 'task_pick') {
    return (
      <PickCard
        options={payload.options as { label: string; card: ActionCard }[]}
        render={(chosen) => <ActionCardView card={chosen} />}
      />
    )
  }
  return null
}

/** CHT-02: Save tasks → generate a preview → "Add to schedule". */
function TaskThenPlan({ tasks, warnings }: { tasks: Model<'TaskCreate'>[]; warnings: string[] }) {
  const generate = useGeneratePlan()
  const [plan, setPlan] = useState<StudyPlan | null>(null)
  return (
    <div className="flex flex-col gap-3">
      <TaskConfirmCard
        tasks={tasks}
        warnings={warnings}
        onSaved={async () => setPlan(await generate.mutateAsync())}
      />
      {plan && <PlanPreview plan={plan} />}
    </div>
  )
}

/** EXM-15 editable settings card; with quiz=true it runs a 5-question quiz inline (CHT-06). */
function ExamCard({
  exam,
  warnings,
  quiz,
}: {
  exam: Model<'ExamCreate'>
  warnings: string[]
  quiz: boolean
}) {
  const { t } = useTranslation()
  const publish = usePublishExam()
  const start = useStartAttempt()
  const [created, setCreated] = useState<{ examId: number; attemptId: number | null } | null>(null)

  if (created && quiz && created.attemptId) {
    return <InlineQuiz attemptId={created.attemptId} />
  }
  if (created) {
    return (
      <p role="status" className="flex items-center gap-2 rounded-md bg-ok-soft px-4 py-3 text-ok">
        <Check size={16} strokeWidth={1.5} aria-hidden />
        <Link to={`/exams/${created.examId}`} className="font-medium underline">
          {t('chat.examCreated')}
        </Link>
      </p>
    )
  }
  return (
    <div className="rounded-md bg-surface-2 p-4">
      <ExamForm
        initial={exam}
        warnings={warnings}
        submitLabel={quiz ? t('chat.startQuiz') : t('exams.create')}
        onCreated={async (e) => {
          if (!quiz) return setCreated({ examId: e.id, attemptId: null })
          await publish.mutateAsync(e.id)
          const attempt = await start.mutateAsync(e.id)
          setCreated({ examId: e.id, attemptId: attempt.id })
        }}
      />
    </div>
  )
}

/**
 * One question at a time with instant feedback; the score is saved as a practice attempt
 * (CHT-06, EXM-16). The server grades each answer, so short answers get a real grade too.
 */
function InlineQuiz({ attemptId }: { attemptId: number }) {
  const { t } = useTranslation()
  const questions = useAttemptQuestions(attemptId)
  const check = useCheckAnswer(attemptId)
  const submit = useSubmitAttempt()
  const [index, setIndex] = useState(0)
  const [value, setValue] = useState('')
  const [feedback, setFeedback] = useState<AnswerFeedback | null>(null)
  const [score, setScore] = useState<number | null>(null)
  const list = questions.data ?? []
  const q = list[index]

  if (!q && score === null) return null
  if (score !== null) {
    return (
      <p role="status" className="rounded-md bg-accent-soft px-4 py-3 font-medium">
        {t('chat.quizScore', { score })}{' '}
        <Link to={`/exams/result/${attemptId}`} className="text-accent underline">
          {t('chat.quizReview')}
        </Link>
      </p>
    )
  }

  const graded = feedback?.attempt.answers.find((a) => a.question_id === q.id)
  const right = graded?.credit === 1
  const answer = feedback?.question.correct_answer ?? ''

  return (
    <div className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <p className="text-sm text-muted tabular-nums">
        {t('chat.quizProgress', { n: index + 1, total: list.length })}
      </p>
      <p className="font-medium">{q.text}</p>
      <QuestionInput
        question={q}
        value={value}
        onChange={setValue}
        disabled={feedback !== null || check.isPending}
        reveal={feedback ? answer : null}
      />
      {feedback && (
        <p className={`flex items-start gap-2 text-sm ${right ? 'text-ok' : 'text-danger'}`}>
          {right ? (
            <Check size={16} strokeWidth={1.5} aria-hidden />
          ) : (
            <X size={16} strokeWidth={1.5} aria-hidden />
          )}
          <span>
            {right
              ? t('chat.quizRight')
              : t('chat.quizWrong', {
                  answer: q.type === 'true_false' ? t(`exams.${answer}`) : answer.split('|')[0],
                })}{' '}
            {feedback.question.explanation}
          </span>
        </p>
      )}
      {check.isError && (
        <p role="alert" className="text-sm text-danger">
          {errorText(t, check.error)}
        </p>
      )}
      {feedback === null ? (
        <Button
          className="self-start"
          disabled={!value.trim() || check.isPending}
          onClick={async () => {
            try {
              setFeedback(
                await check.mutateAsync({ question_id: q.id, answer: value, flagged: false }),
              )
            } catch {
              // shown through check.isError
            }
          }}
        >
          {t('chat.quizCheck')}
        </Button>
      ) : (
        <Button
          className="self-start"
          disabled={submit.isPending}
          onClick={async () => {
            if (index + 1 < list.length) {
              setIndex(index + 1)
              setValue('')
              setFeedback(null)
            } else {
              const result = await submit.mutateAsync(attemptId)
              setScore(result.attempt.score ?? 0)
            }
          }}
        >
          {index + 1 < list.length ? t('exams.next') : t('chat.quizFinish')}
        </Button>
      )}
    </div>
  )
}
