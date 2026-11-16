import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import {
  useAttempts,
  useDeleteExam,
  useDuplicateExam,
  useExams,
  useStartAttempt,
  type Exam,
} from '../../api/hooks/exams'
import { useTopicMastery } from '../../api/hooks/progress'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { dateTime, useTimeFormat } from '../../lib/dates'
import { ExamForm } from './ExamForm'

/** Exams: saved tests, create, take, history, weak topics (EXM-01..12, LIB-10). */
export default function ExamsPage() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const navigate = useNavigate()
  const exams = useExams()
  const attempts = useAttempts()
  const topics = useTopicMastery()
  const start = useStartAttempt()
  const duplicate = useDuplicateExam()
  const remove = useDeleteExam()
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState<Exam | null>(null)
  const weak = (topics.data ?? []).filter((x) => x.accuracy !== null && x.accuracy < 0.6)

  async function take(exam: Exam) {
    const attempt = await start.mutateAsync(exam.id)
    navigate(`/exams/take/${attempt.id}`)
  }

  function scores(examId: number) {
    return (attempts.data ?? [])
      .filter((a) => a.exam_id === examId && a.score !== null)
      .map((a) => a.score as number)
  }

  return (
    <section className="flex flex-col gap-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{t('pages.exams')}</h1>
        <Button onClick={() => setCreating(true)}>
          <Plus size={16} strokeWidth={1.5} aria-hidden />
          {t('exams.new')}
        </Button>
      </header>

      {weak.length > 0 && (
        <section
          aria-labelledby="weak-h"
          className="flex flex-col gap-2 rounded-md bg-warn-soft p-4"
        >
          <h2 id="weak-h" className="font-medium text-warn">
            {t('exams.weakTopics')}
          </h2>
          <div className="flex flex-wrap gap-2">
            {weak.map((w) => (
              <Chip key={w.topic} tone="warn">
                {w.topic} · {Math.round((w.accuracy ?? 0) * 100)}%
              </Chip>
            ))}
          </div>
        </section>
      )}

      <section aria-labelledby="saved-h" className="flex flex-col gap-3">
        <h2 id="saved-h" className="text-lg font-semibold">
          {t('exams.saved')}
        </h2>
        {exams.isLoading && <Loading />}
        {exams.isError && <ErrorState onRetry={() => void exams.refetch()} />}
        {exams.data?.length === 0 && (
          <EmptyState
            title={t('exams.emptyTitle')}
            body={t('exams.emptyBody')}
            action={<Button onClick={() => setCreating(true)}>{t('exams.new')}</Button>}
          />
        )}
        <ul className="flex flex-col gap-2">
          {exams.data?.map((exam) => {
            const s = scores(exam.id)
            return (
              <li
                key={exam.id}
                className="flex flex-wrap items-center gap-3 rounded-md bg-surface-2 px-4 py-3"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{exam.title}</p>
                  <p className="text-sm text-muted tabular-nums">
                    {t('exams.meta', { count: exam.settings.num_questions })} ·{' '}
                    {dateTime(exam.created_at, i18n.language, timeFormat)}
                    {s.length > 0 && ` · ${t('exams.lastScore', { score: s[0] })}`}
                  </p>
                </div>
                <Chip tone={exam.status === 'ready' ? 'ok' : 'neutral'}>
                  {t(`exams.status.${exam.status}`)}
                </Chip>
                <Link
                  to={`/exams/${exam.id}`}
                  className="pressable rounded-md px-3 py-1.5 text-sm hover:bg-surface-3"
                >
                  {t('exams.review')}
                </Link>
                <Button
                  variant="secondary"
                  className="h-8"
                  onClick={() => void take(exam)}
                  disabled={start.isPending}
                >
                  {t('exams.take')}
                </Button>
                <Button variant="ghost" className="h-8" onClick={() => duplicate.mutate(exam.id)}>
                  {t('exams.duplicate')}
                </Button>
                <Button
                  variant="ghost"
                  className="h-8 text-danger"
                  onClick={() => setDeleting(exam)}
                >
                  {t('library.delete')}
                </Button>
              </li>
            )
          })}
        </ul>
      </section>

      <section aria-labelledby="history-h" className="flex flex-col gap-3">
        <h2 id="history-h" className="text-lg font-semibold">
          {t('exams.history')}
        </h2>
        {(attempts.data ?? []).length === 0 ? (
          <p className="text-muted">{t('exams.noAttempts')}</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {attempts.data?.map((a) => {
              const exam = exams.data?.find((e) => e.id === a.exam_id)
              return (
                <li key={a.id}>
                  <Link
                    to={a.submitted_at ? `/exams/result/${a.id}` : `/exams/take/${a.id}`}
                    className="pressable flex items-center gap-3 rounded-md px-3 py-2 hover:bg-surface-2"
                  >
                    <span className="min-w-0 flex-1 truncate">
                      {exam?.title ?? `#${a.exam_id}`}
                    </span>
                    <span className="text-sm text-muted">
                      {dateTime(a.started_at, i18n.language, timeFormat)}
                    </span>
                    {a.submitted_at ? (
                      <span className="w-14 text-right font-medium tabular-nums">{a.score}%</span>
                    ) : (
                      <Chip tone="accent">{t('exams.resume')}</Chip>
                    )}
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <Dialog open={creating} onClose={() => setCreating(false)} title={t('exams.new')} wide>
        <ExamForm onCreated={(exam) => navigate(`/exams/${exam.id}`)} />
      </Dialog>
      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('exams.deleteTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={async () => {
                if (deleting) await remove.mutateAsync(deleting.id)
                setDeleting(null)
              }}
            >
              {t('library.delete')}
            </Button>
          </>
        }
      >
        <p>{t('exams.deleteBody', { title: deleting?.title ?? '' })}</p>
      </Dialog>
    </section>
  )
}
