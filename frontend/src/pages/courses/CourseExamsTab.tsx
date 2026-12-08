import { ArrowRight, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import {
  useDeleteExam,
  useStartAttempt,
  type Attempt,
  type AttemptMode,
  type Exam,
} from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { EmptyState, ErrorState } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { dateTime, useTimeFormat } from '../../lib/dates'
import { usePracticeMode } from '../../lib/practiceMode'

const MODES = ['practice', 'exam'] as const
const ON_CARD = 'h-8! bg-surface! hover:bg-surface-3!'

function scoreTone(score: number | null): string {
  if (score === null) return 'text-muted'
  if (score >= 80) return 'font-semibold text-ok'
  if (score >= 50) return 'font-semibold text-warn'
  return 'font-semibold text-danger'
}

/** Full exams and attempt history tab for a single course (EXM-12, LIB-10). */
export function CourseExamsTab({
  exams,
  attempts,
  onCreate,
}: {
  exams: Exam[]
  attempts: Attempt[]
  onCreate: () => void
}) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const navigate = useNavigate()
  const start = useStartAttempt()
  const remove = useDeleteExam()
  const { practiceMode } = usePracticeMode()
  const [starting, setStarting] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<Exam | null>(null)

  const examIds = new Set(exams.map((e) => e.id))
  const courseAttempts = attempts.filter((a) => examIds.has(a.exam_id))
  const unfinished = courseAttempts.find((a) => !a.submitted_at)
  const submittedAttempts = courseAttempts.filter((a) => Boolean(a.submitted_at))
  const titleOf = (examId: number) => exams.find((e) => e.id === examId)?.title ?? `#${examId}`

  async function take(exam: Exam, mode: AttemptMode) {
    setStarting(`${exam.id}:${mode}`)
    try {
      const attempt = await start.mutateAsync({ examId: exam.id, mode })
      navigate(`/exams/take/${attempt.id}`)
    } catch {
      // Displayed via start.isError below.
    } finally {
      setStarting(null)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {t('courses.detail.exams.count', { count: exams.length })}
        </p>
        <Button type="button" onClick={onCreate}>
          <Plus size={16} strokeWidth={1.75} aria-hidden />
          <span>{t('exams.new')}</span>
        </Button>
      </div>

      {start.isError && <ErrorState message={errorText(t, start.error)} />}

      {unfinished && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-warn-soft px-4 py-3 text-sm">
          <span className="min-w-0 truncate text-ink">
            {t('courses.detail.exams.inProgress', { title: titleOf(unfinished.exam_id) })}
          </span>
          <Link
            to={`/exams/take/${unfinished.id}`}
            className="shrink-0 font-medium text-warn hover:underline"
          >
            {t('exams.resume')} →
          </Link>
        </div>
      )}

      {exams.length === 0 ? (
        <EmptyState
          title={t('courses.detail.exams.emptyTitle')}
          body={t('courses.detail.exams.emptyBody')}
          action={
            <Button type="button" onClick={onCreate}>
              <Plus size={16} strokeWidth={1.75} aria-hidden />
              <span>{t('exams.new')}</span>
            </Button>
          }
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {exams.map((exam) => {
            const examAttempts = submittedAttempts.filter((a) => a.exam_id === exam.id)
            const last = examAttempts.find((a) => typeof a.score === 'number')
            const score = last && typeof last.score === 'number' ? last.score : null
            const locked = exam.verified_count === 0
            return (
              <li key={exam.id} className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <Link
                      to={`/exams/${exam.id}`}
                      className="font-medium text-ink underline-offset-4 hover:text-accent hover:underline"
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
                      {score !== null && (
                        <>
                          {' · '}
                          <span className={scoreTone(score)}>
                            {t('exams.lastScore', { score })}
                          </span>
                        </>
                      )}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {MODES.map((mode) => (
                    <Button
                      key={mode}
                      type="button"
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
                  <span className="ml-auto flex flex-wrap items-center gap-1">
                    <Link
                      to={`/exams/${exam.id}`}
                      className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm font-medium text-ink hover:bg-surface-3"
                    >
                      {t('exams.review')}
                    </Link>
                    <button
                      type="button"
                      onClick={() => setDeleting(exam)}
                      className="pressable inline-flex h-8 items-center rounded-md px-3 text-sm font-medium text-danger hover:bg-surface-3"
                    >
                      {t('library.delete')}
                    </button>
                  </span>
                </div>
                {locked && exam.question_count > 0 && (
                  <p className="text-sm text-muted">{t('exams.realExamLocked')}</p>
                )}
              </li>
            )
          })}
        </ul>
      )}

      <section aria-labelledby="course-exam-history-h" className="flex flex-col gap-3">
        <h2 id="course-exam-history-h" className="text-base font-semibold text-ink">
          {t('exams.history')}
        </h2>
        {submittedAttempts.length === 0 ? (
          <p className="text-sm text-muted">{t('exams.noAttempts')}</p>
        ) : (
          <ul className="divide-y divide-line overflow-hidden rounded-md bg-surface-2">
            {submittedAttempts.map((a) => {
              const score = typeof a.score === 'number' ? a.score : null
              return (
                <li key={a.id}>
                  <Link
                    to={`/exams/result/${a.id}`}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 transition-colors duration-(--dur-fast) hover:bg-surface-3"
                  >
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink">
                      {titleOf(a.exam_id)}
                    </span>
                    <span className="text-xs text-muted">{t(`exams.modes.${a.mode}`)}</span>
                    <span className="text-xs text-muted tabular-nums">
                      {dateTime(a.submitted_at ?? a.started_at, i18n.language, timeFormat)}
                    </span>
                    <span className={`w-12 text-right text-sm tabular-nums ${scoreTone(score)}`}>
                      {score !== null ? `${score}%` : '—'}
                    </span>
                    <ArrowRight size={14} strokeWidth={1.5} aria-hidden className="text-muted" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('exams.deleteTitle')}
        footer={
          <>
            <Button type="button" variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              type="button"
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
    </div>
  )
}
