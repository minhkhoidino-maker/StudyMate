import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { api, type Model } from '../../api/client'
import { useCreateCourse } from '../../api/hooks/books'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'

const EXAMPLE =
  'weekday,start,end,course,room\nMon,07:30,09:30,CSC10014 Computational Thinking,B204\nWed,13:00,15:00,MTH00012 Calculus II,C101'

/**
 * Import the class timetable (D18): pasted CSV rows become lesson hours, and the Courses they
 * name are made or reused. One Course can also be added by hand.
 */
export function TimetableModal({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const qc = useQueryClient()
  const createCourse = useCreateCourse()
  const [mode, setMode] = useState<'csv' | 'one'>('csv')
  const [csv, setCsv] = useState('')
  const [course, setCourse] = useState({ code: '', name: '', credits: 3, color: '#E86F24' })
  const ref = useRef<HTMLDivElement>(null)
  const importTt = useMutation({
    mutationFn: (body: Model<'TimetableImport'>) =>
      api<Model<'TimetableImportResult'>>('/timetable', { method: 'POST', body }),
    onSuccess: () => {
      for (const k of ['courses', 'free-slots', 'today', 'plan', 'sessions', 'tasks']) {
        void qc.invalidateQueries({ queryKey: [k] })
      }
    },
  })

  useEffect(() => {
    ref.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  function submit(e: FormEvent) {
    e.preventDefault()
    if (mode === 'csv') {
      importTt.mutate(
        { rows: [], csv },
        {
          onSuccess: (r) => {
            toast(
              t('timetable.done', {
                slots: r.slots.length,
                made: r.created_courses.length,
                reused: r.reused_courses.length,
              }),
            )
            onClose()
          },
          onError: (err) => toast(errorText(t, err)),
        },
      )
    } else {
      createCourse.mutate(
        { ...course, code: course.code.trim().toUpperCase(), name: course.name.trim() },
        {
          onSuccess: (c) => {
            toast(t('timetable.courseMade', { name: c.name }))
            onClose()
          },
          onError: (err) => toast(errorText(t, err)),
        },
      )
    }
  }

  return (
    <div className="sm-modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="sm-ingest-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="tt-title"
        ref={ref}
        tabIndex={-1}
      >
        <div className="sm-ingest-header">
          <div>
            <h2 className="sm-ingest-title" id="tt-title">
              {t('timetable.title')} <em>{t('timetable.titleEm')}</em>
            </h2>
            <div className="sm-set-sub">{t('timetable.subtitle')}</div>
          </div>
          <button
            type="button"
            className="sm-dash-icon-btn"
            aria-label={t('common.close')}
            onClick={onClose}
          >
            <X size={14} aria-hidden />
          </button>
        </div>
        <div className="sm-ingest-tabs" role="tablist">
          {(['csv', 'one'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              className={`sm-ingest-tab ${mode === m ? 'is-active' : ''}`}
              onClick={() => setMode(m)}
            >
              {t(`timetable.mode.${m}`)}
            </button>
          ))}
        </div>
        <form onSubmit={submit}>
          {mode === 'csv' ? (
            <>
              <div className="sm-preview-box">
                <div className="sm-set-sub">{t('timetable.csvHint')}</div>
                <button type="button" className="sm-seg-pill mt-2" onClick={() => setCsv(EXAMPLE)}>
                  {t('timetable.useExample')}
                </button>
              </div>
              <div className="sm-field">
                <label className="sm-label" htmlFor="tt-csv">
                  {t('timetable.csv')}
                </label>
                <textarea
                  id="tt-csv"
                  className="sm-input font-mono text-xs"
                  rows={7}
                  value={csv}
                  onChange={(e) => setCsv(e.target.value)}
                  placeholder={EXAMPLE}
                />
              </div>
            </>
          ) : (
            <>
              <div className="sm-row-2 sm-field">
                <div>
                  <label className="sm-label" htmlFor="tt-code">
                    {t('timetable.code')}
                  </label>
                  <input
                    id="tt-code"
                    className="sm-input"
                    required
                    value={course.code}
                    onChange={(e) => setCourse({ ...course, code: e.target.value })}
                    placeholder="CSC10014"
                  />
                </div>
                <div>
                  <label className="sm-label" htmlFor="tt-credits">
                    {t('courses.creditsTitle')}
                  </label>
                  <input
                    id="tt-credits"
                    className="sm-input"
                    type="number"
                    min={0}
                    max={10}
                    value={course.credits}
                    onChange={(e) => setCourse({ ...course, credits: Number(e.target.value) })}
                  />
                </div>
              </div>
              <div className="sm-field">
                <label className="sm-label" htmlFor="tt-name">
                  {t('timetable.name')}
                </label>
                <input
                  id="tt-name"
                  className="sm-input"
                  required
                  value={course.name}
                  onChange={(e) => setCourse({ ...course, name: e.target.value })}
                />
              </div>
              <div className="sm-field">
                <label className="sm-label" htmlFor="tt-color">
                  {t('courses.color')}
                </label>
                <input
                  id="tt-color"
                  className="sm-input h-9 p-1"
                  type="color"
                  value={course.color}
                  onChange={(e) => setCourse({ ...course, color: e.target.value })}
                />
              </div>
            </>
          )}
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" className="sm-btn-secondary" onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button
              type="submit"
              className="sm-btn-primary"
              disabled={
                importTt.isPending ||
                createCourse.isPending ||
                (mode === 'csv' ? !csv.trim() : !course.code.trim() || !course.name.trim())
              }
            >
              <Plus size={12} aria-hidden />{' '}
              {mode === 'csv' ? t('timetable.import') : t('timetable.create')}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
