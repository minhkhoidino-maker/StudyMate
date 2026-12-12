import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import { useUpdateStudyPrefs, type StudyPrefs } from '../../api/hooks/planner'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'
import { hhmm } from '../../lib/time'

const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6]

/** Schedule page settings (Q4 answer sheet): study window, rest times, rest days, session
 *  length, max hours a day, class buffer, exam buffer day, spare-room share. Saving replans. */
export function ScheduleSettings({ prefs }: { prefs: StudyPrefs }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateStudyPrefs()
  const [rest, setRest] = useState(
    (prefs.daily_rest_intervals ?? []).map((r) => ({ start: hhmm(r.start), end: hhmm(r.end) })),
  )
  const save = (body: Model<'StudyPreferencesUpdate'>) =>
    update.mutate(body, {
      onSuccess: () => toast(t('schedule.settingsSaved')),
      onError: (e) => toast(errorText(t, e)),
    })
  const wd = new Intl.DateTimeFormat(undefined, { weekday: 'short' })
  const monday = new Date(2024, 0, 1)

  const number = (
    key: keyof Model<'StudyPreferencesUpdate'>,
    label: string,
    hint: string,
    min: number,
    max: number,
    step: number,
    value: number,
  ) => (
    <div className="sm-sch-set-group">
      <label className="sm-sch-set-label" htmlFor={`sp-${key}`}>
        {label}
      </label>
      <input
        id={`sp-${key}`}
        className="sm-sch-input"
        type="number"
        min={min}
        max={max}
        step={step}
        defaultValue={value}
        onBlur={(e) => Number(e.target.value) !== value && save({ [key]: Number(e.target.value) })}
      />
      <div className="sm-sch-set-hint">{hint}</div>
    </div>
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="sm-sch-set-group">
        <span className="sm-sch-set-label">{t('schedule.set.window')}</span>
        <div className="flex items-center gap-2">
          <label className="sm-visually-hidden" htmlFor="sp-start">
            {t('schedule.set.from')}
          </label>
          <input
            id="sp-start"
            className="sm-sch-input"
            type="time"
            defaultValue={prefs.preferred_start ? hhmm(prefs.preferred_start) : '08:00'}
            onBlur={(e) => save({ preferred_start: e.target.value })}
          />
          <span>–</span>
          <label className="sm-visually-hidden" htmlFor="sp-end">
            {t('schedule.set.to')}
          </label>
          <input
            id="sp-end"
            className="sm-sch-input"
            type="time"
            defaultValue={prefs.preferred_end ? hhmm(prefs.preferred_end) : '22:00'}
            onBlur={(e) => save({ preferred_end: e.target.value })}
          />
        </div>
        <div className="sm-sch-set-hint">{t('schedule.set.windowHint')}</div>
      </div>

      <div className="sm-sch-set-group">
        <span className="sm-sch-set-label">{t('schedule.set.restTimes')}</span>
        {rest.map((r, i) => (
          <div key={i} className="mb-1 flex items-center gap-2">
            <input
              className="sm-sch-input"
              type="time"
              aria-label={t('schedule.set.from')}
              value={r.start}
              onChange={(e) =>
                setRest(rest.map((x, j) => (j === i ? { ...x, start: e.target.value } : x)))
              }
            />
            <span>–</span>
            <input
              className="sm-sch-input"
              type="time"
              aria-label={t('schedule.set.to')}
              value={r.end}
              onChange={(e) =>
                setRest(rest.map((x, j) => (j === i ? { ...x, end: e.target.value } : x)))
              }
            />
            <button
              type="button"
              className="sm-sch-btn sm"
              aria-label={t('common.delete')}
              onClick={() => setRest(rest.filter((_, j) => j !== i))}
            >
              ✕
            </button>
          </div>
        ))}
        <div className="flex gap-2">
          <button
            type="button"
            className="sm-sch-btn sm"
            onClick={() => setRest([...rest, { start: '12:00', end: '13:00' }])}
          >
            + {t('schedule.set.addRest')}
          </button>
          <button
            type="button"
            className="sm-sch-btn sm primary"
            onClick={() => save({ daily_rest_intervals: rest })}
          >
            {t('common.save')}
          </button>
        </div>
      </div>

      <div className="sm-sch-set-group">
        <span className="sm-sch-set-label">{t('schedule.set.restDays')}</span>
        <div className="flex flex-wrap gap-1.5">
          {WEEKDAYS.map((d) => {
            const on = prefs.rest_weekdays.includes(d)
            return (
              <button
                key={d}
                type="button"
                aria-pressed={on}
                className={`sm-sch-btn sm ${on ? 'active' : ''}`}
                onClick={() =>
                  save({
                    rest_weekdays: on
                      ? prefs.rest_weekdays.filter((x) => x !== d)
                      : [...prefs.rest_weekdays, d],
                  })
                }
              >
                {wd.format(new Date(monday.getTime() + d * 86_400_000))}
              </button>
            )
          })}
        </div>
        <div className="sm-sch-set-hint">{t('schedule.set.restDaysHint')}</div>
      </div>

      {number(
        'session_minutes',
        t('schedule.set.session'),
        t('schedule.set.sessionHint'),
        15,
        180,
        5,
        prefs.session_minutes,
      )}
      {number(
        'max_hours_per_day',
        t('schedule.set.maxHours'),
        t('schedule.set.maxHoursHint'),
        1,
        16,
        0.5,
        prefs.max_hours_per_day,
      )}
      {number(
        'class_buffer_hours',
        t('schedule.set.classBuffer'),
        t('schedule.set.classBufferHint'),
        0,
        6,
        0.5,
        prefs.class_buffer_hours,
      )}
      {number(
        'buffer_days_before_exam',
        t('schedule.set.examBuffer'),
        t('schedule.set.examBufferHint'),
        0,
        7,
        1,
        prefs.buffer_days_before_exam,
      )}

      <div className="sm-sch-set-group">
        <label className="sm-sch-set-label" htmlFor="sp-spare">
          {t('schedule.set.spare')}: <strong>{Math.round(prefs.spare_share * 100)}%</strong>
        </label>
        <input
          id="sp-spare"
          className="sm-sch-range"
          type="range"
          min={0}
          max={0.5}
          step={0.05}
          defaultValue={prefs.spare_share}
          onMouseUp={(e) => save({ spare_share: Number(e.currentTarget.value) })}
          onKeyUp={(e) => save({ spare_share: Number(e.currentTarget.value) })}
        />
        <div className="sm-sch-set-hint">{t('schedule.set.spareHint')}</div>
      </div>
    </div>
  )
}
