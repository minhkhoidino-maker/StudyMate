import { useQuery } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { api, type Model } from '../../api/client'
import {
  usePublishExam,
  useSaveAnswer,
  useStartAttempt,
  useSubmitAttempt,
  type Question,
} from '../../api/hooks/exams'
import { useGeneratePlan, type ActionCard, type StudyPlan } from '../../api/hooks/planner'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { TaskConfirmCard } from '../../components/cards/TaskConfirmCard'
import { Button } from '../../components/ui/Button'
import { ExamForm } from '../exams/ExamForm'
import { QuestionInput } from '../exams/QuestionInput'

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
    return <InlineQuiz examId={created.examId} attemptId={created.attemptId} />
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

/** One question at a time with instant feedback; the score is saved as an attempt (CHT-06). */
function InlineQuiz({ examId, attemptId }: { examId: number; attemptId: number }) {
  const { t } = useTranslation()
  const questions = useQuery({
    queryKey: ['questions', examId],
    queryFn: () => api<Question[]>(`/exams/${examId}/questions`),
  })
  const save = useSaveAnswer(attemptId)
  const submit = useSubmitAttempt()
  const [index, setIndex] = useState(0)
  const [value, setValue] = useState('')
  const [checked, setChecked] = useState<boolean | null>(null)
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

  const correct = (answer: string) => {
    const norm = (s: string) =>
      s.trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd')
    return q.correct_answer.split('|').some((alt) => norm(alt) === norm(answer))
  }

  return (
    <div className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <p className="text-sm text-muted tabular-nums">
        {t('chat.quizProgress', { n: index + 1, total: list.length })}
      </p>
      <p className="font-medium">{q.text}</p>
      <QuestionInput question={q} value={value} onChange={setValue} disabled={checked !== null} />
      {checked !== null && (
        <p className={`flex items-start gap-2 text-sm ${checked ? 'text-ok' : 'text-danger'}`}>
          {checked ? (
            <Check size={16} strokeWidth={1.5} aria-hidden />
          ) : (
            <X size={16} strokeWidth={1.5} aria-hidden />
          )}
          <span>
            {checked
              ? t('chat.quizRight')
              : t('chat.quizWrong', { answer: q.correct_answer.split('|')[0] })}{' '}
            {q.explanation}
          </span>
        </p>
      )}
      {checked === null ? (
        <Button
          className="self-start"
          disabled={!value.trim()}
          onClick={() => {
            save.mutate({ question_id: q.id, answer: value, flagged: false })
            setChecked(q.type === 'short_answer' ? true : correct(value))
          }}
        >
          {t('chat.quizCheck')}
        </Button>
      ) : (
        <Button
          className="self-start"
          onClick={async () => {
            if (index + 1 < list.length) {
              setIndex(index + 1)
              setValue('')
              setChecked(null)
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
