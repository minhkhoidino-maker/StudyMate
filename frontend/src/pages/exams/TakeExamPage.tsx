import { Flag, Split } from 'lucide-react'
import { useEffect, useRef, useState, type TouchEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'

import {
  useAttemptQuestions,
  useAttempts,
  useCheckAnswer,
  useExams,
  useFiftyFifty,
  useRevealedQuestions,
  useSaveAnswer,
  useSubmitAttempt,
  type Answer,
  type Question,
  type QuestionPublic,
} from '../../api/hooks/exams'
import { useWallet } from '../../api/hooks/progress'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { AnswerFeedback } from './AnswerFeedback'
import { QuestionInput } from './QuestionInput'
import { ReportDialog } from './ReportDialog'
import { errorText } from '../../lib/apiError'

type Draft = { answer: string; flagged: boolean; sure: boolean | null }
type Drafts = Record<number, Draft>
const EMPTY: Draft = { answer: '', flagged: false, sure: null }
const LIVES = 3 // EXM-23, same as the server
const SWIPE_PX = 60
const draftKey = (attemptId: number) => `studymate.attempt.${attemptId}`
const isChoice = (q: QuestionPublic) => q.type === 'multiple_choice' || q.type === 'true_false'

/**
 * Take an exam in one of three modes (EXM-06, EXM-07, EXM-16, EXM-18, EXM-19, EXM-23):
 * - practice: check each answer and see the feedback at once; untimed
 * - exam: answer everything, timer, feedback after submit
 * - survival: one question at a time until the third wrong answer
 * Autosave, resume, flag, sure/guess mark, keyboard shortcuts and swipe work in every mode.
 */
export default function TakeExamPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const attemptId = Number(useParams().attemptId)
  const questions = useAttemptQuestions(attemptId)
  const { data: attempts } = useAttempts()
  const { data: exams } = useExams()
  const attempt = attempts?.find((a) => a.id === attemptId)
  const exam = exams?.find((e) => e.id === attempt?.exam_id)
  const mode = attempt?.mode ?? 'practice'
  const instant = mode !== 'exam' // feedback after each question
  const survival = mode === 'survival'
  const revealedQuery = useRevealedQuestions(attemptId, attempt !== undefined && instant)
  const save = useSaveAnswer(attemptId)
  const check = useCheckAnswer(attemptId)
  const submit = useSubmitAttempt()
  const [index, setIndex] = useState(0)
  const [drafts, setDrafts] = useState<Drafts>({})
  const [graded, setGraded] = useState<Record<number, Answer>>({})
  const [revealed, setRevealed] = useState<Record<number, Question>>({})
  const [over, setOver] = useState(false) // three lives: the server closed the attempt
  const [confirm, setConfirm] = useState(false)
  const [reporting, setReporting] = useState<Question | null>(null)
  const [current, setCurrent] = useState<Record<number, string>>({}) // answers after a report
  const fifty = useFiftyFifty(attemptId)
  const wallet = useWallet()
  const [cut, setCut] = useState<Record<number, string[]>>({}) // PRG-07 50/50 hints used now
  const fiftyLeft = wallet.data?.owned.find((o) => o.item_id === 'fifty_fifty')?.quantity ?? 0
  const hiddenFor = (id: number) =>
    cut[id] ?? attempt?.answers.find((a) => a.question_id === id)?.hidden_options ?? []
  const [now, setNow] = useState(() => Date.now())
  const loaded = useRef(false)
  const timers = useRef<Record<number, number>>({})
  // Latest answers and saves still on the wire, so submit can wait for every answer (EXM-06)
  const latest = useRef<Drafts>({})
  const locked = useRef(new Set<number>()) // checked answers: never autosaved again
  const inflight = useRef(new Set<Promise<unknown>>())
  const finishing = useRef(false)
  const touch = useRef<{ x: number; y: number } | null>(null)

  function send(questionId: number) {
    window.clearTimeout(timers.current[questionId])
    delete timers.current[questionId]
    const value = latest.current[questionId]
    if (!value || locked.current.has(questionId)) return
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
    const fromServer: Drafts = {}
    const checked: Record<number, Answer> = {}
    for (const a of attempt.answers) {
      fromServer[a.question_id] = { answer: a.answer, flagged: a.flagged, sure: a.sure ?? null }
      if (a.correct != null) {
        checked[a.question_id] = a
        locked.current.add(a.question_id)
      }
    }
    let local: Drafts = {}
    try {
      local = JSON.parse(localStorage.getItem(draftKey(attemptId)) ?? '{}') as Drafts
    } catch {
      local = {}
    }
    for (const id of locked.current) delete local[id] // the server's graded copy wins
    latest.current = { ...fromServer, ...local }
    setDrafts(latest.current)
    setGraded(checked)
    // Local answers the server never got are sent now, or grading would miss them (EXM-07)
    for (const [id, value] of Object.entries(local)) {
      const server = fromServer[Number(id)]
      if (server?.answer !== value.answer || server?.flagged !== value.flagged) send(Number(id))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt, attemptId, navigate])

  // Resumed practice: bring back the feedback of answers that were already checked (EXM-16)
  useEffect(() => {
    if (!revealedQuery.data) return
    setRevealed((prev) => ({
      ...Object.fromEntries(revealedQuery.data.map((q) => [q.id, q])),
      ...prev,
    }))
  }, [revealedQuery.data])

  const list = questions.data ?? []
  const checkedCount = list.filter((x) => graded[x.id]).length
  const firstOpen = list.findIndex((x) => !graded[x.id])
  // Resumed practice or three lives: continue at the first question that is not checked yet
  const positioned = useRef(false)
  useEffect(() => {
    if (positioned.current || !loaded.current || !questions.data) return
    positioned.current = true
    if (!instant) return
    const open = questions.data.findIndex((x) => !locked.current.has(x.id))
    if (open > 0) setIndex(open)
  }, [questions.data, attempt, instant])

  const limit = mode === 'exam' ? exam?.settings.time_limit_min : null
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

  /** Leave without submitting: every answer is saved first, so Resume finds it (EXM-07). */
  async function saveAndExit() {
    Object.keys(timers.current).forEach((id) => send(Number(id)))
    await Promise.all(inflight.current)
    navigate('/exams')
  }

  const left = endsAt ? Math.max(endsAt - now, 0) : null
  useEffect(() => {
    if (left === 0 && !submit.isPending && !submit.isSuccess) void finish()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left])

  function record(questionId: number, change: Partial<Draft>, delay: number) {
    if (locked.current.has(questionId)) return
    setDrafts((prev) => {
      const next = { ...prev, [questionId]: { ...(prev[questionId] ?? EMPTY), ...change } }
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

  const q = list[index]
  const draft = (q && drafts[q.id]) || EMPTY
  const result = q ? graded[q.id] : undefined
  const full = q ? revealed[q.id] : undefined

  async function checkCurrent() {
    if (!q || !draft.answer.trim() || result || check.isPending) return
    // The pending autosave of this answer is dropped: check stores the same answer, graded
    window.clearTimeout(timers.current[q.id])
    delete timers.current[q.id]
    locked.current.add(q.id)
    await Promise.all(inflight.current)
    try {
      const feedback = await check.mutateAsync({ question_id: q.id, ...draft })
      const mine = feedback.attempt.answers.find((a) => a.question_id === q.id)
      if (mine) setGraded((prev) => ({ ...prev, [q.id]: mine }))
      setRevealed((prev) => ({ ...prev, [q.id]: feedback.question }))
      if (feedback.attempt.submitted_at) setOver(true)
    } catch {
      locked.current.delete(q.id) // shown through check.isError; the answer can be changed
    }
  }

  const allChecked = list.length > 0 && checkedCount === list.length
  const nextOpen = list.findIndex((x, i) => i > index && !graded[x.id])
  const anyOpen = nextOpen >= 0 ? nextOpen : firstOpen
  // A reported answer costs no life, as on the server (EXM-17)
  const lives =
    LIVES -
    list.filter((x) => graded[x.id] && graded[x.id].credit === 0 && !graded[x.id].reported).length
  let streak = 0
  for (const x of list) {
    if (!graded[x.id]) break
    streak = graded[x.id].credit === 1 ? streak + 1 : 0
  }
  const unanswered = list.filter((x) => !drafts[x.id]?.answer?.trim()).length
  const done = instant && (over || allChecked)

  function go(step: number) {
    if (survival) return // one way only
    setIndex((i) => Math.min(Math.max(i + step, 0), list.length - 1))
  }

  /** The one thing Enter and the main button do: check, move on, or open the results. */
  function primary() {
    if (!instant) return go(1)
    if (!result) return void checkCurrent()
    if (done) return void finish()
    if (anyOpen >= 0) setIndex(anyOpen)
  }

  function pick(position: number) {
    if (!q || result || !isChoice(q)) return
    const values = q.type === 'true_false' ? ['true', 'false'] : q.options
    const value = values[position]
    if (value !== undefined && !hiddenFor(q.id).includes(value)) record(q.id, { answer: value }, 0)
  }

  // Keyboard: 1-4 pick, Enter check / next, arrows move, F flag. Never while typing an answer.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey || confirm || reporting) return
      const target = e.target as HTMLElement
      const radio = target instanceof HTMLInputElement && target.type === 'radio'
      const typing =
        target instanceof HTMLTextAreaElement || (target instanceof HTMLInputElement && !radio)
      if (typing) {
        if (e.key === 'Enter' && target instanceof HTMLInputElement && instant) {
          e.preventDefault()
          primary()
        }
        return
      }
      if (target instanceof HTMLButtonElement && (e.key === 'Enter' || e.key === ' ')) return
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        if (survival) return
        e.preventDefault() // also on a radio: up/down still move between options
        go(e.key === 'ArrowRight' ? 1 : -1)
      } else if (e.key === 'Enter') {
        e.preventDefault()
        primary()
      } else if (e.key.toLowerCase() === 'f' && q && !result && !survival) {
        record(q.id, { flagged: !draft.flagged }, 0)
      } else if (/^[1-4]$/.test(e.key)) {
        pick(Number(e.key) - 1)
      } else if (/^[a-d]$/i.test(e.key) && q?.type === 'multiple_choice') {
        pick(e.key.toLowerCase().charCodeAt(0) - 97)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  function onTouchEnd(e: TouchEvent) {
    const start = touch.current
    touch.current = null
    if (!start) return
    const dx = e.changedTouches[0].clientX - start.x
    const dy = e.changedTouches[0].clientY - start.y
    if (Math.abs(dx) > SWIPE_PX && Math.abs(dx) > 2 * Math.abs(dy)) go(dx < 0 ? 1 : -1)
  }

  if (questions.isLoading || !attempt) return <Loading />
  if (questions.isError) return <ErrorState message={errorText(t, questions.error)} />

  const progress = instant ? checkedCount : list.length - unanswered
  const primaryLabel = !result
    ? t('exams.check')
    : done
      ? t('exams.seeResult')
      : t('exams.nextQuestion')

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{exam?.title}</h1>
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="accent">{t(`exams.modes.${mode}`)}</Chip>
            <span className="text-sm text-muted tabular-nums">
              {t('exams.progressOf', { n: Math.min(index + 1, list.length), total: list.length })}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {survival && (
            <div className="flex items-center gap-3">
              <span className="text-sm text-muted tabular-nums">
                {t('exams.streak', { count: streak })}
              </span>
              <span className="flex items-center gap-2 text-sm tabular-nums">
                <span>{t('exams.lives', { count: Math.max(lives, 0), total: LIVES })}</span>
                <span aria-hidden className="flex gap-1">
                  {Array.from({ length: LIVES }, (_, i) => (
                    <span
                      key={i}
                      className={`h-2 w-5 rounded-full ${i < lives ? 'bg-accent' : 'bg-surface-3'}`}
                    />
                  ))}
                </span>
              </span>
            </div>
          )}
          {left !== null && (
            <span
              role="timer"
              className={`rounded-md px-3 py-1 font-semibold tabular-nums ${
                left < 60_000
                  ? 'bg-danger-soft text-danger'
                  : left < 300_000
                    ? 'bg-warn-soft text-warn'
                    : 'bg-surface-2'
              }`}
            >
              {String(Math.floor(left / 60_000)).padStart(2, '0')}:
              {String(Math.floor((left % 60_000) / 1000)).padStart(2, '0')}
            </span>
          )}
          <Button
            variant="ghost"
            onClick={() => void saveAndExit()}
            disabled={submit.isPending}
            title={mode === 'exam' && left !== null ? t('exams.exitTimed') : undefined}
          >
            {t('exams.saveExit')}
          </Button>
          {!survival && (
            <Button
              variant={instant ? 'secondary' : 'primary'}
              onClick={() => {
                const open = instant ? list.length - checkedCount : unanswered
                if (open) setConfirm(true)
                else void finish()
              }}
              disabled={submit.isPending}
            >
              {instant ? t('exams.finish') : t('exams.submit')}
            </Button>
          )}
        </div>
      </header>
      {left !== null && (
        <p aria-live={left < 60_000 ? 'assertive' : 'polite'} className="sr-only">
          {left < 60_000 ? t('exams.timeLeft1') : left < 300_000 ? t('exams.timeLeft5') : ''}
        </p>
      )}

      <div
        role="progressbar"
        aria-label={t('exams.navigator')}
        aria-valuenow={progress}
        aria-valuemin={0}
        aria-valuemax={list.length}
        className="h-1 overflow-hidden rounded-full bg-surface-2"
      >
        <div
          className="h-full rounded-full bg-accent"
          style={{ width: `${list.length ? (progress / list.length) * 100 : 0}%` }}
        />
      </div>

      {!survival && (
        <nav aria-label={t('exams.navigator')} className="flex flex-wrap gap-1.5">
          {list.map((x, i) => {
            const a = drafts[x.id]
            const g = graded[x.id]
            const state = g
              ? g.reported
                ? 'reported'
                : g.credit === 1
                  ? 'right'
                  : g.credit > 0
                    ? 'partial'
                    : 'wrong'
              : a?.answer?.trim()
                ? 'answered'
                : null
            const tone =
              i === index
                ? 'bg-accent text-accent-ink'
                : state === 'right'
                  ? 'bg-ok-soft text-ok'
                  : state === 'wrong'
                    ? 'bg-danger-soft text-danger'
                    : state === 'partial'
                      ? 'bg-warn-soft text-warn'
                      : state === 'answered'
                        ? 'bg-accent-soft'
                        : 'bg-surface-2 hover:bg-surface-3'
            return (
              <button
                key={x.id}
                type="button"
                aria-current={i === index ? 'step' : undefined}
                aria-label={[
                  t('exams.goTo', { n: i + 1 }),
                  state && t(`exams.navState.${state}`),
                  a?.flagged && t('exams.flag'),
                ]
                  .filter(Boolean)
                  .join(', ')}
                onClick={() => setIndex(i)}
                className={`pressable relative grid size-9 place-items-center rounded-md text-sm tabular-nums ${tone}`}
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
      )}

      {q && (
        <article
          className="flex flex-col gap-4"
          onTouchStart={(e) => {
            touch.current = { x: e.touches[0].clientX, y: e.touches[0].clientY }
          }}
          onTouchEnd={onTouchEnd}
        >
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-lg font-medium">
              <span className="text-muted tabular-nums">{index + 1}. </span>
              {q.text}
            </h2>
            {!result && !survival && (
              <button
                type="button"
                aria-pressed={draft.flagged}
                onClick={() => record(q.id, { flagged: !draft.flagged }, 0)}
                className={`pressable inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-3 text-sm ${
                  draft.flagged ? 'bg-warn-soft text-warn' : 'text-muted hover:bg-surface-2'
                }`}
              >
                <Flag size={14} strokeWidth={1.5} aria-hidden />
                {t('exams.flag')}
              </button>
            )}
          </div>
          <QuestionInput
            question={q}
            value={draft.answer}
            disabled={Boolean(result) || check.isPending}
            reveal={result && full && !result.reported ? full.correct_answer : null}
            hints
            hidden={hiddenFor(q.id)}
            attemptId={attemptId}
            onChange={(value) => record(q.id, { answer: value }, isChoice(q) ? 0 : 600)}
          />
          {instant && q.type === 'multiple_choice' && !result && hiddenFor(q.id).length === 0 && (
            <button
              type="button"
              disabled={fiftyLeft === 0 || fifty.isPending}
              title={fiftyLeft === 0 ? t('shop.fiftyNone') : undefined}
              onClick={async () => {
                try {
                  const hint = await fifty.mutateAsync(q.id)
                  setCut((prev) => ({ ...prev, [q.id]: hint.hidden }))
                  // A greyed-out option the student had picked is no longer an answer
                  if (hint.hidden.includes(draft.answer)) record(q.id, { answer: '' }, 0)
                } catch {
                  // shown through fifty.isError
                }
              }}
              className="pressable inline-flex h-8 items-center gap-1.5 self-start rounded-full bg-sun-soft px-3 text-sm font-semibold text-sun-ink disabled:opacity-50"
            >
              <Split size={14} strokeWidth={2} aria-hidden />
              {t('shop.fiftyUse', { count: fiftyLeft })}
            </button>
          )}
          {fifty.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, fifty.error)}
            </p>
          )}

          {!result && (
            <div
              role="group"
              aria-label={t('exams.sureLabel')}
              className="flex flex-wrap items-center gap-2"
            >
              <span className="text-sm text-muted">{t('exams.sureLabel')}</span>
              {([true, false] as const).map((value) => (
                <button
                  key={String(value)}
                  type="button"
                  aria-pressed={draft.sure === value}
                  onClick={() => record(q.id, { sure: draft.sure === value ? null : value }, 0)}
                  className={`pressable h-8 rounded-md px-3 text-sm ${
                    draft.sure === value
                      ? 'bg-accent-soft font-medium text-accent'
                      : 'bg-surface-2 hover:bg-surface-3'
                  }`}
                >
                  {value ? t('exams.sure') : t('exams.guess')}
                </button>
              ))}
            </div>
          )}

          {result && full && (
            <AnswerFeedback
              question={full}
              answer={result}
              current={current[full.id]}
              newTab
              onReport={() => setReporting(full)}
            />
          )}
          {survival && over && (
            <p role="status" className="font-medium">
              {lives <= 0 ? t('exams.survivalOver') : t('exams.survivalDone')}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2">
            {!survival && (
              <Button variant="ghost" disabled={index === 0} onClick={() => go(-1)}>
                {t('exams.previous')}
              </Button>
            )}
            {instant ? (
              <Button
                onClick={primary}
                disabled={check.isPending || submit.isPending || (!result && !draft.answer.trim())}
              >
                {primaryLabel}
              </Button>
            ) : (
              <Button
                variant="secondary"
                disabled={index === list.length - 1}
                onClick={() => go(1)}
              >
                {t('exams.next')}
              </Button>
            )}
          </div>
          <p className="hidden text-sm text-muted md:block">{t(`exams.shortcuts.${mode}`)}</p>
        </article>
      )}
      {[save, check, submit].map(
        (call, i) =>
          call.isError && (
            <p key={i} role="alert" className="text-sm text-danger">
              {errorText(t, call.error)}
            </p>
          ),
      )}

      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={instant ? t('exams.confirmFinishTitle') : t('exams.confirmTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirm(false)}>
              {t('exams.keepGoing')}
            </Button>
            <Button onClick={() => void finish()} disabled={submit.isPending}>
              {instant ? t('exams.finish') : t('exams.submit')}
            </Button>
          </>
        }
      >
        <p>
          {instant
            ? t('exams.confirmPractice', { count: list.length - checkedCount })
            : t('exams.confirmBody', { count: unanswered })}
        </p>
      </Dialog>
      <ReportDialog
        question={reporting}
        attemptId={attemptId}
        mine={reporting ? (drafts[reporting.id]?.answer ?? '') : ''}
        newTab
        onClose={() => setReporting(null)}
        onChanged={(now) => {
          // The reported answer no longer counts: show that on its feedback at once, with the
          // answer the question has after the student's decision
          setGraded((prev) =>
            prev[now.id] ? { ...prev, [now.id]: { ...prev[now.id], reported: true } } : prev,
          )
          if (now.correct_answer !== null) {
            const answer = now.correct_answer
            setCurrent((prev) => ({ ...prev, [now.id]: answer }))
          }
        }}
      />
    </section>
  )
}
