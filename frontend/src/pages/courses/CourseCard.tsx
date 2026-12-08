import { Archive, ArchiveRestore, Clock, Pencil } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { type CourseProgress } from '../../api/hooks/progress'
import { type Course } from '../../api/hooks/settings'
import { Chip } from '../../components/ui/Form'
import { daysUntil, formatCompactDate } from './courseDates'

type Props = {
  course: Course
  progress?: CourseProgress
  nowMs: number
  onEdit: (course: Course) => void
  onToggleArchive: (course: Course) => void
  archiving?: boolean
}

/** Course card with color banner, task progress bar, and next deadline (SET-01, PRG-03). */
export function CourseCard({
  course,
  progress,
  nowMs,
  onEdit,
  onToggleArchive,
  archiving = false,
}: Props) {
  const { t, i18n } = useTranslation()
  const editLabel = t('courses.edit')
  const archiveLabel = course.archived ? t('settings.unarchive') : t('settings.archive')

  const tasksDone = progress?.tasks_done ?? 0
  const tasksTotal = progress?.tasks_total ?? 0
  const pct = tasksTotal > 0 ? Math.round((tasksDone / tasksTotal) * 100) : 0
  const nextDeadline = progress?.next_deadline ?? null
  const deadlineDiff = nextDeadline !== null ? daysUntil(nextDeadline, nowMs) : null
  const deadlineTone =
    deadlineDiff === null
      ? 'text-muted'
      : deadlineDiff < 0
        ? 'font-medium text-danger'
        : deadlineDiff <= 3
          ? 'font-medium text-warn'
          : 'text-muted'

  return (
    <article
      className={`relative flex flex-col overflow-hidden rounded-md bg-surface-2 transition-colors duration-(--dur-fast) ease-(--ease-out) hover:bg-surface-3 has-[a:focus-visible]:ring-2 has-[a:focus-visible]:ring-focus ${
        course.archived ? 'opacity-70' : ''
      }`}
    >
      <div
        className="relative flex h-11 shrink-0 items-center justify-between gap-2 px-5 after:pointer-events-none after:absolute after:inset-0 [[data-theme='dark']_&]:after:bg-black/15"
        style={{ background: course.color }}
      >
        <span className="relative z-10 truncate rounded-full bg-black/25 px-2.5 py-0.5 text-xs font-semibold text-white">
          {course.code} · {t('courses.creditsShort', { count: course.credits })}
        </span>
        <div className="relative z-20 flex shrink-0 items-center gap-0.5">
          <button
            type="button"
            aria-label={editLabel}
            title={editLabel}
            onClick={() => onEdit(course)}
            className="pressable grid size-7 place-items-center rounded-md text-white/85 hover:bg-black/20 hover:text-white focus-visible:bg-black/20 focus-visible:text-white"
          >
            <Pencil size={15} strokeWidth={1.75} aria-hidden />
          </button>
          <button
            type="button"
            disabled={archiving}
            aria-label={archiveLabel}
            title={archiveLabel}
            onClick={() => onToggleArchive(course)}
            className="pressable grid size-7 place-items-center rounded-md text-white/85 hover:bg-black/20 hover:text-white focus-visible:bg-black/20 focus-visible:text-white disabled:opacity-50"
          >
            {course.archived ? (
              <ArchiveRestore size={15} strokeWidth={1.75} aria-hidden />
            ) : (
              <Archive size={15} strokeWidth={1.75} aria-hidden />
            )}
          </button>
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-5 px-5 pt-5 pb-3.5">
        <div className="flex items-start justify-between gap-2">
          <h2 className="line-clamp-2 text-base font-semibold leading-snug text-ink">
            <Link
              to={`/courses/${course.id}`}
              className="after:absolute after:inset-0 after:z-10 after:content-[''] focus-visible:outline-none"
            >
              {course.name}
            </Link>
          </h2>
          {course.archived && <Chip>{t('settings.archived')}</Chip>}
        </div>

        <div className="mt-auto flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>
                {tasksTotal > 0
                  ? t('courses.tasksProgress', { done: tasksDone, total: tasksTotal })
                  : t('courses.noTasks')}
              </span>
              {tasksTotal > 0 && <span className="tabular-nums">{pct}%</span>}
            </div>
            <div aria-hidden className="h-1 w-full overflow-hidden rounded-full bg-ink/10">
              <div
                className="h-full rounded-full"
                style={{ width: `${pct}%`, background: course.color }}
              />
            </div>
          </div>

          <div className="text-xs">
            {nextDeadline ? (
              <span className={`inline-flex items-center gap-1.5 ${deadlineTone}`}>
                <Clock size={13} strokeWidth={1.75} aria-hidden />
                <span>
                  {t('courses.nextDeadline', {
                    when: formatCompactDate(nextDeadline, i18n.language),
                  })}
                </span>
              </span>
            ) : (
              <span className="text-muted">{t('courses.noDeadline')}</span>
            )}
          </div>
        </div>
      </div>
    </article>
  )
}
