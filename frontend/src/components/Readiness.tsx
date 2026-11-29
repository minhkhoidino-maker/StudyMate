import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { useStartAttempt, useWeakTopicExam } from '../api/hooks/exams'
import { useReadiness, type CourseReadiness } from '../api/hooks/progress'
import { errorText } from '../lib/apiError'

const WEAK_BELOW = 0.7 // same line as the weak-topic exam (EXM-20)

/**
 * Exam readiness per course, from the student's own answers (PRG-05): a percentage, how many of
 * the course's topics were practised, the weakest ones, and one click to practise them (EXM-20).
 * A course without answers shows no number rather than 0 %.
 */
export function Readiness() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data = [] } = useReadiness()
  const weakExam = useWeakTopicExam()
  const start = useStartAttempt()
  const [failed, setFailed] = useState<number | 'none' | null>(null)
  if (data.length === 0) return null
  const key = (row: CourseReadiness) => row.course_id ?? 'none'

  async function practise(row: CourseReadiness) {
    setFailed(null)
    try {
      const exam = await weakExam.mutateAsync({
        title: `${t('exams.weakTitle')}${row.code ? `: ${row.code}` : ''}`,
        course_id: row.course_id,
        num_questions: 10,
      })
      const attempt = await start.mutateAsync({ examId: exam.id, mode: 'practice' })
      navigate(`/exams/take/${attempt.id}`)
    } catch {
      setFailed(key(row))
    }
  }

  const error = weakExam.error ?? start.error
  return (
    <section aria-labelledby="ready-h" className="flex flex-col gap-3">
      <h2 id="ready-h" className="text-lg font-semibold">
        {t('dashboard.readiness')}
      </h2>
      <ul className="flex flex-col gap-2">
        {data.map((row) => {
          const weak = row.weakest.filter((w) => (w.accuracy ?? 1) < WEAK_BELOW)
          return (
            <li key={key(row)} className="flex flex-col gap-2 rounded-md bg-surface-2 p-3">
              <div className="flex items-baseline justify-between gap-2">
                <p className="min-w-0 truncate font-medium">
                  {row.code || t('dashboard.noCourse')}
                </p>
                {row.percent !== null && (
                  <p className="font-semibold tabular-nums">{row.percent}%</p>
                )}
              </div>
              {row.percent !== null ? (
                <div
                  role="progressbar"
                  aria-label={t('dashboard.readiness')}
                  aria-valuenow={row.percent}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-1.5 overflow-hidden rounded-full bg-surface-3"
                >
                  <div
                    className="h-full rounded-full bg-accent"
                    style={{ width: `${row.percent}%` }}
                  />
                </div>
              ) : (
                <p className="text-sm text-muted">{t('dashboard.readinessNone')}</p>
              )}
              <p className="text-sm text-muted tabular-nums">
                {t('dashboard.readinessTopics', {
                  answered: row.answered_topics,
                  total: row.topics,
                })}
                {weak.length > 0 &&
                  ` · ${t('dashboard.readinessWeakest', { topics: weak.map((w) => w.topic).join(', ') })}`}
              </p>
              {weak.length > 0 && (
                <button
                  type="button"
                  onClick={() => void practise(row)}
                  disabled={weakExam.isPending || start.isPending}
                  className="pressable self-start text-sm font-medium text-accent disabled:opacity-50"
                >
                  {t('dashboard.readinessPractise')}
                </button>
              )}
              {failed === key(row) && error && (
                <p role="alert" className="text-sm">
                  {error instanceof ApiError && error.code === 'NO_WEAK_TOPICS'
                    ? t('exams.weakNone')
                    : errorText(t, error)}
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
