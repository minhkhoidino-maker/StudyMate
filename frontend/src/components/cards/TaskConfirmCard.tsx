import { Check, Pencil, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Model } from '../../api/client'
import type { Course } from '../../api/hooks/settings'
import { useCreateTask } from '../../api/hooks/planner'
import { useCourses } from '../../api/hooks/settings'
import { errorText } from '../../lib/apiError'
import { fromLocalInput, shortDate, toLocalInput } from '../../lib/dates'
import { Button } from '../ui/Button'
import { Field } from '../ui/Field'
import { Select } from '../ui/Form'
import { DateTimeInput24 } from '../ui/TimeInput'

type Draft = Model<'TaskCreate'>
const TYPES = ['assignment', 'lab', 'quiz', 'exam', 'self_study'] as const
const PRIORITIES = ['low', 'normal', 'high'] as const

function TaskDraftFields({
  draft,
  index,
  courses,
  onPatch,
}: {
  draft: Draft
  index: number
  courses: Course[]
  onPatch: (change: Partial<Draft>) => void
}) {
  const { t } = useTranslation()
  return (
    <fieldset className="grid gap-3 sm:grid-cols-2">
      <legend className="sr-only">{t('tasks.task', { n: index + 1 })}</legend>
      <Field
        label={t('tasks.title')}
        value={draft.title}
        maxLength={120}
        onChange={(e) => onPatch({ title: e.target.value })}
        className="sm:col-span-2"
      />
      <Select
        label={t('tasks.course')}
        value={draft.course_id ?? ''}
        onChange={(e) => onPatch({ course_id: Number(e.target.value) })}
      >
        {draft.course_id == null && (
          <option value="" disabled>
            {t('tasks.pickCourse')}
          </option>
        )}
        {courses.map((c) => (
          <option key={c.id} value={c.id}>
            {c.code} · {c.name}
          </option>
        ))}
      </Select>
      <Select
        label={t('tasks.type')}
        value={draft.type}
        onChange={(e) => onPatch({ type: e.target.value as Draft['type'] })}
      >
        {TYPES.map((type) => (
          <option key={type} value={type}>
            {t(`tasks.types.${type}`)}
          </option>
        ))}
      </Select>
      <DateTimeInput24
        label={t('tasks.deadline')}
        value={toLocalInput(new Date(draft.deadline))}
        onChange={(v) => v && onPatch({ deadline: fromLocalInput(v) })}
      />
      <Field
        label={t('tasks.hours')}
        hint={t('tasks.hoursHint')}
        type="number"
        min={0.5}
        max={100}
        step={0.5}
        value={draft.est_hours ?? ''}
        onChange={(e) =>
          onPatch({ est_hours: e.target.value === '' ? null : Number(e.target.value) })
        }
      />
      <Select
        label={t('tasks.priority')}
        value={draft.priority ?? 'normal'}
        onChange={(e) => onPatch({ priority: e.target.value as Draft['priority'] })}
      >
        {PRIORITIES.map((p) => (
          <option key={p} value={p}>
            {t(`tasks.priorities.${p}`)}
          </option>
        ))}
      </Select>
    </fieldset>
  )
}

/**
 * Editable confirm card for parsed tasks. Nothing is saved until "Save" (DSH-05, CHT-02).
 * Used by quick add on the dashboard and by plan-by-chat.
 * Multiple tasks render as a compact list where each row expands on Edit.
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
  const { t, i18n } = useTranslation()
  const { data: courses = [], isSuccess: coursesLoaded } = useCourses()
  const create = useCreateTask()
  const [drafts, setDrafts] = useState<Draft[]>(tasks)
  const [editingIndex, setEditingIndex] = useState<number | null>(null)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function patch(i: number, change: Partial<Draft>) {
    setDrafts((prev) => prev.map((d, j) => (j === i ? { ...d, ...change } : d)))
  }

  function removeDraft(i: number) {
    setDrafts((prev) => prev.filter((_, j) => j !== i))
    setEditingIndex((cur) => {
      if (cur === null) return null
      if (cur === i) return null
      return cur > i ? cur - 1 : cur
    })
  }

  function applySharedCourse(courseId: number) {
    setDrafts((prev) => prev.map((d) => ({ ...d, course_id: courseId })))
  }

  async function save() {
    setError(null)
    try {
      for (const draft of drafts) await create.mutateAsync(draft)
      setSaved(true)
      onSaved?.()
    } catch (e) {
      setError(errorText(t, e))
    }
  }

  // The chat can propose a task with no course (course_id null): the student picks one first
  const needsCourse = drafts.some((d) => d.course_id == null)
  const noCourses = needsCourse && coursesLoaded && courses.length === 0
  const isBatch = drafts.length > 1
  const totalHours = drafts.reduce((sum, d) => sum + (d.est_hours ?? 2), 0)
  const uniqueCourses = new Set(drafts.map((d) => d.course_id))
  const sharedCourseId: string | number =
    uniqueCourses.size === 1 ? (drafts[0]?.course_id ?? '') : 'mixed'

  if (saved) {
    return (
      <p role="status" className="flex items-center gap-2 rounded-md bg-ok-soft px-4 py-3 text-ok">
        <Check size={16} strokeWidth={1.5} aria-hidden />
        {t('tasks.saved', { count: drafts.length })}
      </p>
    )
  }

  return (
    <div className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      {isBatch ? (
        <>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <p className="text-sm font-medium text-ink">
              {t('tasks.batchSummary', { count: drafts.length, hours: totalHours })}
            </p>
            {courses.length > 0 && (
              <div className="min-w-[12rem] flex-1 sm:max-w-xs">
                <Select
                  label={t('tasks.course')}
                  value={sharedCourseId}
                  onChange={(e) => {
                    const id = Number(e.target.value)
                    if (!Number.isNaN(id)) applySharedCourse(id)
                  }}
                >
                  {sharedCourseId === '' && (
                    <option value="" disabled>
                      {t('tasks.pickCourse')}
                    </option>
                  )}
                  {sharedCourseId === 'mixed' && (
                    <option value="mixed" disabled>
                      {t('tasks.mixedCourses')}
                    </option>
                  )}
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </Select>
              </div>
            )}
          </div>
          <ul className="flex flex-col gap-2">
            {drafts.map((d, i) => {
              const editing = editingIndex === i
              return (
                <li
                  key={i}
                  className="flex flex-col gap-3 rounded-md border border-line bg-surface px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-ink">
                        <span className="mr-1.5 text-muted">{i + 1}.</span>
                        {d.title}
                      </p>
                      <p className="text-xs text-muted">
                        {shortDate(d.deadline, i18n.language)} · {d.est_hours ?? 2}{' '}
                        {t('common.hoursShort', { defaultValue: 'h' })}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => setEditingIndex(editing ? null : i)}
                        aria-label={editing ? t('tasks.doneEditing') : t('tasks.edit')}
                        aria-expanded={editing}
                        className="pressable inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
                      >
                        {editing ? (
                          <Check size={14} strokeWidth={1.75} aria-hidden />
                        ) : (
                          <Pencil size={14} strokeWidth={1.75} aria-hidden />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeDraft(i)}
                        aria-label={t('tasks.removeDraft')}
                        className="pressable inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-danger"
                      >
                        <X size={14} strokeWidth={1.75} aria-hidden />
                      </button>
                    </div>
                  </div>
                  {editing && (
                    <div className="border-t border-line pt-3">
                      <TaskDraftFields
                        draft={d}
                        index={i}
                        courses={courses}
                        onPatch={(change) => patch(i, change)}
                      />
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      ) : (
        drafts.map((d, i) => (
          <TaskDraftFields
            key={i}
            draft={d}
            index={i}
            courses={courses}
            onPatch={(change) => patch(i, change)}
          />
        ))
      )}
      {noCourses && (
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted">
          {t('tasks.noCourse')}
          <Link
            to="/settings?tab=courses"
            className="pressable rounded-md px-1.5 py-0.5 font-medium text-accent hover:bg-surface-3"
          >
            {t('tasks.addCourse')}
          </Link>
        </p>
      )}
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
        <Button onClick={save} disabled={create.isPending || drafts.length === 0 || needsCourse}>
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
