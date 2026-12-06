import { CalendarClock, ClipboardCheck, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import {
  useCreateTask,
  useDeleteTask,
  useTasks,
  useUpdateTask,
  type Task,
} from '../../api/hooks/planner'
import { overlayTasks, useScheduleDrafts, type ShownTask } from '../../api/hooks/scheduleDrafts'
import { useCourses } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Chip, Select } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { DateTimeInput24 } from '../../components/ui/TimeInput'
import { errorText } from '../../lib/apiError'
import { addDays, dateTime, fromLocalInput, toLocalInput, useTimeFormat } from '../../lib/dates'

const TYPES = ['assignment', 'lab', 'quiz', 'exam', 'self_study'] as const
const PRIORITIES = ['low', 'normal', 'high'] as const

type Form = {
  course_id: number
  title: string
  type: Task['type']
  deadline: string // datetime-local value
  est_hours: string // '' = default by type
  priority: Task['priority']
  optional: boolean
}

function emptyForm(courseId: number): Form {
  const due = addDays(new Date(), 7)
  due.setHours(23, 59, 0, 0)
  return {
    course_id: courseId,
    title: '',
    type: 'assignment',
    deadline: toLocalInput(due),
    est_hours: '',
    priority: 'normal',
    optional: false,
  }
}

/** Task list with add, edit, mark done and delete (SCH-02, SCH-05 optional, SCH-08). */
export function TasksPanel({ onScheduleAffected }: { onScheduleAffected?: () => void }) {
  const { t, i18n } = useTranslation()
  const timeFormat = useTimeFormat()
  const tasks = useTasks()
  const { data: courses = [] } = useCourses()
  const create = useCreateTask()
  const update = useUpdateTask()
  const remove = useDeleteTask()
  const [editing, setEditing] = useState<Task | 'new' | null>(null)
  const [form, setForm] = useState<Form>(() => emptyForm(0))
  const [deleting, setDeleting] = useState<Task | null>(null)
  const [error, setError] = useState<string | null>(null)

  const drafts = useScheduleDrafts() // CHT-02: unsaved chat changes shown with a dashed marker
  const shown: ShownTask[] = overlayTasks(tasks.data ?? [], drafts)
  const sorted = [...shown].sort(
    (a, b) =>
      Number(a.status === 'done') - Number(b.status === 'done') ||
      new Date(a.deadline).getTime() - new Date(b.deadline).getTime(),
  )

  function open(task: Task | 'new') {
    setError(null)
    setEditing(task)
    setForm(
      task === 'new'
        ? emptyForm(courses[0]?.id ?? 0)
        : {
            course_id: task.course_id,
            title: task.title,
            type: task.type,
            deadline: toLocalInput(new Date(task.deadline)),
            est_hours: String(task.est_hours),
            priority: task.priority,
            optional: task.optional,
          },
    )
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const common = {
      title: form.title.trim(),
      type: form.type,
      deadline: fromLocalInput(form.deadline),
      est_hours: form.est_hours === '' ? null : Number(form.est_hours),
      priority: form.priority,
      optional: form.optional,
    }
    try {
      if (editing === 'new') {
        await create.mutateAsync({ ...common, course_id: form.course_id })
        setEditing(null)
        onScheduleAffected?.()
      } else if (editing) {
        const affected =
          new Date(common.deadline).getTime() !== new Date(editing.deadline).getTime() ||
          (common.est_hours !== null && common.est_hours !== editing.est_hours) ||
          common.priority !== editing.priority ||
          common.type !== editing.type ||
          common.optional !== editing.optional
        await update.mutateAsync({ id: editing.id, body: common })
        setEditing(null)
        if (affected) onScheduleAffected?.()
      }
    } catch (err) {
      setError(errorText(t, err))
    }
  }

  const addButton = (
    <Button onClick={() => open('new')} disabled={courses.length === 0}>
      <Plus size={16} strokeWidth={1.5} aria-hidden />
      {t('tasks.add')}
    </Button>
  )

  return (
    <section aria-labelledby="tasks-h" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="tasks-h" className="text-lg font-semibold">
          {t('tasks.heading')}
        </h2>
        {addButton}
      </div>
      {courses.length === 0 && <p className="text-sm text-muted">{t('tasks.needCourse')}</p>}
      {tasks.isLoading && <Loading />}
      {tasks.isError && <ErrorState onRetry={() => void tasks.refetch()} />}
      {tasks.data && tasks.data.length === 0 && (
        <EmptyState title={t('tasks.emptyTitle')} body={t('tasks.emptyBody')} action={addButton} />
      )}

      <ul className="flex flex-col gap-2">
        {sorted.map((task) => {
          const course = courses.find((c) => c.id === task.course_id)
          const done = task.status === 'done'
          const isExam = task.type === 'exam'
          const isQuiz = task.type === 'quiz'
          const cardTone = done
            ? 'bg-surface-2'
            : isExam
              ? 'border-l-3 border-danger bg-danger-soft/30'
              : isQuiz
                ? 'border-l-3 border-warn bg-warn-soft/30'
                : 'bg-surface-2'
          return (
            <li
              key={task.id}
              className={`flex flex-wrap items-center gap-3 rounded-md px-4 py-3 ${cardTone} ${
                task.drafted ? 'border border-dashed border-accent' : ''
              }`}
            >
              <input
                type="checkbox"
                checked={done}
                aria-label={t('tasks.markDone', { title: task.title })}
                onChange={async () => {
                  await update.mutateAsync({
                    id: task.id,
                    body: { status: done ? 'todo' : 'done' },
                  })
                  onScheduleAffected?.()
                }}
                className="size-4 accent-(--color-accent)"
              />
              <span
                aria-hidden
                className="size-2.5 shrink-0 rounded-full"
                style={{ background: course?.color }}
              />
              <div className="min-w-0 flex-1">
                <p className={`truncate font-medium ${done ? 'text-muted line-through' : ''}`}>
                  {task.title}
                </p>
                <p className="text-sm text-muted tabular-nums">
                  {course && (
                    <>
                      <Link
                        to={`/courses/${course.id}`}
                        className="font-medium text-ink hover:text-accent hover:underline"
                      >
                        {course.code}
                      </Link>
                      {' · '}
                    </>
                  )}
                  {t(`tasks.types.${task.type}`)} ·{' '}
                  {t(`tasks.deadlineByType.${task.type}`)}:{' '}
                  {dateTime(task.deadline, i18n.language, timeFormat)} ·{' '}
                  {t('tasks.progress', { done: task.hours_done, total: task.est_hours })}
                </p>
              </div>
              {task.drafted && <Chip tone="accent">{t('scheduleDraft.taskMarker')}</Chip>}
              {(isExam || isQuiz) && (
                <Chip tone={isExam ? 'danger' : 'warn'}>
                  {isExam ? (
                    <CalendarClock size={12} strokeWidth={1.75} aria-hidden />
                  ) : (
                    <ClipboardCheck size={12} strokeWidth={1.75} aria-hidden />
                  )}
                  {t(`tasks.types.${task.type}`)}
                </Chip>
              )}
              <Chip
                tone={
                  task.priority === 'high'
                    ? 'danger'
                    : task.priority === 'low'
                      ? 'neutral'
                      : 'accent'
                }
              >
                {t(`tasks.priorities.${task.priority}`)}
              </Chip>
              {task.optional && <Chip>{t('tasks.optional')}</Chip>}
              <button
                type="button"
                aria-label={t('tasks.edit')}
                onClick={() => open(task)}
                className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
              >
                <Pencil size={16} strokeWidth={1.5} aria-hidden />
              </button>
              <button
                type="button"
                aria-label={t('tasks.delete')}
                onClick={() => setDeleting(task)}
                className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-danger"
              >
                <Trash2 size={16} strokeWidth={1.5} aria-hidden />
              </button>
            </li>
          )
        })}
      </ul>

      <Dialog
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing === 'new' ? t('tasks.addTitle') : t('tasks.editTitle')}
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field
            label={t('tasks.title')}
            required
            maxLength={120}
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className="sm:col-span-2"
          />
          {editing === 'new' && (
            <Select
              label={t('tasks.course')}
              value={form.course_id}
              onChange={(e) => setForm({ ...form, course_id: Number(e.target.value) })}
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} · {c.name}
                </option>
              ))}
            </Select>
          )}
          <Select
            label={t('tasks.type')}
            value={form.type}
            onChange={(e) => setForm({ ...form, type: e.target.value as Task['type'] })}
          >
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`tasks.types.${type}`)}
              </option>
            ))}
          </Select>
          <DateTimeInput24
            label={t(`tasks.deadlineByType.${form.type}`)}
            required
            value={form.deadline}
            onChange={(v) => setForm({ ...form, deadline: v })}
          />
          <Field
            label={t('tasks.hours')}
            hint={t('tasks.hoursHint')}
            type="number"
            min={0.5}
            max={100}
            step={0.5}
            value={form.est_hours}
            onChange={(e) => setForm({ ...form, est_hours: e.target.value })}
          />
          <Select
            label={t('tasks.priority')}
            value={form.priority}
            onChange={(e) => setForm({ ...form, priority: e.target.value as Task['priority'] })}
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {t(`tasks.priorities.${p}`)}
              </option>
            ))}
          </Select>
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input
              type="checkbox"
              checked={form.optional}
              onChange={(e) => setForm({ ...form, optional: e.target.checked })}
            />
            {t('tasks.optionalLabel')}
          </label>
          {error && (
            <p role="alert" className="text-sm text-danger sm:col-span-2">
              {error}
            </p>
          )}
          <div className="flex gap-2 sm:col-span-2">
            <Button type="submit" disabled={create.isPending || update.isPending}>
              {t('common.save')}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setEditing(null)}>
              {t('common.cancel')}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('tasks.deleteTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={async () => {
                const wasOpen = deleting && deleting.status !== 'done'
                if (deleting) await remove.mutateAsync(deleting.id)
                setDeleting(null)
                if (wasOpen) onScheduleAffected?.()
              }}
            >
              {t('tasks.delete')}
            </Button>
          </>
        }
      >
        <p>{t('tasks.deleteBody', { title: deleting?.title ?? '' })}</p>
      </Dialog>
    </section>
  )
}
