import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useCreateTask, useUpdateTask, type Task } from '../../api/hooks/planner'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Select } from '../../components/ui/Form'
import { DateTimeInput24 } from '../../components/ui/TimeInput'
import { errorText } from '../../lib/apiError'
import { addDays, fromLocalInput, toLocalInput } from '../../lib/dates'

const TYPES = ['assignment', 'lab', 'quiz', 'exam', 'self_study'] as const
const PRIORITIES = ['low', 'normal', 'high'] as const

type FormState = {
  title: string
  type: Task['type']
  deadline: string
  est_hours: string
  priority: Task['priority']
  optional: boolean
}

function initialForm(task: Task | null): FormState {
  if (task) {
    return {
      title: task.title,
      type: task.type,
      deadline: toLocalInput(new Date(task.deadline)),
      est_hours: String(task.est_hours),
      priority: task.priority,
      optional: task.optional,
    }
  }
  const due = addDays(new Date(), 7)
  due.setHours(23, 59, 0, 0)
  return {
    title: '',
    type: 'assignment',
    deadline: toLocalInput(due),
    est_hours: '',
    priority: 'normal',
    optional: false,
  }
}

/** Popup dialog for creating or editing a task scoped to one course (SCH-02, SCH-05). */
export function CourseTaskDialog({
  open,
  courseId,
  task,
  onClose,
}: {
  open: boolean
  courseId: number
  task: Task | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const formId = useId()
  const [pending, setPending] = useState(false)

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={task ? t('tasks.editTitle') : t('tasks.addTitle')}
      footer={
        <>
          <Button type="button" variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form={formId} disabled={pending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      {open && (
        <TaskForm
          key={task ? task.id : 'new'}
          formId={formId}
          courseId={courseId}
          task={task}
          onPending={setPending}
          onSuccess={onClose}
        />
      )}
    </Dialog>
  )
}

function TaskForm({
  formId,
  courseId,
  task,
  onPending,
  onSuccess,
}: {
  formId: string
  courseId: number
  task: Task | null
  onPending: (p: boolean) => void
  onSuccess: () => void
}) {
  const { t } = useTranslation()
  const create = useCreateTask()
  const update = useUpdateTask()
  const [form, setForm] = useState<FormState>(() => initialForm(task))
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const common = {
      title: form.title.trim(),
      type: form.type,
      deadline: fromLocalInput(form.deadline),
      est_hours: form.est_hours ? Number(form.est_hours) : undefined,
      priority: form.priority,
      optional: form.optional,
    }
    onPending(true)
    try {
      if (task) {
        await update.mutateAsync({ id: task.id, body: common })
      } else {
        await create.mutateAsync({ ...common, course_id: courseId })
      }
      onSuccess()
    } catch (err) {
      setError(errorText(t, err))
    } finally {
      onPending(false)
    }
  }

  return (
    <form id={formId} onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
      <Field
        label={t('tasks.title')}
        required
        maxLength={120}
        value={form.title}
        onChange={(e) => setForm({ ...form, title: e.target.value })}
        className="sm:col-span-2"
      />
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
    </form>
  )
}
