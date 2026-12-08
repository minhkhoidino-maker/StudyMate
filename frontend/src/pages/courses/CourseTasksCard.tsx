import { Plus } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { useUpdateTask, type Task } from '../../api/hooks/planner'
import { Chip } from '../../components/ui/Form'
import { daysUntil, formatCompactDate } from './courseDates'

function typeTone(type: Task['type']): 'danger' | 'warn' | 'neutral' {
  if (type === 'exam') return 'danger'
  if (type === 'quiz') return 'warn'
  return 'neutral'
}

/** Compact overview card listing up to 4 upcoming tasks for a course (SCH-02). */
export function CourseTasksCard({
  tasks,
  nowMs,
  onViewAll,
  onAdd,
}: {
  tasks: Task[]
  nowMs: number
  onViewAll: () => void
  onAdd: () => void
}) {
  const { t, i18n } = useTranslation()
  const update = useUpdateTask()

  const upcoming = useMemo(
    () =>
      tasks
        .filter((x) => x.status !== 'done')
        .sort((a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime())
        .slice(0, 4),
    [tasks],
  )

  function deadlineLabel(iso: string): { text: string; tone: string } {
    const diff = daysUntil(iso, nowMs)
    if (diff < 0) {
      return {
        text: t('courses.detail.stats.overdue', { count: Math.abs(diff) }),
        tone: 'font-medium text-danger',
      }
    }
    if (diff === 0) return { text: t('courses.detail.stats.dueToday'), tone: 'font-medium text-warn' }
    if (diff === 1) {
      return { text: t('courses.detail.stats.dueTomorrow'), tone: 'font-medium text-warn' }
    }
    if (diff <= 3) {
      return {
        text: t('courses.detail.stats.daysLeft', { count: diff }),
        tone: 'font-medium text-warn',
      }
    }
    return { text: formatCompactDate(iso, i18n.language), tone: 'text-muted' }
  }

  return (
    <section className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">{t('courses.detail.sections.tasksTitle')}</h2>
        <button
          type="button"
          onClick={onViewAll}
          className="pressable rounded-md px-1.5 py-0.5 text-xs font-medium text-accent hover:bg-surface-3"
        >
          {t('courses.detail.tasks.viewAll', { count: tasks.length })}
        </button>
      </div>

      {upcoming.length === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 py-1 text-sm text-muted">
          <span>
            {tasks.length > 0 ? t('courses.detail.tasks.allDone') : t('courses.noTasks')}
          </span>
          <button
            type="button"
            onClick={onAdd}
            className="pressable inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-accent hover:bg-surface-3"
          >
            <Plus size={14} strokeWidth={1.75} aria-hidden />
            <span>{t('tasks.add')}</span>
          </button>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {upcoming.map((task) => {
            const due = deadlineLabel(task.deadline)
            return (
              <li
                key={task.id}
                className="flex items-center gap-2.5 py-2.5 first:pt-0 last:pb-0"
              >
                <input
                  type="checkbox"
                  checked={task.status === 'done'}
                  aria-label={t('tasks.markDone', { title: task.title })}
                  onChange={() =>
                    update.mutate({
                      id: task.id,
                      body: { status: task.status === 'done' ? 'todo' : 'done' },
                    })
                  }
                  className="size-4 shrink-0 cursor-pointer accent-(--color-accent)"
                />
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <span className="truncate text-sm font-medium text-ink">{task.title}</span>
                  <Chip tone={typeTone(task.type)}>{t(`tasks.types.${task.type}`)}</Chip>
                </div>
                <span className={`shrink-0 text-xs tabular-nums ${due.tone}`}>{due.text}</span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
