import { Archive, ArchiveRestore } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import { useCourses, useCreateCourse, useUpdateCourse, type Course } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Chip } from '../../components/ui/Form'
import { errorText } from '../../lib/apiError'

/** Course colours with a name each, so screen readers say "Blue", not "#4C6FFF". */
const SWATCH_NAMES: Record<string, string> = {
  '#4C6FFF': 'blue',
  '#16A34A': 'green',
  '#EA580C': 'orange',
  '#DB2777': 'pink',
  '#0891B2': 'teal',
  '#CA8A04': 'yellow',
  '#64748B': 'slate',
}
const SWATCHES = Object.keys(SWATCH_NAMES)

/** Add, rename, recolor and archive courses (SET-01, ACC-06 step 1). */
export function CoursesSection({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation()
  const [showArchived, setShowArchived] = useState(false)
  const { data: courses = [] } = useCourses(showArchived)
  const create = useCreateCourse()
  const [form, setForm] = useState({ code: '', name: '', credits: 3, color: SWATCHES[0] })
  // SET-01: warn while typing when an active course already uses this code (the server refuses it)
  const wanted = form.code.trim().toLowerCase()
  const sameCode = wanted
    ? courses.find((c) => !c.archived && c.code.trim().toLowerCase() === wanted)
    : undefined
  const createError =
    create.error instanceof ApiError && create.error.code === 'COURSE_CODE_TAKEN'
      ? t('settings.codeTaken', { code: form.code.trim() })
      : create.error
        ? errorText(t, create.error)
        : undefined

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (sameCode) return
    try {
      await create.mutateAsync({ ...form, code: form.code.trim(), name: form.name.trim() })
    } catch {
      return // shown below the form; the typed values stay
    }
    setForm({
      code: '',
      name: '',
      credits: 3,
      color: SWATCHES[(courses.length + 1) % SWATCHES.length],
    })
  }

  return (
    <div className="flex flex-col gap-4">
      <ul className="flex flex-col gap-2">
        {courses.map((c) => (
          <CourseRow key={c.id} course={c} />
        ))}
        {courses.length === 0 && <li className="text-muted">{t('settings.noCourses')}</li>}
      </ul>
      {!compact && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showArchived}
            onChange={(e) => setShowArchived(e.target.checked)}
          />
          {t('settings.showArchived')}
        </label>
      )}
      <form onSubmit={submit} className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
        <p className="font-medium">{t('settings.addCourse')}</p>
        <div className="grid gap-3 sm:grid-cols-[8rem_1fr_6rem]">
          <Field
            label={t('settings.code')}
            required
            maxLength={20}
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
          />
          <Field
            label={t('settings.courseName')}
            required
            maxLength={120}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <Field
            label={t('settings.credits')}
            type="number"
            min={1}
            max={10}
            value={form.credits}
            onChange={(e) => setForm({ ...form, credits: Number(e.target.value) })}
          />
        </div>
        <ColorPicker value={form.color} onChange={(color) => setForm({ ...form, color })} />
        {sameCode && (
          <p role="alert" className="text-sm text-warn">
            {t('settings.codeTaken', { code: sameCode.code })}
          </p>
        )}
        {create.isError && !sameCode && (
          <p role="alert" className="text-sm text-danger">
            {createError}
          </p>
        )}
        <Button
          type="submit"
          variant="secondary"
          className="self-start"
          disabled={create.isPending || Boolean(sameCode)}
        >
          {t('settings.addCourse')}
        </Button>
      </form>
    </div>
  )
}

function ColorPicker({ value, onChange }: { value: string; onChange: (c: string) => void }) {
  const { t } = useTranslation()
  return (
    <div role="radiogroup" aria-label={t('settings.color')} className="flex gap-2">
      {SWATCHES.map((c) => (
        <button
          key={c}
          type="button"
          role="radio"
          aria-checked={value === c}
          aria-label={t(`settings.colors.${SWATCH_NAMES[c]}`)}
          onClick={() => onChange(c)}
          className={`pressable size-7 rounded-full ${value === c ? 'ring-2 ring-ink ring-offset-2 ring-offset-surface' : ''}`}
          style={{ background: c }}
        />
      ))}
    </div>
  )
}

function CourseRow({ course }: { course: Course }) {
  const { t } = useTranslation()
  const update = useUpdateCourse()
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(course.name)
  return (
    <li
      className={`flex flex-wrap items-center gap-3 rounded-md bg-surface-2 px-4 py-3 ${course.archived ? 'opacity-60' : ''}`}
    >
      <span aria-hidden className="size-3 rounded-full" style={{ background: course.color }} />
      <span className="w-24 font-medium">{course.code}</span>
      {editing ? (
        <form
          className="flex flex-1 gap-2"
          onSubmit={async (e) => {
            e.preventDefault()
            await update.mutateAsync({ id: course.id, body: { name } })
            setEditing(false)
          }}
        >
          <label className="flex-1">
            <span className="sr-only">{t('settings.courseName')}</span>
            <input
              value={name}
              maxLength={120}
              onChange={(e) => setName(e.target.value)}
              className="h-8 w-full rounded-md border border-line bg-surface px-2"
            />
          </label>
          <Button type="submit" className="h-8">
            {t('common.save')}
          </Button>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="min-w-0 flex-1 truncate text-left hover:text-accent"
        >
          {course.name}
        </button>
      )}
      <span className="text-sm text-muted">
        {t('settings.creditsCount', { count: course.credits })}
      </span>
      {course.archived && <Chip>{t('settings.archived')}</Chip>}
      <button
        type="button"
        aria-label={course.archived ? t('settings.unarchive') : t('settings.archive')}
        title={course.archived ? t('settings.unarchive') : t('settings.archive')}
        onClick={() => update.mutate({ id: course.id, body: { archived: !course.archived } })}
        className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
      >
        {course.archived ? (
          <ArchiveRestore size={16} strokeWidth={1.5} aria-hidden />
        ) : (
          <Archive size={16} strokeWidth={1.5} aria-hidden />
        )}
      </button>
    </li>
  )
}
