import { Check } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import { useCreateTask } from '../../api/hooks/planner'
import { useCourses } from '../../api/hooks/settings'
import { fromLocalInput, toLocalInput } from '../../lib/dates'
import { Button } from '../ui/Button'
import { Field } from '../ui/Field'
import { Select } from '../ui/Form'

type Draft = Model<'TaskCreate'>
const TYPES = ['assignment', 'lab', 'quiz', 'exam', 'self_study'] as const
const PRIORITIES = ['low', 'normal', 'high'] as const

/**
 * Editable confirm card for parsed tasks. Nothing is saved until "Save" (DSH-05, CHT-02).
 * Used by quick add on the dashboard and by plan-by-chat.
 */
export function TaskConfirmCard({
  tasks,
  warnings = [],
  onSaved,
  onCancel,
}: {
  tasks: Draft[]
  warnings?: string[]
  onSaved?: () => void
  onCancel?: () => void
}) {
  const { t } = useTranslation()
  const { data: courses = [] } = useCourses()
  const create = useCreateTask()
  const [drafts, setDrafts] = useState<Draft[]>(tasks)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function patch(i: number, change: Partial<Draft>) {
    setDrafts((prev) => prev.map((d, j) => (j === i ? { ...d, ...change } : d)))
  }

  async function save() {
    setError(null)
    try {
      for (const draft of drafts) await create.mutateAsync(draft)
      setSaved(true)
      onSaved?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : t('common.error'))
    }
  }

  if (saved) {
    return (
      <p role="status" className="flex items-center gap-2 rounded-md bg-ok-soft px-4 py-3 text-ok">
        <Check size={16} strokeWidth={1.5} aria-hidden />
        {t('tasks.saved', { count: drafts.length })}
      </p>
    )
  }

  return (
    <div className="flex flex-col gap-4 rounded-md bg-surface-2 p-4">
      {drafts.map((d, i) => (
        <fieldset key={i} className="grid gap-3 sm:grid-cols-2">
          <legend className="sr-only">{t('tasks.task', { n: i + 1 })}</legend>
          <Field
            label={t('tasks.title')}
            value={d.title}
            maxLength={120}
            onChange={(e) => patch(i, { title: e.target.value })}
            className="sm:col-span-2"
          />
          <Select
            label={t('tasks.course')}
            value={d.course_id}
            onChange={(e) => patch(i, { course_id: Number(e.target.value) })}
          >
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} · {c.name}
              </option>
            ))}
          </Select>
          <Select
            label={t('tasks.type')}
            value={d.type}
            onChange={(e) => patch(i, { type: e.target.value as Draft['type'] })}
          >
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`tasks.types.${type}`)}
              </option>
            ))}
          </Select>
          <Field
            label={t('tasks.deadline')}
            type="datetime-local"
            value={toLocalInput(new Date(d.deadline))}
            onChange={(e) =>
              e.target.value && patch(i, { deadline: fromLocalInput(e.target.value) })
            }
          />
          <Field
            label={t('tasks.hours')}
            hint={t('tasks.hoursHint')}
            type="number"
            min={0.5}
            max={100}
            step={0.5}
            value={d.est_hours ?? ''}
            onChange={(e) =>
              patch(i, { est_hours: e.target.value === '' ? null : Number(e.target.value) })
            }
          />
          <Select
            label={t('tasks.priority')}
            value={d.priority ?? 'normal'}
            onChange={(e) => patch(i, { priority: e.target.value as Draft['priority'] })}
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {t(`tasks.priorities.${p}`)}
              </option>
            ))}
          </Select>
        </fieldset>
      ))}
      {warnings.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm text-warn">
          {warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button onClick={save} disabled={create.isPending || drafts.length === 0}>
          {t('tasks.save')}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
        )}
      </div>
    </div>
  )
}
