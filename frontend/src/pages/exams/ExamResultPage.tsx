import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import {
  useAttemptResult,
  useExam,
  useQuestions,
  useRetryWrong,
  useStartAttempt,
  type AttemptMode,
  type Question,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Chip, Segmented } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { shownAnswer } from '../../lib/exams'
import { AnswerFeedback } from './AnswerFeedback'
import { ReportDialog } from './ReportDialog'
import { RewardCard } from './RewardCard'
import { errorText } from '../../lib/apiError'

type Filter = 'all' | 'wrong' | 'misconception'
const CELLS = ['sure_right', 'sure_wrong', 'guess_right', 'guess_wrong'] as const

/**
 * Results: the summary first (score, what to review, sure-versus-guess), then every answer with
 * its explanation, source sentence, "ask why" and the report button
 * (EXM-08..11, EXM-17, EXM-19, EXM-21..23).
 */
export default function ExamResultPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const attemptId = Number(useParams().attemptId)
  const result = useAttemptResult(attemptId)
  const exam = useExam(result.data?.attempt.exam_id ?? null)
  const live = useQuestions(result.data?.attempt.exam_id ?? null)
  const retry = useRetryWrong()
  const start = useStartAttempt()
  const [params, setParams] = useSearchParams()
  const show = params.get('show')
  const filter: Filter = show === 'wrong' || show === 'misconception' ? show : 'all'
  const setFilter = (next: Filter) =>
    setParams(next === 'all' ? {} : { show: next }, { replace: true })
  const [reporting, setReporting] = useState<Question | null>(null)

  if (result.isLoading) return <Loading />
  if (result.isError) return <ErrorState message={errorText(t, result.error)} />
  const r = result.data!
  const mode = r.attempt.mode
  const byId = new Map(r.attempt.answers.map((a) => [a.question_id, a]))
  const counted = r.attempt.answers.filter((a) => !a.reported)
  const wrong = counted.filter((a) => a.credit < 1).length
  const minutes = Math.floor(r.time_taken_s / 60)
  const marked = CELLS.reduce((sum, cell) => sum + r.certainty[cell], 0)
  const review = r.topic_scores
    .filter((ts) => ts.total > 0 && ts.correct < ts.total)
    .sort((a, b) => a.correct / a.total - b.correct / b.total)
    .slice(0, 3)
  const canExam = mode === 'practice' && (exam.data?.verified_count ?? 0) > 0
  const shown = r.questions.filter((q) => {
    const a = byId.get(q.id)
    if (filter === 'wrong') return !a || a.credit < 1
    if (filter === 'misconception') return Boolean(a?.sure) && (a?.credit ?? 0) < 1
    return true
  })

  async function begin(examId: number, next: AttemptMode) {
    try {
      const attempt = await start.mutateAsync({ examId, mode: next })
      navigate(`/exams/take/${attempt.id}`)
    } catch {
      // shown through start.isError
    }
  }

  async function retryWrong() {
    try {
      const copy = await retry.mutateAsync(attemptId)
      await begin(copy.id, 'practice')
    } catch {
      // shown through retry.isError
    }
  }

  // One main action: the real exam after practice, playing again after three lives,
  // otherwise the wrong answers.
  const main = mode === 'survival' ? 'again' : canExam ? 'exam' : wrong > 0 ? 'retry' : null
  const busy = retry.isPending || start.isPending

  return (
    <section className="flex flex-col gap-8">
      <header className="flex flex-col gap-1">
        <Link to="/exams" className="text-sm text-muted hover:text-ink">
          ← {t('pages.exams')}
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">{t('exams.resultTitle')}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="accent">{t(`exams.modes.${mode}`)}</Chip>
          {exam.data && (
            <Link
              to={`/exams/${exam.data.id}`}
              className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
            >
              {exam.data.title}
            </Link>
          )}
        </div>
      </header>

      <RewardCard reward={r.attempt.reward} score={r.attempt.score ?? 0} />

      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        <div>
          <p className="text-4xl font-semibold tabular-nums">{r.attempt.score}%</p>
          <p className="text-muted tabular-nums">
            {t('exams.timeTaken', { minutes, seconds: r.time_taken_s % 60 })}
          </p>
        </div>
        {mode === 'survival' && (
          <div className="tabular-nums">
            <p className="font-medium">
              {t('exams.streakBest', { count: r.best_streak })}
              {r.best_streak > r.record_streak && r.record_streak > 0 && (
                <span className="ml-2 text-ok">{t('exams.newRecord')}</span>
              )}
            </p>
            <p className="text-muted">
              {t('exams.streakRecord', { count: r.record_streak })} ·{' '}
              {t('exams.lives', { count: r.lives_left ?? 0, total: 3 })}
            </p>
          </div>
        )}
        {r.previous_scores.length > 0 && (
          <p className="text-muted tabular-nums">
            {t('exams.previousScores')}: {r.previous_scores.map((s) => `${s}%`).join(' → ')}
          </p>
        )}
        <div className="ml-auto flex flex-wrap gap-2">
          <Link
            to="/exams"
            className="pressable inline-flex h-10 items-center rounded-md px-4 text-sm font-medium hover:bg-surface-2"
          >
            {t('exams.exitToList')}
          </Link>
          {wrong > 0 && main !== 'retry' && (
            <Button variant="secondary" onClick={() => void retryWrong()} disabled={busy}>
              {t('exams.retryWrong', { count: wrong })}
            </Button>
          )}
          {main === 'retry' && (
            <Button onClick={() => void retryWrong()} disabled={busy}>
              {t('exams.retryWrong', { count: wrong })}
            </Button>
          )}
          {main === 'exam' && (
            <Button onClick={() => void begin(r.attempt.exam_id, 'exam')} disabled={busy}>
              {start.isPending ? t('exams.preparing') : t('exams.goRealExam')}
            </Button>
          )}
          {main === 'again' && (
            <Button onClick={() => void begin(r.attempt.exam_id, 'survival')} disabled={busy}>
              {t('exams.playAgain')}
            </Button>
          )}
        </div>
      </div>
      {(start.isError || retry.isError) && (
        <ErrorState message={errorText(t, start.error ?? retry.error)} />
      )}

      {review.length > 0 && (
        <section aria-labelledby="review-topics-h" className="flex flex-col gap-2">
          <h2 id="review-topics-h" className="text-lg font-semibold">
            {t('exams.summaryWeak')}
          </h2>
          <ul className="flex flex-wrap gap-2">
            {review.map((ts) => (
              <li key={ts.topic}>
                <Chip tone="warn">
                  {ts.topic} · {ts.correct}/{ts.total}
                </Chip>
              </li>
            ))}
          </ul>
        </section>
      )}

      {marked > 0 && (
        <section aria-labelledby="certainty-h" className="flex flex-col gap-3">
          <h2 id="certainty-h" className="text-lg font-semibold">
            {t('exams.certaintyTitle')}
          </h2>
          <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            {CELLS.map((cell) => {
              const alarm = cell === 'sure_wrong' && r.certainty[cell] > 0
              return (
                <div
                  key={cell}
                  className={`flex flex-col gap-0.5 rounded-md p-4 ${
                    alarm ? 'bg-danger-soft' : 'bg-surface-2'
                  }`}
                >
                  <dt className="text-sm font-medium">{t(`exams.certainty.${cell}`)}</dt>
                  <dd className="text-2xl font-semibold tabular-nums">{r.certainty[cell]}</dd>
                  <dd className="text-sm text-muted">{t(`exams.certaintyHint.${cell}`)}</dd>
                </div>
              )
            })}
          </dl>
        </section>
      )}

      <section aria-labelledby="topics-h" className="flex flex-col gap-3">
        <h2 id="topics-h" className="text-lg font-semibold">
          {t('exams.byTopic')}
        </h2>
        <ul className="flex flex-col gap-2">
          {r.topic_scores.map((ts) => {
            const pct = ts.total ? Math.round((ts.correct / ts.total) * 100) : 0
            return (
              <li key={ts.topic} className="flex items-center gap-3">
                <span className="w-40 shrink-0 truncate text-sm">{ts.topic}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                  <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
                </div>
                <span className="w-20 text-right text-sm tabular-nums text-muted">
                  {ts.correct}/{ts.total}
                </span>
              </li>
            )
          })}
        </ul>
      </section>

      <section aria-labelledby="review-h" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="review-h" className="text-lg font-semibold">
            {t('exams.reviewAnswers')}
          </h2>
          <Segmented<Filter>
            label={t('exams.filterLabel')}
            value={filter}
            onChange={setFilter}
            options={(['all', 'wrong', 'misconception'] as const)
              .filter((f) => f !== 'misconception' || marked > 0)
              .map((f) => ({ value: f, label: t(`exams.filter.${f}`) }))}
          />
        </div>
        {shown.length === 0 && <p className="text-muted">{t('exams.noneInFilter')}</p>}
        <ol className="flex flex-col gap-6">
          {shown.map((q) => {
            const a = byId.get(q.id)
            return (
              <li key={q.id} className="flex flex-col gap-2">
                <p className="font-medium">
                  <span className="text-muted tabular-nums">{r.questions.indexOf(q) + 1}. </span>
                  {q.text}
                </p>
                <p className="flex flex-wrap items-center gap-2 text-sm">
                  <span>
                    <span className="text-muted">{t('exams.yourAnswer')}: </span>
                    {a?.answer?.trim() ? (
                      shownAnswer(q, a.answer, t)
                    ) : (
                      <em className="text-muted">{t('exams.noAnswer')}</em>
                    )}
                  </span>
                  {a?.sure != null && <Chip>{a.sure ? t('exams.sure') : t('exams.guess')}</Chip>}
                </p>
                {a && (
                  <AnswerFeedback
                    question={q}
                    answer={a}
                    current={live.data?.find((x) => x.id === q.id)?.correct_answer}
                    onReport={() => setReporting(q)}
                  />
                )}
              </li>
            )
          })}
        </ol>
      </section>

      <ReportDialog
        question={reporting}
        attemptId={attemptId}
        mine={reporting ? (byId.get(reporting.id)?.answer ?? '') : ''}
        onClose={() => setReporting(null)}
      />
    </section>
  )
}
