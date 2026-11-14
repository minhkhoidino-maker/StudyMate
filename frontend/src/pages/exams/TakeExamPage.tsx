import { Flag } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'

import {
  useAttemptQuestions,
  useAttempts,
  useExams,
  useSaveAnswer,
  useSubmitAttempt,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { ErrorState, Loading } from '../../components/ui/States'
import { QuestionInput } from './QuestionInput'

type Answers = Record<number, { answer: string; flagged: boolean }>
const draftKey = (attemptId: number) => `studymate.attempt.${attemptId}`

/** Take an exam: one question at a time, navigator, flag, timer, autosave, resume (EXM-06, EXM-07). */
export default function TakeExamPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const attemptId = Number(useParams().attemptId)
  const questions = useAttemptQuestions(attemptId)
  const { data: attempts } = useAttempts()
  const { data: exams } = useExams()
  const save = useSaveAnswer(attemptId)
  const submit = useSubmitAttempt()
  const attempt = attempts?.find((a) => a.id === attemptId)
  const exam = exams?.find((e) => e.id === attempt?.exam_id)
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<Answers>({})
  const [confirm, setConfirm] = useState(false)
  const [now, setNow] = useState(() => Date.now())
  const loaded = useRef(false)
  const timers = useRef<Record<number, number>>({})
  // Latest answers and saves still on the wire, so submit can wait for every answer (EXM-06)
  const latest = useRef<Answers>({})
  const inflight = useRef(new Set<Promise<unknown>>())
  const finishing = useRef(false)

  function send(questionId: number) {
    window.clearTimeout(timers.current[questionId])
    delete timers.current[questionId]
    const value = latest.current[questionId]
    if (!value) return
    const request = save.mutateAsync({ question_id: questionId, ...value }).catch(() => undefined) // shown through save.isError; submit still goes ahead
    inflight.current.add(request)
    void request.finally(() => inflight.current.delete(request))
  }

  // Resume: server answers first, then any unsent local draft (ACC-04 keeps answers locally)
  useEffect(() => {
    if (!attempt || loaded.current) return
    loaded.current = true
    if (attempt.submitted_at) {
      navigate(`/exams/result/${attemptId}`, { replace: true })
      return
    }
    const fromServer: Answers = {}
    for (const a of attempt.answers)
      fromServer[a.question_id] = { answer: a.answer, flagged: a.flagged }
    let local: Answers = {}
    try {
      local = JSON.parse(localStorage.getItem(draftKey(attemptId)) ?? '{}') as Answers
    } catch {
      local = {}
    }
    latest.current = { ...fromServer, ...local }
    setAnswers(latest.current)
    // Local answers the server never got are sent now, or grading would miss them (EXM-07)
    for (const [id, value] of Object.entries(local)) {
      const server = fromServer[Number(id)]
      if (server?.answer !== value.answer || server?.flagged !== value.flagged) send(Number(id))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt, attemptId, navigate])

  const limit = exam?.settings.time_limit_min
  const endsAt = limit && attempt ? new Date(attempt.started_at).getTime() + limit * 60_000 : null
  useEffect(() => {
    if (!endsAt) return
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [endsAt])

  async function finish() {
    if (finishing.current) return // timer and button can both fire while saves are flushing
    finishing.current = true
    // Send answers still waiting for their autosave delay, then wait for every save to land
    Object.keys(timers.current).forEach((id) => send(Number(id)))
    await Promise.all(inflight.current)
    try {
      await submit.mutateAsync(attemptId)
    } catch {
      finishing.current = false // let the student press Submit again
      return
    }
    try {
      localStorage.removeItem(draftKey(attemptId))
    } catch {
      // storage blocked
    }
    navigate(`/exams/result/${attemptId}`, { replace: true })
  }

  const left = endsAt ? Math.max(endsAt - now, 0) : null
  useEffect(() => {
    if (left === 0 && !submit.isPending && !submit.isSuccess) void finish()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left])

  function record(
    questionId: number,
    change: Partial<{ answer: string; flagged: boolean }>,
    delay: number,
  ) {
    setAnswers((prev) => {
      const next = {
        ...prev,
        [questionId]: { ...(prev[questionId] ?? { answer: '', flagged: false }), ...change },
      }
      try {
        localStorage.setItem(draftKey(attemptId), JSON.stringify(next))
      } catch {
        // storage blocked: the server copy still autosaves
      }
      latest.current = next
      window.clearTimeout(timers.current[questionId])
      timers.current[questionId] = window.setTimeout(() => send(questionId), delay)
      return next
    })
  }

  if (questions.isLoading || !attempt) return <Loading />
  if (questions.isError) return <ErrorState message={questions.error.message} />
  const list = questions.data ?? []
  const q = list[index]
  const unanswered = list.filter((x) => !answers[x.id]?.answer?.trim()).length

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{exam?.title}</h1>
        <div className="flex items-center gap-3">
          {left !== null && (
            <span
              role="timer"
              aria-live={left < 60_000 ? 'assertive' : 'off'}
              className={`rounded-md px-3 py-1 font-semibold tabular-nums ${left < 60_000 ? 'bg-danger-soft text-danger' : 'bg-surface-2'}`}
            >
              {String(Math.floor(left / 60_000)).padStart(2, '0')}:
              {String(Math.floor((left % 60_000) / 1000)).padStart(2, '0')}
            </span>
          )}
          <Button
            onClick={() => (unanswered ? setConfirm(true) : void finish())}
            disabled={submit.isPending}
          >
            {t('exams.submit')}
          </Button>
        </div>
      </header>

      <nav aria-label={t('exams.navigator')} className="flex flex-wrap gap-1.5">
        {list.map((x, i) => {
          const a = answers[x.id]
          return (
            <button
              key={x.id}
              type="button"
              aria-current={i === index ? 'step' : undefined}
              aria-label={t('exams.goTo', { n: i + 1 })}
              onClick={() => setIndex(i)}
              className={`pressable relative grid size-9 place-items-center rounded-md text-sm tabular-nums ${
                i === index
                  ? 'bg-accent text-accent-ink'
                  : a?.answer?.trim()
                    ? 'bg-accent-soft'
                    : 'bg-surface-2 hover:bg-surface-3'
              }`}
            >
              {i + 1}
              {a?.flagged && (
                <span
                  aria-hidden
                  className="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-warn"
                />
              )}
            </button>
          )
        })}
      </nav>

      {q && (
        <article className="flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-lg font-medium">
              <span className="text-muted tabular-nums">{index + 1}. </span>
              {q.text}
            </h2>
            <button
              type="button"
              aria-pressed={answers[q.id]?.flagged ?? false}
              onClick={() => record(q.id, { flagged: !answers[q.id]?.flagged }, 0)}
              className={`pressable inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-3 text-sm ${
                answers[q.id]?.flagged ? 'bg-warn-soft text-warn' : 'text-muted hover:bg-surface-2'
              }`}
            >
              <Flag size={14} strokeWidth={1.5} aria-hidden />
              {t('exams.flag')}
            </button>
          </div>
          <QuestionInput
            question={q}
            value={answers[q.id]?.answer ?? ''}
            onChange={(value) =>
              record(
                q.id,
                { answer: value },
                q.type === 'multiple_choice' || q.type === 'true_false' ? 0 : 600,
              )
            }
          />
          <div className="flex justify-between">
            <Button variant="ghost" disabled={index === 0} onClick={() => setIndex((i) => i - 1)}>
              {t('exams.previous')}
            </Button>
            <Button
              variant="secondary"
              disabled={index === list.length - 1}
              onClick={() => setIndex((i) => i + 1)}
            >
              {t('exams.next')}
            </Button>
          </div>
        </article>
      )}
      {save.isError && (
        <p role="alert" className="text-sm text-danger">
          {save.error.message}
        </p>
      )}
      {submit.isError && (
        <p role="alert" className="text-sm text-danger">
          {submit.error.message}
        </p>
      )}

      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={t('exams.confirmTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirm(false)}>
              {t('exams.keepGoing')}
            </Button>
            <Button onClick={() => void finish()} disabled={submit.isPending}>
              {t('exams.submit')}
            </Button>
          </>
        }
      >
        <p>{t('exams.confirmBody', { count: unanswered })}</p>
      </Dialog>
    </section>
  )
}
