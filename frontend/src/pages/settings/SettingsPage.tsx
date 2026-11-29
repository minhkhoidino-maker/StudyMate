import { Download, Plus, RotateCcw, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router'

import { useMe, useUpdateMe } from '../../api/hooks/auth'
import { useNotificationPrefs, useUpdateNotificationPrefs } from '../../api/hooks/notifications'
import {
  exportUrl,
  useChangeEmail,
  useDeleteAccount,
  useStudyPrefs,
  useUpdateStudyPrefs,
} from '../../api/hooks/settings'
import { applyTheme, type Theme } from '../../app/theme'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Segmented, Select, Toggle } from '../../components/ui/Form'
import {
  useChatBackdrop,
  useSceneLevel,
  type SceneLevel,
} from '../../components/aquarium/sceneSettings'
import { Loading } from '../../components/ui/States'
import { TimeInput24 } from '../../components/ui/TimeInput'
import { setLanguage, type Language } from '../../i18n'
import { setTimeFormat, useTimeFormat, type TimeFormat } from '../../lib/dates'
import { SHOW_WHY_KEY } from '../chat/ChatThread'
import { AiKeySection } from './AiKeySection'
import { AiUsageSection } from './AiUsageSection'
import { CoursesSection } from './CoursesSection'
import { errorText } from '../../lib/apiError'

type Tab = 'profile' | 'courses' | 'study' | 'notifications' | 'appearance' | 'ai' | 'privacy'

/** Settings: profile, courses, study, notifications, appearance, own AI key, privacy
 * (SET-01..05, ACC-07, ACC-10, IDEA-005). */
export default function SettingsPage() {
  const { t } = useTranslation()
  // ?tab=<name> opens that section (e.g. ?tab=courses from the task card, ?tab=study from Schedule)
  const tabs: Tab[] = [
    'profile',
    'courses',
    'study',
    'notifications',
    'appearance',
    'ai',
    'privacy',
  ]
  const [params] = useSearchParams()
  const requestedTab = params.get('tab') as Tab | null
  const [tab, setTab] = useState<Tab>(
    requestedTab && tabs.includes(requestedTab) ? requestedTab : 'profile',
  )
  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">{t('pages.settings')}</h1>
      <div className="overflow-x-auto">
        <Segmented<Tab>
          label={t('settings.sections')}
          value={tab}
          onChange={setTab}
          options={tabs.map((x) => ({ value: x, label: t(`settings.tabs.${x}`) }))}
        />
      </div>
      <div className="max-w-2xl">
        {tab === 'profile' && <Profile />}
        {tab === 'courses' && <CoursesSection />}
        {tab === 'study' && <Study />}
        {tab === 'notifications' && <Notifications />}
        {tab === 'appearance' && <Appearance />}
        {tab === 'ai' && (
          <div className="flex flex-col gap-10">
            <AiKeySection />
            <AiUsageSection />
          </div>
        )}
        {tab === 'privacy' && <Privacy />}
      </div>
    </section>
  )
}

function Saved({ show }: { show: boolean }) {
  const { t } = useTranslation()
  return show ? (
    <p role="status" className="text-sm text-ok">
      {t('settings.saved')}
    </p>
  ) : null
}

/** Name, school year, goal, weekly target, email change with password (ACC-07). */
function Profile() {
  const { t } = useTranslation()
  const { data: user } = useMe()
  const update = useUpdateMe()
  const changeEmail = useChangeEmail()
  const [form, setForm] = useState({
    name: user?.name ?? '',
    school_year: user?.school_year ?? '',
    study_goal: user?.study_goal ?? '',
    weekly_target_hours: user?.weekly_target_hours ?? '',
  })
  const [email, setEmail] = useState({ new_email: '', password: '' })
  if (!user) return <Loading />

  async function save(e: FormEvent) {
    e.preventDefault()
    await update.mutateAsync({
      name: form.name.trim(),
      school_year: form.school_year === '' ? null : Number(form.school_year),
      study_goal: form.study_goal || null,
      weekly_target_hours:
        form.weekly_target_hours === '' ? null : Number(form.weekly_target_hours),
    })
  }

  return (
    <div className="flex flex-col gap-8">
      <form onSubmit={save} className="flex flex-col gap-3">
        <Field
          label={t('auth.name')}
          required
          maxLength={80}
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
        <Field
          label={t('settings.schoolYear')}
          type="number"
          min={1}
          max={8}
          value={form.school_year}
          onChange={(e) => setForm({ ...form, school_year: e.target.value })}
        />
        <Field
          label={t('settings.goal')}
          maxLength={200}
          value={form.study_goal}
          onChange={(e) => setForm({ ...form, study_goal: e.target.value })}
        />
        <Field
          label={t('settings.weeklyTarget')}
          hint={t('settings.weeklyTargetHint')}
          type="number"
          min={1}
          max={80}
          value={form.weekly_target_hours}
          onChange={(e) => setForm({ ...form, weekly_target_hours: e.target.value })}
        />
        {update.isError && (
          <p role="alert" className="text-sm text-danger">
            {errorText(t, update.error)}
          </p>
        )}
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={update.isPending}>
            {t('common.save')}
          </Button>
          <Saved show={update.isSuccess} />
        </div>
      </form>
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          try {
            await changeEmail.mutateAsync(email)
            setEmail({ new_email: '', password: '' })
          } catch {
            // shown under the password field from changeEmail.error (E2E-03)
          }
        }}
        className="flex flex-col gap-3 rounded-md bg-surface-2 p-4"
      >
        <p className="font-medium">{t('settings.changeEmail')}</p>
        <p className="text-sm text-muted">{t('settings.currentEmail', { email: user.email })}</p>
        <Field
          label={t('settings.newEmail')}
          type="email"
          required
          autoComplete="email"
          value={email.new_email}
          onChange={(e) => setEmail({ ...email, new_email: e.target.value })}
        />
        <Field
          label={t('auth.password')}
          type="password"
          required
          autoComplete="current-password"
          value={email.password}
          onChange={(e) => setEmail({ ...email, password: e.target.value })}
          error={changeEmail.isError ? errorText(t, changeEmail.error) : undefined}
        />
        <div className="flex items-center gap-3">
          <Button type="submit" variant="secondary" disabled={changeEmail.isPending}>
            {t('settings.changeEmail')}
          </Button>
          <Saved show={changeEmail.isSuccess} />
        </div>
      </form>
    </div>
  )
}

/** Planner inputs, all validated by the server (SET-02). */
function Study() {
  const { t } = useTranslation()
  const { data } = useStudyPrefs()
  const update = useUpdateStudyPrefs()
  const [form, setForm] = useState<Record<string, string> | null>(null)
  const [restIntervals, setRestIntervals] = useState<Array<{ start: string; end: string }> | null>(
    null,
  )

  if (!data) return <Loading />

  const defaultIntervals = [
    { start: '11:00', end: '13:00' },
    { start: '17:00', end: '19:00' },
  ]

  const snappedBreak = Math.min(30, Math.max(0, Math.round(data.break_minutes / 15) * 15))
  const values = form ?? {
    session_minutes: String(data.session_minutes),
    max_hours_per_day: String(data.max_hours_per_day),
    break_minutes: String(snappedBreak),
    buffer_days_before_exam: String(data.buffer_days_before_exam),
    class_buffer_hours: String(data.class_buffer_hours ?? 2.0),
    preferred_start: data.preferred_start?.slice(0, 5) ?? '',
    preferred_end: data.preferred_end?.slice(0, 5) ?? '',
  }

  const intervals: Array<{ start: string; end: string }> =
    restIntervals ??
    data.daily_rest_intervals?.map((r) => ({
      start: r.start.slice(0, 5),
      end: r.end.slice(0, 5),
    })) ??
    defaultIntervals

  const set = (k: string, v: string) => setForm({ ...values, [k]: v })

  const updateInterval = (index: number, field: 'start' | 'end', val: string) => {
    const updated = intervals.map((item, i) => (i === index ? { ...item, [field]: val } : item))
    setRestIntervals(updated)
  }

  const addInterval = () => {
    setRestIntervals([...intervals, { start: '12:00', end: '13:00' }])
  }

  const removeInterval = (index: number) => {
    setRestIntervals(intervals.filter((_, i) => i !== index))
  }

  const resetIntervals = () => {
    setRestIntervals(defaultIntervals)
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">{t('settings.studyIntro')}</p>
      <form
        onSubmit={async (e) => {
        e.preventDefault()
        await update.mutateAsync({
          session_minutes: Number(values.session_minutes),
          max_hours_per_day: Number(values.max_hours_per_day),
          break_minutes: Number(values.break_minutes),
          buffer_days_before_exam: Number(values.buffer_days_before_exam),
          class_buffer_hours: Number(values.class_buffer_hours),
          preferred_start: values.preferred_start ? `${values.preferred_start}:00` : null,
          preferred_end: values.preferred_end ? `${values.preferred_end}:00` : null,
          daily_rest_intervals: intervals.map((r) => ({
            start: r.start.length === 5 ? `${r.start}:00` : r.start,
            end: r.end.length === 5 ? `${r.end}:00` : r.end,
          })),
        })
      }}
      className="grid gap-4 sm:grid-cols-2"
    >
      <Field
        label={t('settings.sessionLength')}
        hint={t('settings.sessionLengthHint')}
        type="number"
        min={30}
        max={120}
        step={15}
        value={values.session_minutes}
        onChange={(e) => set('session_minutes', e.target.value)}
      />
      <Field
        label={t('settings.maxHours')}
        hint={t('settings.maxHoursHint')}
        type="number"
        min={0.5}
        max={10}
        step={0.5}
        value={values.max_hours_per_day}
        onChange={(e) => set('max_hours_per_day', e.target.value)}
      />
      <Select
        label={t('settings.breakMinutes')}
        hint={t('settings.breakHint')}
        value={values.break_minutes}
        onChange={(e) => set('break_minutes', e.target.value)}
      >
        <option value="0">0</option>
        <option value="15">15</option>
        <option value="30">30</option>
      </Select>
      <Field
        label={t('settings.bufferDays')}
        hint={t('settings.bufferHint')}
        type="number"
        min={0}
        max={3}
        value={values.buffer_days_before_exam}
        onChange={(e) => set('buffer_days_before_exam', e.target.value)}
      />
      <Field
        label={t('settings.classBuffer')}
        hint={t('settings.classBufferHint')}
        type="number"
        min={0}
        max={6}
        step={0.5}
        value={values.class_buffer_hours}
        onChange={(e) => set('class_buffer_hours', e.target.value)}
      />
      <div className="grid grid-cols-2 gap-2">
        <TimeInput24
          label={t('settings.preferredStart')}
          minuteStep={15}
          allowEmpty
          value={values.preferred_start}
          onChange={(v) => set('preferred_start', v)}
        />
        <TimeInput24
          label={t('settings.preferredEnd')}
          minuteStep={15}
          allowEmpty
          value={values.preferred_end}
          onChange={(v) => set('preferred_end', v)}
        />
      </div>

      <div className="flex flex-col gap-3 rounded-lg border border-line bg-surface/50 p-4 sm:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-medium text-ink">{t('settings.restIntervals')}</h3>
            <p className="text-xs text-muted">{t('settings.restIntervalsHint')}</p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              className="!h-8 px-2.5 text-xs"
              onClick={resetIntervals}
              title={t('settings.resetRestIntervals')}
            >
              <RotateCcw className="size-3.5" />
              <span>{t('settings.resetRestIntervals')}</span>
            </Button>
            <Button
              type="button"
              variant="secondary"
              className="!h-8 px-2.5 text-xs"
              onClick={addInterval}
            >
              <Plus className="size-3.5" />
              <span>{t('settings.addRestInterval')}</span>
            </Button>
          </div>
        </div>

        {intervals.length === 0 ? (
          <p className="py-2 text-sm italic text-muted">{t('settings.noRestIntervals')}</p>
        ) : (
          <div className="flex flex-col gap-2">
            {intervals.map((interval, idx) => (
              <div
                key={idx}
                className="flex flex-wrap items-center gap-3 rounded-md border border-line bg-surface p-2"
              >
                <div className="flex flex-1 items-center gap-2">
                  <span className="text-xs font-medium text-muted">{t('settings.restStart')}:</span>
                  <TimeInput24
                    required
                    minuteStep={5}
                    aria-label={t('settings.restStart')}
                    value={interval.start}
                    onChange={(v) => updateInterval(idx, 'start', v)}
                    selectClassName="!h-9 text-sm"
                  />
                </div>
                <div className="flex flex-1 items-center gap-2">
                  <span className="text-xs font-medium text-muted">{t('settings.restEnd')}:</span>
                  <TimeInput24
                    required
                    minuteStep={5}
                    aria-label={t('settings.restEnd')}
                    value={interval.end}
                    onChange={(v) => updateInterval(idx, 'end', v)}
                    selectClassName="!h-9 text-sm"
                  />
                </div>
                <button
                  type="button"
                  className="pressable grid size-9 shrink-0 place-items-center rounded-md text-danger hover:bg-danger/10"
                  aria-label={t('settings.removeRestInterval')}
                  title={t('settings.removeRestInterval')}
                  onClick={() => removeInterval(idx)}
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {update.isError && (
        <p role="alert" className="text-sm text-danger sm:col-span-2">
          {errorText(t, update.error)}
        </p>
      )}
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" disabled={update.isPending}>
          {t('common.save')}
        </Button>
        <Saved show={update.isSuccess} />
      </div>
    </form>
    </div>
  )
}

/** Toggles per type, lead time, browser permission (SET-04, NTF-01, NTF-04). */
function Notifications() {
  const { t } = useTranslation()
  const { data } = useNotificationPrefs()
  const update = useUpdateNotificationPrefs()
  const [permission, setPermission] = useState(
    typeof Notification === 'undefined' ? 'unsupported' : Notification.permission,
  )
  if (!data) return <Loading />
  return (
    <div className="flex flex-col gap-2">
      <Toggle
        label={t('settings.sessionReminder')}
        checked={data.session_reminder}
        onChange={(v) => update.mutate({ session_reminder: v })}
      />
      <Toggle
        label={t('settings.deadlineAlert')}
        hint={t('settings.deadlineAlertHint')}
        checked={data.deadline_alert}
        onChange={(v) => update.mutate({ deadline_alert: v })}
      />
      <label className="flex items-center justify-between gap-4 py-2">
        <span className="font-medium">{t('settings.leadTime')}</span>
        <select
          value={data.reminder_lead_minutes}
          onChange={(e) => update.mutate({ reminder_lead_minutes: Number(e.target.value) })}
          className="h-10 rounded-md border border-line bg-surface px-3"
        >
          {[5, 10, 15, 30, 60].map((m) => (
            <option key={m} value={m}>
              {t('settings.minutes', { count: m })}
            </option>
          ))}
        </select>
      </label>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-surface-2 p-4">
        <p className="text-sm">{t(`settings.browser.${permission}`)}</p>
        {permission === 'default' && (
          <Button
            variant="secondary"
            onClick={async () => setPermission(await Notification.requestPermission())}
          >
            {t('settings.allowBrowser')}
          </Button>
        )}
      </div>
    </div>
  )
}

/** Light / dark / system and vi / en (SET-03). */
function Appearance() {
  const { t, i18n } = useTranslation()
  const { data: user } = useMe()
  const update = useUpdateMe()
  const timeFormat = useTimeFormat()
  const [sceneLevel, setSceneLevel] = useSceneLevel()
  const [chatBackdrop, setChatBackdrop] = useChatBackdrop()
  if (!user) return <Loading />
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('settings.theme')}</p>
        <Segmented<Theme>
          label={t('settings.theme')}
          value={user.theme}
          onChange={(theme) => {
            applyTheme(theme)
            update.mutate({ theme })
          }}
          options={(['light', 'dark', 'system'] as const).map((x) => ({
            value: x,
            label: t(`settings.themes.${x}`),
          }))}
        />
      </div>
      {/* SET-07 aquarium scenes: a pause control for the decorative layer (WCAG 2.2.2) */}
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('settings.scenes')}</p>
        <Segmented<SceneLevel>
          label={t('settings.scenes')}
          value={sceneLevel}
          onChange={setSceneLevel}
          options={(['lively', 'calm', 'off'] as const).map((x) => ({
            value: x,
            label: t(`settings.sceneLevels.${x}`),
          }))}
        />
        <p className="text-sm text-muted">{t('settings.scenesHint')}</p>
        <Toggle
          label={t('settings.chatBackdrop')}
          hint={t('settings.chatBackdropHint')}
          checked={chatBackdrop}
          onChange={setChatBackdrop}
        />
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('settings.language')}</p>
        <Segmented<Language>
          label={t('settings.language')}
          value={(i18n.language as Language) ?? user.language}
          onChange={(language) => {
            setLanguage(language)
            update.mutate({ language })
          }}
          options={[
            { value: 'vi', label: 'Tiếng Việt' },
            { value: 'en', label: 'English' },
          ]}
        />
        <p className="text-sm text-muted">{t('settings.replyLanguage')}</p>
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('settings.timeFormat')}</p>
        <Segmented<TimeFormat>
          label={t('settings.timeFormat')}
          value={timeFormat}
          onChange={setTimeFormat}
          options={(['24h', '12h'] as const).map((x) => ({
            value: x,
            label: t(`settings.timeFormats.${x}`),
          }))}
        />
      </div>
    </div>
  )
}

/** What is sent to the AI, history toggle, export and delete (SET-05, ACC-10). */
function Privacy() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data: user } = useMe()
  const update = useUpdateMe()
  const remove = useDeleteAccount()
  const [confirm, setConfirm] = useState('')
  const [showWhy, setShowWhy] = useState(() => {
    try {
      return localStorage.getItem(SHOW_WHY_KEY) !== '0'
    } catch {
      return true
    }
  })
  if (!user) return <Loading />
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2 rounded-md bg-surface-2 p-4">
        <p className="font-medium">{t('settings.aiDataTitle')}</p>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted">
          <li>{t('settings.aiData1')}</li>
          <li>{t('settings.aiData2')}</li>
          <li>{t('settings.aiData3')}</li>
          <li>{t('settings.aiData4')}</li>
        </ul>
      </div>
      <div>
        <Toggle
          label={t('settings.saveHistory')}
          hint={t('settings.saveHistoryHint')}
          checked={user.save_chat_history ?? true}
          onChange={(v) => update.mutate({ save_chat_history: v })}
        />
        <Toggle
          label={t('settings.showWhy')}
          hint={t('settings.showWhyHint')}
          checked={showWhy}
          onChange={(v) => {
            setShowWhy(v)
            try {
              localStorage.setItem(SHOW_WHY_KEY, v ? '1' : '0')
            } catch {
              // storage blocked
            }
          }}
        />
      </div>
      <div className="flex flex-col gap-2">
        <p className="font-medium">{t('settings.exportTitle')}</p>
        <p className="text-sm text-muted">{t('settings.exportBody')}</p>
        <a
          href={exportUrl}
          className="pressable inline-flex h-10 w-fit items-center gap-2 rounded-md bg-surface-2 px-4 text-sm font-medium hover:bg-surface-3"
        >
          <Download size={16} strokeWidth={1.5} aria-hidden />
          {t('settings.export')}
        </a>
      </div>
      {!user.is_demo && (
        <form
          onSubmit={async (e) => {
            e.preventDefault()
            await remove.mutateAsync({ confirm })
            navigate('/', { replace: true })
          }}
          className="flex flex-col gap-3 rounded-md bg-danger-soft p-4"
        >
          <p className="font-medium text-danger">{t('settings.deleteTitle')}</p>
          <p className="text-sm">{t('settings.deleteBody')}</p>
          <Field
            label={t('settings.deleteConfirm')}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            autoComplete="off"
          />
          {remove.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, remove.error)}
            </p>
          )}
          <Button
            type="submit"
            className="self-start"
            disabled={confirm !== 'DELETE' || remove.isPending}
          >
            {t('settings.deleteButton')}
          </Button>
        </form>
      )}
    </div>
  )
}
