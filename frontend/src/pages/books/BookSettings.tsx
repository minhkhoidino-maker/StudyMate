import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import { useCourses, useUpdateBook, type Book } from '../../api/hooks/books'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'

/** The Book's own settings (Q4 answer sheet): schedule it or not, deadline, Course, the
 *  "AI may not edit" default for new assets, and automatic lecture scheduling. */
export function BookSettings({ book }: { book: Book }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateBook()
  const courses = useCourses()
  const [name, setName] = useState(book.name)
  const [description, setDescription] = useState(book.description)
  const save = (body: Model<'BookUpdate'>) =>
    update.mutate(
      { id: book.id, ...body },
      { onSuccess: () => toast(t('common.savedToast')), onError: (e) => toast(errorText(t, e)) },
    )

  const toggle = (
    key: 'schedule' | 'protected_default' | 'auto_lecture_schedule',
    title: string,
    hint: string,
  ) => (
    <div className="sm-set-card">
      <div className="sm-set-row">
        <div>
          <div className="sm-set-title" id={`bs-${key}`}>
            {title}
          </div>
          <div className="sm-set-sub">{hint}</div>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={book[key]}
          aria-labelledby={`bs-${key}`}
          className={`sm-switch ${book[key] ? 'is-on' : ''}`}
          onClick={() => save({ [key]: !book[key] })}
        />
      </div>
    </div>
  )

  return (
    <div className="sm-set-group">
      <div className="sm-set-card">
        <label className="sm-set-title" htmlFor="bs-name">
          {t('ingest.bookTitle')}
        </label>
        <input
          id="bs-name"
          className="sm-input mt-1.5"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() => name.trim() && name !== book.name && save({ name: name.trim() })}
        />
        <label className="sm-set-title mt-3 block" htmlFor="bs-desc">
          {t('bookSettings.description')}
        </label>
        <textarea
          id="bs-desc"
          className="sm-input mt-1.5"
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          onBlur={() => description !== book.description && save({ description })}
        />
      </div>
      {toggle('schedule', t('book.addToSchedule'), t('book.scheduleOnHint'))}
      <div className="sm-set-card">
        <label className="sm-set-title" htmlFor="bs-deadline">
          {t('book.deadline')}
        </label>
        <input
          id="bs-deadline"
          className="sm-input mt-1.5"
          type="date"
          defaultValue={book.deadline ? book.deadline.slice(0, 10) : ''}
          onChange={(e) =>
            save({
              deadline: e.target.value
                ? new Date(`${e.target.value}T23:59:00`).toISOString()
                : null,
            })
          }
        />
      </div>
      <div className="sm-set-card">
        <label className="sm-set-title" htmlFor="bs-course">
          {t('ingest.course')}
        </label>
        <select
          id="bs-course"
          className="sm-input mt-1.5"
          value={book.course_id}
          onChange={(e) => save({ course_id: Number(e.target.value) })}
        >
          {(courses.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.unsorted ? t('ingest.unsorted') : `${c.code} — ${c.name}`}
            </option>
          ))}
        </select>
      </div>
      {toggle('protected_default', t('bookSettings.protected'), t('bookSettings.protectedHint'))}
      {toggle(
        'auto_lecture_schedule',
        t('bookSettings.autoLecture'),
        t('bookSettings.autoLectureHint'),
      )}
    </div>
  )
}
