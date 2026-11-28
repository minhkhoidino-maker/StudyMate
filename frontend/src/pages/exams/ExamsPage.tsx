import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../../api/client'
import {
  useAttempts,
  useDeleteExam,
  useExams,
  useStartAttempt,
  useWeakTopicExam,
  type AttemptMode,
  type Exam,
} from '../../api/hooks/exams'
import { useTopicMastery } from '../../api/hooks/progress'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { dateTime, useTimeFormat } from '../../lib/dates'
import { ExamForm } from './ExamForm'
import { usePracticeMode } from '../../lib/practiceMode'
import { StopToggle } from './StopToggle'
import { errorText } from '../../lib/apiError'

const WEAK_BELOW = 0.7 // same line as the weak-topic exam (EXM-20)
const MODES = ['practice', 'exam'] as const
// A quiet button that still reads as a button on a surface-2 card
const ON_CARD = 'h-8 bg-surface! hover:bg-surface-3!'

/**
 * Exams: saved tests, create, practise, real exam, three lives, weak topics, history
 * (EXM-01..12, EXM-16, EXM-18, EXM-20, EXM-23, LIB-10).
 */
export default function ExamsPage() {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const navigate = useNavigate()
  const exams = useExams()
  const attempts = useAttempts()
  const topics = useTopicMastery()
  const start = useStartAttempt()
  const weakExam = useWeakTopicExam()
  const remove = useDeleteExam()
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState<Exam | null>(null)
  const [starting, setStarting] = useState<string | null>(null)
  const { stopAt3, setStopAt3, practiceMode } = usePracticeMode()
  const weak = (topics.data ?? []).filter((x) => x.accuracy !== null && x.accuracy < WEAK_BELOW)
  const title = (examId: number) => exams.data?.find((e) => e.id === examId)?.title ?? `#${examId}`
  const unfinished = (attempts.data ?? []).find((a) => !a.submitted_at)

  async function take(exam: Exam, mode: AttemptMode) {
    setStarting(`${exam.id}:${mode}`)
    try {
      const attempt = await start.mutateAsync({ examId: exam.id, mode })
      navigate(`/exams/take/${attempt.id}`)
    } catch {
      // shown through start.isError
    } finally {
      setStarting(null)
    }
  }

  async function practiseWeak() {
    try {
      const exam = await weakExam.mutateAsync({
        title: t('exams.weakTitle'),
        course_id: null,
        num_questions: 10,
      })
      const attempt = await start.mutateAsync({ examId: exam.id, mode: 'practice' })
      navigate(`/exams/take/${attempt.id}`)
    } catch {
      // shown through weakExam.isError / start.isError
    }
  }

  function lastScore(examId: number) {
    return (attempts.data ?? []).find((a) => a.exam_id === examId && a.score != null)?.score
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

      {unfinished && (
        <section
          aria-labelledby="resume-h"
          className="flex flex-wrap items-center gap-3 rounded-md bg-accent-soft p-4"
        >
          <div className="min-w-0 flex-1">
            <h2 id="resume-h" className="text-sm font-medium text-accent">
              {t('exams.resumeTitle')}
            </h2>
            <p className="truncate font-medium">
              {title(unfinished.exam_id)} · {t(`exams.modes.${unfinished.mode}`)}
            </p>
          </div>
          <Link
            to={`/exams/take/${unfinished.id}`}
            className="pressable inline-flex h-10 items-center rounded-md bg-surface px-4 text-sm font-medium hover:bg-surface-3"
          >
            {t('exams.resume')}
          </Link>
        </section>
      )}

      {weak.length > 0 && (
        <section
          aria-labelledby="weak-h"
          className="flex flex-col gap-3 rounded-md bg-warn-soft p-4"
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
          <Button
            variant="secondary"
            className="self-start"
            onClick={() => void practiseWeak()}
            disabled={weakExam.isPending || start.isPending}
          >
            {t('exams.weakBuild')}
          </Button>
          {weakExam.isError && (
            <p role="alert" className="text-sm">
              {weakExam.error instanceof ApiError && weakExam.error.code === 'NO_WEAK_TOPICS'
                ? t('exams.weakNone')
                : errorText(t, weakExam.error)}
            </p>
          )}
        </section>
      )}

      <section aria-labelledby="saved-h" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="saved-h" className="text-lg font-semibold">
            {t('exams.saved')}
          </h2>
          <StopToggle value={stopAt3} onChange={setStopAt3} />
        </div>
        {exams.isLoading && <Loading />}
        {exams.isError && <ErrorState onRetry={() => void exams.refetch()} />}
        {start.isError && <ErrorState message={errorText(t, start.error)} />}
        {exams.data?.length === 0 && (
          <EmptyState
            title={t('exams.emptyTitle')}
            body={t('exams.emptyBody')}
            action={<Button onClick={() => setCreating(true)}>{t('exams.new')}</Button>}
          />
        )}
        <ul className="flex flex-col gap-2">
          {exams.data?.map((exam) => {
            const score = lastScore(exam.id)
            const locked = exam.verified_count === 0
            return (
              <li key={exam.id} className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <Link
                      to={`/exams/${exam.id}`}
                      className="font-medium underline-offset-4 hover:underline"
                    >
                      {exam.title}
                    </Link>
                    <p className="text-sm text-muted tabular-nums">
                      {t('exams.meta', { count: exam.question_count })} ·{' '}
                      {t('exams.verifiedOf', {
                        verified: exam.verified_count,
                        total: exam.question_count,
                      })}{' '}
                      · {dateTime(exam.created_at, i18n.language, timeFormat)}
                      {score != null && ` · ${t('exams.lastScore', { score })}`}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {MODES.map((mode) => (
                    <Button
                      key={mode}
                      variant="secondary"
                      className={ON_CARD}
                      onClick={() => void take(exam, mode === 'practice' ? practiceMode : mode)}
                      disabled={
                        start.isPending || exam.question_count === 0 || (mode === 'exam' && locked)
                      }
                    >
                      {starting === `${exam.id}:exam` && mode === 'exam'
                        ? t('exams.preparing')
                        : t(`exams.modes.${mode}`)}
                    </Button>
                  ))}
                  <span className="ml-auto flex flex-wrap gap-1">
                    <Link
                      to={`/exams/${exam.id}`}
                      className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm hover:bg-surface-3"
                    >
                      {t('exams.review')}
                    </Link>
                    <Button
                      variant="ghost"
                      className="h-8 text-danger! hover:bg-surface-3!"
                      onClick={() => setDeleting(exam)}
                    >
                      {t('library.delete')}
                    </Button>
                  </span>
                </div>
                {locked && exam.question_count > 0 && (
                  <p className="text-sm text-muted">{t('exams.realExamLocked')}</p>
                )}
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
            {attempts.data?.map((a) => (
              <li key={a.id}>
                <Link
                  to={a.submitted_at ? `/exams/result/${a.id}` : `/exams/take/${a.id}`}
                  className="pressable flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-3 py-2 hover:bg-surface-2"
                >
                  <span className="min-w-0 flex-1 truncate">{title(a.exam_id)}</span>
                  <span className="text-sm text-muted">{t(`exams.modes.${a.mode}`)}</span>
                  <span className="text-sm text-muted tabular-nums">
                    {dateTime(a.started_at, i18n.language, timeFormat)}
                  </span>
                  {a.submitted_at ? (
                    <span className="w-14 text-right font-medium tabular-nums">{a.score}%</span>
                  ) : (
                    <Chip tone="accent">{t('exams.resume')}</Chip>
                  )}
                </Link>
              </li>
            ))}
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
