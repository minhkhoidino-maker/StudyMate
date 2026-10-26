import { FileText } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { api, type Model } from '../../api/client'
import { useAttemptResult, useRetryWrong, useStartAttempt } from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Chip } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'

/** Source chip for a question's passage; "source deleted" when it is gone (EXM-10, LIB-07). */
function SourceChip({ chunkId }: { chunkId: number | null }) {
  const { t } = useTranslation()
  const source = useQuery({
    queryKey: ['chunk', chunkId],
    queryFn: () => api<Model<'Source'>>(`/chunks/${chunkId}`),
    enabled: chunkId !== null,
    retry: false,
  })
  if (chunkId === null || source.isError) return <Chip>{t('exams.sourceDeleted')}</Chip>
  if (!source.data) return null
  const s = source.data
  return (
    <Link
      to={`/library?file=${s.file_id}&page=${s.page}&hl=${encodeURIComponent(s.snippet.slice(0, 160))}`}
      className="pressable inline-flex items-center gap-1.5 rounded-full bg-surface px-3 py-1 text-sm hover:bg-surface-3"
    >
      <FileText size={14} strokeWidth={1.5} aria-hidden />
      {s.file_name}, {t('chat.page', { page: s.page })}
    </Link>
  )
}

/** Score, per-topic results, review of every answer, retry wrong answers (EXM-08..11). */
export default function ExamResultPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const attemptId = Number(useParams().attemptId)
  const result = useAttemptResult(attemptId)
  const retry = useRetryWrong()
  const start = useStartAttempt()

  if (result.isLoading) return <Loading />
  if (result.isError) return <ErrorState message={result.error.message} />
  const r = result.data!
  const byId = new Map(r.attempt.answers.map((a) => [a.question_id, a]))
  const wrong = r.attempt.answers.filter((a) => a.credit < 1).length
  const minutes = Math.floor(r.time_taken_s / 60)

  async function retryWrong() {
    const exam = await retry.mutateAsync(attemptId)
    const attempt = await start.mutateAsync(exam.id)
    navigate(`/exams/take/${attempt.id}`)
  }

  return (
    <section className="flex flex-col gap-8">
      <header className="flex flex-col gap-1">
        <Link to="/exams" className="text-sm text-muted hover:text-ink">
          ← {t('pages.exams')}
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight">{t('exams.resultTitle')}</h1>
      </header>

      <div className="flex flex-wrap items-end gap-8">
        <div>
          <p className="text-5xl font-semibold tabular-nums">{r.attempt.score}%</p>
          <p className="text-muted tabular-nums">
            {t('exams.timeTaken', { minutes, seconds: r.time_taken_s % 60 })}
          </p>
        </div>
        {r.previous_scores.length > 0 && (
          <p className="text-muted tabular-nums">
            {t('exams.previousScores')}: {r.previous_scores.map((s) => `${s}%`).join(' → ')}
          </p>
        )}
        {wrong > 0 && (
          <Button className="ml-auto" onClick={() => void retryWrong()} disabled={retry.isPending}>
            {t('exams.retryWrong', { count: wrong })}
          </Button>
        )}
      </div>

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

      <section aria-labelledby="review-h" className="flex flex-col gap-3">
        <h2 id="review-h" className="text-lg font-semibold">
          {t('exams.reviewAnswers')}
        </h2>
        <ol className="flex flex-col gap-3">
          {r.questions.map((q, i) => {
            const a = byId.get(q.id)
            const tone = !a || a.credit === 0 ? 'danger' : a.credit < 1 ? 'warn' : 'ok'
            return (
              <li key={q.id} className="flex flex-col gap-2 rounded-md bg-surface-2 p-4">
                <div className="flex items-start justify-between gap-3">
                  <p className="font-medium">
                    <span className="text-muted tabular-nums">{i + 1}. </span>
                    {q.text}
                  </p>
                  <Chip tone={tone}>{t('exams.credit', { credit: a?.credit ?? 0 })}</Chip>
                </div>
                <p className="text-sm">
                  <span className="text-muted">{t('exams.yourAnswer')}: </span>
                  {a?.answer?.trim() ? (
                    a.answer
                  ) : (
                    <em className="text-muted">{t('exams.noAnswer')}</em>
                  )}
                </p>
                <p className="text-sm">
                  <span className="text-muted">{t('exams.correct')}: </span>
                  {q.type === 'true_false'
                    ? t(`exams.${q.correct_answer}`)
                    : q.correct_answer.split('|')[0]}
                </p>
                {q.explanation && <p className="text-sm text-muted">{q.explanation}</p>}
                {a?.grade_reason && (
                  <p className="text-sm">
                    {a.grade_reason}
                    {a.grade_confidence != null && a.grade_confidence < 0.6 && (
                      <span className="ml-2 font-medium text-warn">{t('exams.checkYourself')}</span>
                    )}
                  </p>
                )}
                <div>
                  <SourceChip chunkId={q.source_chunk_id} />
                </div>
              </li>
            )
          })}
        </ol>
      </section>
    </section>
  )
}
