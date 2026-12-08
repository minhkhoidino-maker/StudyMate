import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client'
import { useCreateCourse, useUpdateCourse, type Course } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { errorText } from '../../lib/apiError'
import { COURSE_SWATCH_NAMES, COURSE_SWATCHES } from './courseColors'

type Props = {
  open: boolean
  course: Course | null
  existingCourses: Course[]
  onClose: () => void
}

/** Popup dialog for creating or editing a course (SET-01). */
export function CourseDialog({ open, course, existingCourses, onClose }: Props) {
  const { t } = useTranslation()
  const formId = useId()
  const [submitting, setSubmitting] = useState(false)
  const [canSubmit, setCanSubmit] = useState(true)

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={course ? t('courses.editTitle') : t('courses.addTitle')}
      footer={
        <>
          <Button type="button" variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form={formId} disabled={submitting || !canSubmit}>
            {course ? t('common.save') : t('courses.add')}
          </Button>
        </>
      }
    >
      {open && (
        <CourseForm
          key={course ? course.id : 'new'}
          formId={formId}
          course={course}
          existingCourses={existingCourses}
          onSuccess={onClose}
          onStateChange={(pending, valid) => {
            setSubmitting(pending)
            setCanSubmit(valid)
          }}
        />
      )}
    </Dialog>
  )
}

function CourseForm({
  formId,
  course,
  existingCourses,
  onSuccess,
  onStateChange,
}: {
  formId: string
  course: Course | null
  existingCourses: Course[]
  onSuccess: () => void
  onStateChange: (pending: boolean, valid: boolean) => void
}) {
  const { t } = useTranslation()
  const create = useCreateCourse()
  const update = useUpdateCourse()
  const defaultColor = COURSE_SWATCHES[existingCourses.length % COURSE_SWATCHES.length]

  const [form, setForm] = useState({
    code: course?.code ?? '',
    name: course?.name ?? '',
    credits: course?.credits ?? 3,
    color: course?.color ?? defaultColor,
  })

  const wanted = form.code.trim().toLowerCase()
  const sameCode = wanted
    ? existingCourses.find(
        (c) => !c.archived && c.id !== course?.id && c.code.trim().toLowerCase() === wanted,
      )
    : undefined

  const activeError = course ? update.error : create.error
  const apiError =
    activeError instanceof ApiError && activeError.code === 'COURSE_CODE_TAKEN'
      ? t('settings.codeTaken', { code: form.code.trim() })
      : activeError
        ? errorText(t, activeError)
        : undefined

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (sameCode) return
    const payload = {
      code: form.code.trim(),
      name: form.name.trim(),
      credits: form.credits,
      color: form.color,
    }
    onStateChange(true, true)
    try {
      if (course) {
        await update.mutateAsync({ id: course.id, body: payload })
      } else {
        await create.mutateAsync(payload)
      }
      onSuccess()
    } catch {
      // Error is displayed inline below the form.
    } finally {
      onStateChange(false, true)
    }
  }

  return (
    <form id={formId} onSubmit={handleSubmit} className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-[1fr_7rem]">
        <Field
          label={t('settings.code')}
          required
          maxLength={20}
          value={form.code}
          onChange={(e) => {
            const code = e.target.value
            setForm({ ...form, code })
            const nextWanted = code.trim().toLowerCase()
            const dup = nextWanted
              ? existingCourses.some(
                  (c) =>
                    !c.archived &&
                    c.id !== course?.id &&
                    c.code.trim().toLowerCase() === nextWanted,
                )
              : false
            onStateChange(false, !dup)
          }}
        />
        <Field
          label={t('settings.credits')}
          type="number"
          required
          min={1}
          max={10}
          value={form.credits}
          onChange={(e) => setForm({ ...form, credits: Number(e.target.value) })}
        />
      </div>
      <Field
        label={t('settings.courseName')}
        required
        maxLength={120}
        value={form.name}
        onChange={(e) => setForm({ ...form, name: e.target.value })}
      />
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">{t('settings.color')}</span>
        <div role="radiogroup" aria-label={t('settings.color')} className="flex flex-wrap gap-2">
          {COURSE_SWATCHES.map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={form.color === c}
              aria-label={t(`settings.colors.${COURSE_SWATCH_NAMES[c]}`)}
              onClick={() => setForm({ ...form, color: c })}
              className={`pressable size-7 rounded-full ${
                form.color === c ? 'ring-2 ring-ink ring-offset-2 ring-offset-surface' : ''
              }`}
              style={{ background: c }}
            />
          ))}
        </div>
      </div>
      {sameCode && (
        <p role="alert" className="text-sm text-warn">
          {t('settings.codeTaken', { code: sameCode.code })}
        </p>
      )}
      {apiError && !sameCode && (
        <p role="alert" className="text-sm text-danger">
          {apiError}
        </p>
      )}
    </form>
  )
}
