import { ArrowRight, Plus } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Attempt, Exam } from '../../api/hooks/exams'
import { Button } from '../../components/ui/Button'

function scoreTone(score: number | null): string {
  if (score === null) return 'text-muted'
  if (score >= 80) return 'font-semibold text-ok'
  if (score >= 50) return 'font-semibold text-warn'
  return 'font-semibold text-danger'
}

/** Overview summary card for a course's practice exams (EXM-12, SET-01). */
export function CourseExamsCard({
  exams,
  attempts,
  onViewAll,
  onCreate,
}: {
  exams: Exam[]
  attempts: Attempt[]
  onViewAll: () => void
  onCreate: () => void
}) {
  const { t } = useTranslation()
  const examIds = new Set(exams.map((e) => e.id))
  const courseAttempts = attempts.filter((a) => examIds.has(a.exam_id))
  const unfinished = courseAttempts.find((a) => !a.submitted_at)
  const unfinishedTitle = unfinished
    ? (exams.find((e) => e.id === unfinished.exam_id)?.title ?? `#${unfinished.exam_id}`)
    : null

  const recent = exams.slice(0, 4)

  function latestScore(examId: number): number | null {
    const found = courseAttempts.find((a) => a.exam_id === examId && typeof a.score === 'number')
    return found && typeof found.score === 'number' ? found.score : null
  }

  return (
    <section className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">{t('courses.detail.sections.examsTitle')}</h2>
        <button
          type="button"
          onClick={onViewAll}
          className="pressable inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium text-accent hover:bg-surface-3"
        >
          <span>{t('courses.detail.exams.viewAll')}</span>
          <ArrowRight size={13} strokeWidth={1.75} aria-hidden />
        </button>
      </div>

      {unfinished && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-warn-soft px-3 py-2 text-xs">
          <span className="min-w-0 truncate text-ink">
            {t('courses.detail.exams.inProgress', { title: unfinishedTitle })}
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
        <div className="flex flex-wrap items-center justify-between gap-3 py-1">
          <p className="text-sm text-muted">{t('courses.detail.exams.emptyCard')}</p>
          <Button type="button" variant="secondary" className="h-8 gap-1.5 px-3 text-xs" onClick={onCreate}>
            <Plus size={14} strokeWidth={1.75} aria-hidden />
            <span>{t('exams.new')}</span>
          </Button>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {recent.map((exam) => {
            const score = latestScore(exam.id)
            return (
              <li
                key={exam.id}
                className="flex items-center justify-between gap-3 py-2.5 first:pt-0.5 last:pb-0"
              >
                <div className="min-w-0 flex-1">
                  <Link
                    to={`/exams/${exam.id}`}
                    className="block truncate text-sm font-medium text-ink hover:text-accent hover:underline"
                  >
                    {exam.title}
                  </Link>
                  <p className="text-xs text-muted tabular-nums">
                    {t('exams.meta', { count: exam.question_count })} ·{' '}
                    {t('exams.verifiedOf', {
                      verified: exam.verified_count,
                      total: exam.question_count,
                    })}
                  </p>
                </div>
                <span className={`shrink-0 text-xs tabular-nums ${scoreTone(score)}`}>
                  {score !== null ? `${score}%` : t('courses.detail.exams.notAttempted')}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
