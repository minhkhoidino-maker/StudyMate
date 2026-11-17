import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import { useCreateExam, type Exam } from '../../api/hooks/exams'
import { useFiles } from '../../api/hooks/library'
import { useCourses } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Select } from '../../components/ui/Form'

type ExamCreate = Model<'ExamCreate'>
const TYPES = ['multiple_choice', 'true_false', 'fill_blank', 'short_answer', 'essay'] as const
const DIFFICULTIES = ['easy', 'medium', 'hard', 'mixed'] as const

export const DEFAULT_EXAM: ExamCreate = {
  title: '',
  course_id: null,
  source_file_ids: [],
  topic: null,
  settings: {
    num_questions: 10,
    types: ['multiple_choice'],
    difficulty: 'mixed',
    time_limit_min: null,
  },
}

/** Choose sources and options, then generate (EXM-01, EXM-02, EXM-03, EXM-15 card). */
export function ExamForm({
  initial = DEFAULT_EXAM,
  warnings = [],
  submitLabel,
  onCreated,
}: {
  initial?: ExamCreate
  warnings?: string[]
  submitLabel?: string
  onCreated: (exam: Exam) => void
}) {
  const { t } = useTranslation()
  const own = useFiles({})
  const shared = useFiles({ shared: true })
  const { data: courses = [] } = useCourses()
  const create = useCreateExam()
  const [exam, setExam] = useState<ExamCreate>(initial)
  const settings = exam.settings ?? DEFAULT_EXAM.settings!
  const ready = [...(own.data ?? []), ...(shared.data ?? [])].filter((f) => f.status === 'ready')
  const [search, setSearch] = useState('')
  // Course first: its files are listed and picked together; search narrows to one lecture
  const ofCourse =
    exam.course_id === null ? ready : ready.filter((f) => f.course_id === exam.course_id)
  const visible = ofCourse.filter((f) => f.name.toLowerCase().includes(search.trim().toLowerCase()))
  const allVisible = visible.length > 0 && visible.every((f) => exam.source_file_ids.includes(f.id))

  function chooseCourse(courseId: number | null) {
    const files = ready.filter((f) => courseId === null || f.course_id === courseId)
    setSearch('')
    setExam({
      ...exam,
      course_id: courseId,
      // a course picks all of its files at once; "no course" keeps the current choice
      source_file_ids: courseId === null ? exam.source_file_ids : files.map((f) => f.id),
    })
  }

  function toggleVisible() {
    const ids = visible.map((f) => f.id)
    setExam({
      ...exam,
      source_file_ids: allVisible
        ? exam.source_file_ids.filter((id) => !ids.includes(id))
        : [...new Set([...exam.source_file_ids, ...ids])],
    })
  }

  function setSettings(change: Partial<NonNullable<ExamCreate['settings']>>) {
    setExam({ ...exam, settings: { ...settings, ...change } })
  }

  function toggle<T>(list: T[], item: T): T[] {
    return list.includes(item) ? list.filter((x) => x !== item) : [...list, item]
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const title = exam.title.trim() || t('exams.defaultTitle')
    onCreated(await create.mutateAsync({ ...exam, title }))
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Select
        label={t('tasks.course')}
        hint={t('exams.courseHint')}
        value={exam.course_id ?? ''}
        onChange={(e) => chooseCourse(e.target.value ? Number(e.target.value) : null)}
      >
        <option value="">{t('exams.allCourses')}</option>
        {courses.map((c) => (
          <option key={c.id} value={c.id}>
            {c.code} · {c.name}
          </option>
        ))}
      </Select>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">
          {t('exams.sources')}{' '}
          <span className="font-normal text-muted tabular-nums">
            {t('exams.sourcesPicked', { picked: exam.source_file_ids.length, total: ready.length })}
          </span>
        </legend>
        {ready.length === 0 && <p className="text-sm text-muted">{t('exams.noReadyFiles')}</p>}
        {ofCourse.length === 0 && ready.length > 0 && (
          <p className="text-sm text-muted">{t('exams.noCourseFiles')}</p>
        )}
        {ofCourse.length > 5 && (
          <input
            type="search"
            name="file-search"
            autoComplete="off"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('exams.searchFiles')}
            aria-label={t('exams.searchFiles')}
            className="h-9 rounded-md border border-line bg-surface px-3 text-sm placeholder:text-muted"
          />
        )}
        {visible.length > 1 && (
          <button
            type="button"
            onClick={toggleVisible}
            className="pressable self-start rounded-md px-2 py-1 text-sm font-medium text-accent hover:bg-surface-2"
          >
            {allVisible ? t('exams.unselectShown') : t('exams.selectShown')}
          </button>
        )}
        <div className="flex max-h-48 flex-col gap-1 overflow-y-auto">
          {visible.map((f) => (
            <label
              key={f.id}
              className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-surface-2"
            >
              <input
                type="checkbox"
                checked={exam.source_file_ids.includes(f.id)}
                onChange={() =>
                  setExam({ ...exam, source_file_ids: toggle(exam.source_file_ids, f.id) })
                }
              />
              <span className="truncate">{f.name}</span>
              {f.user_id === null && (
                <span className="text-xs text-muted">{t('library.shared')}</span>
              )}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label={t('exams.title')}
          value={exam.title}
          maxLength={120}
          onChange={(e) => setExam({ ...exam, title: e.target.value })}
        />
        <Field
          label={t('exams.topic')}
          hint={t('exams.topicHint')}
          value={exam.topic ?? ''}
          maxLength={120}
          onChange={(e) => setExam({ ...exam, topic: e.target.value || null })}
        />
        <Field
          label={t('exams.count')}
          hint={t('exams.countHint')}
          type="number"
          min={5}
          max={50}
          value={settings.num_questions}
          onChange={(e) => setSettings({ num_questions: Number(e.target.value) })}
        />
        <Select
          label={t('exams.difficulty')}
          value={settings.difficulty}
          onChange={(e) =>
            setSettings({ difficulty: e.target.value as (typeof DIFFICULTIES)[number] })
          }
        >
          {DIFFICULTIES.map((d) => (
            <option key={d} value={d}>
              {t(`exams.difficulties.${d}`)}
            </option>
          ))}
        </Select>
        <Field
          label={t('exams.timeLimit')}
          hint={t('exams.timeLimitHint')}
          type="number"
          min={5}
          max={180}
          value={settings.time_limit_min ?? ''}
          onChange={(e) =>
            setSettings({ time_limit_min: e.target.value ? Number(e.target.value) : null })
          }
        />
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t('exams.types')}</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {/* Full test: every question type at once (Quizlet-style option card) */}
          <TypeCard
            label={t('exams.fullTest')}
            hint={t('exams.fullTestHint')}
            checked={TYPES.every((x) => (settings.types ?? []).includes(x))}
            onToggle={() =>
              setSettings({
                // A second click on Full test goes back to the default single type
                types: TYPES.every((x) => (settings.types ?? []).includes(x))
                  ? ['multiple_choice']
                  : [...TYPES],
              })
            }
          />
          {TYPES.map((type) => (
            <TypeCard
              key={type}
              label={t(`exams.typeNames.${type}`)}
              hint={type === 'essay' ? t('exams.essayHint') : undefined}
              checked={(settings.types ?? []).includes(type)}
              onToggle={() => {
                const next = toggle(settings.types ?? [], type)
                if (next.length) setSettings({ types: next })
              }}
            />
          ))}
        </div>
      </fieldset>
      {warnings.length > 0 && (
        <ul className="flex flex-col gap-1 rounded-md bg-warn-soft p-3 text-sm text-warn">
          {warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {create.isError && (
        <p role="alert" className="text-sm text-danger">
          {create.error.message}
        </p>
      )}
      <Button
        type="submit"
        className="self-start"
        disabled={create.isPending || exam.source_file_ids.length === 0}
      >
        {create.isPending ? t('exams.generating') : (submitLabel ?? t('exams.create'))}
      </Button>
    </form>
  )
}

/** A whole card that toggles one question type: the box around the name is the click target. */
function TypeCard({
  label,
  hint,
  checked,
  onToggle,
}: {
  label: string
  hint?: string
  checked: boolean
  onToggle: () => void
}) {
  return (
    <label
      className={`pressable flex min-h-14 cursor-pointer flex-col justify-center gap-0.5 rounded-md border px-3 py-2 text-sm has-focus-visible:outline-2 has-focus-visible:outline-(--color-focus) ${
        checked
          ? 'border-accent bg-accent-soft font-medium text-accent'
          : 'border-line bg-surface hover:bg-surface-2'
      }`}
    >
      <input type="checkbox" checked={checked} onChange={onToggle} className="sr-only" />
      <span>{label}</span>
      {hint && <span className="text-xs font-normal text-muted">{hint}</span>}
    </label>
  )
}
