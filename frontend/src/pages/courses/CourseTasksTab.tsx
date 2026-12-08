import { CalendarClock, ClipboardCheck, Pencil, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useDeleteTask, useUpdateTask, type Task } from '../../api/hooks/planner'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip, Segmented } from '../../components/ui/Form'
import { EmptyState } from '../../components/ui/States'
import { dateTime, useTimeFormat } from '../../lib/dates'
import { daysUntil } from './courseDates'

type StatusFilter = 'all' | 'todo' | 'done'

/** Full task management tab inside CourseDetailPage: filter, tick, add, edit, delete (SCH-02, SCH-08). */
export function CourseTasksTab({
  tasks,
  nowMs,
  onAdd,
  onEdit,
}: {
  tasks: Task[]
  nowMs: number
  onAdd: () => void
  onEdit: (task: Task) => void
}) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const update = useUpdateTask()
  const remove = useDeleteTask()
  const [filter, setFilter] = useState<StatusFilter>('all')
  const [deleting, setDeleting] = useState<Task | null>(null)

  const todoCount = tasks.filter((x) => x.status !== 'done').length
  const doneCount = tasks.length - todoCount

  const visible = useMemo(() => {
    return tasks
      .filter((x) =>
        filter === 'todo' ? x.status !== 'done' : filter === 'done' ? x.status === 'done' : true,
      )
      .sort(
        (a, b) =>
          Number(a.status === 'done') - Number(b.status === 'done') ||
          new Date(a.deadline).getTime() - new Date(b.deadline).getTime(),
      )
  }, [tasks, filter])

  function urgencyNote(task: Task): { text: string; tone: string } | null {
    if (task.status === 'done') return null
    const diff = daysUntil(task.deadline, nowMs)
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
    return null
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented<StatusFilter>
          label={t('courses.detail.tasks.filterLabel')}
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: t('courses.detail.tasks.filterAll', { count: tasks.length }) },
            { value: 'todo', label: t('courses.detail.tasks.filterTodo', { count: todoCount }) },
            { value: 'done', label: t('courses.detail.tasks.filterDone', { count: doneCount }) },
          ]}
        />
        <Button type="button" onClick={onAdd}>
          <Plus size={16} strokeWidth={1.75} aria-hidden />
          <span>{t('tasks.add')}</span>
        </Button>
      </div>

      {tasks.length === 0 ? (
        <EmptyState
          title={t('tasks.emptyTitle')}
          body={t('tasks.emptyBody')}
          action={
            <Button type="button" onClick={onAdd}>
              <Plus size={16} strokeWidth={1.75} aria-hidden />
              <span>{t('tasks.add')}</span>
            </Button>
          }
        />
      ) : visible.length === 0 ? (
        <p className="rounded-md bg-surface-2 p-4 text-sm text-muted">
          {t('courses.detail.tasks.emptyFilter')}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {visible.map((task) => {
            const done = task.status === 'done'
            const isExam = task.type === 'exam'
            const isQuiz = task.type === 'quiz'
            const urgent = urgencyNote(task)
            const cardTone = done
              ? 'bg-surface-2 opacity-70'
              : isExam
                ? 'border-l-3 border-danger bg-danger-soft/30'
                : isQuiz
                  ? 'border-l-3 border-warn bg-warn-soft/30'
                  : 'bg-surface-2'

            return (
              <li
                key={task.id}
                className={`flex flex-wrap items-center gap-3 rounded-md px-4 py-3 ${cardTone}`}
              >
                <input
                  type="checkbox"
                  checked={done}
                  aria-label={t('tasks.markDone', { title: task.title })}
                  onChange={() =>
                    update.mutate({
                      id: task.id,
                      body: { status: done ? 'todo' : 'done' },
                    })
                  }
                  className="size-4 shrink-0 cursor-pointer accent-(--color-accent)"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className={`truncate font-medium ${done ? 'text-muted line-through' : ''}`}>
                      {task.title}
                    </p>
                    <Chip tone={isExam ? 'danger' : isQuiz ? 'warn' : 'neutral'}>
                      {isExam && <CalendarClock size={12} strokeWidth={1.75} aria-hidden />}
                      {isQuiz && <ClipboardCheck size={12} strokeWidth={1.75} aria-hidden />}
                      {t(`tasks.types.${task.type}`)}
                    </Chip>
                    {task.priority === 'high' && !done && (
                      <Chip tone="danger">{t('tasks.priorities.high')}</Chip>
                    )}
                    {task.optional && <Chip>{t('tasks.optional')}</Chip>}
                  </div>
                  <p className="mt-0.5 text-sm text-muted tabular-nums">
                    <span className={urgent?.tone}>
                      {t(`tasks.deadlineByType.${task.type}`)}:{' '}
                      {dateTime(task.deadline, i18n.language, timeFormat)}
                      {urgent ? ` (${urgent.text})` : ''}
                    </span>
                    {' · '}
                    {t('tasks.progress', { done: task.hours_done, total: task.est_hours })}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    aria-label={t('tasks.edit')}
                    title={t('tasks.edit')}
                    onClick={() => onEdit(task)}
                    className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
                  >
                    <Pencil size={16} strokeWidth={1.5} aria-hidden />
                  </button>
                  <button
                    type="button"
                    aria-label={t('tasks.delete')}
                    title={t('tasks.delete')}
                    onClick={() => setDeleting(task)}
                    className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-danger"
                  >
                    <Trash2 size={16} strokeWidth={1.5} aria-hidden />
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('tasks.deleteTitle')}
        footer={
          <>
            <Button type="button" variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              type="button"
              disabled={remove.isPending}
              onClick={async () => {
                if (deleting) await remove.mutateAsync(deleting.id)
                setDeleting(null)
              }}
            >
              {t('tasks.delete')}
            </Button>
          </>
        }
      >
        <p>{t('tasks.deleteBody', { title: deleting?.title ?? '' })}</p>
      </Dialog>
    </div>
  )
}
