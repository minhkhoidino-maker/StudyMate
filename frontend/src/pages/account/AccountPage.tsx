import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bot, Download, KeyRound, LogOut, Palette, Shield, Trash2, User } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { api, type Model } from '../../api/client'
import { useMe, useSignOut, useUpdateMe, type User as UserT } from '../../api/hooks/auth'
import { usePageSettings, useShell } from '../../app/shellContext'
import { applyTheme } from '../../app/theme'
import { Loading } from '../../components/ui/States'
import { setLanguage } from '../../i18n'
import { errorText } from '../../lib/apiError'
import '../../styles/modules/account.css'

type Tab = 'profile' | 'appearance' | 'ai' | 'privacy'

/** The account-wide Settings page (Q4): profile, appearance & language, AI key & usage with the
 *  No-AI switch, privacy. Page-specific settings live on each page's own drawer. */
export default function AccountPage() {
  const { t } = useTranslation()
  const me = useMe()
  const [tab, setTab] = useState<Tab>('profile')
  usePageSettings(t('nav.account'), <p className="sm-set-sub">{t('account.drawerHint')}</p>)
  if (!me.data) return <Loading />
  const icons = { profile: User, appearance: Palette, ai: KeyRound, privacy: Shield }
  return (
    <div className="mx-auto flex max-w-[820px] flex-col gap-3 pt-2">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <div className="text-[10.5px] font-bold tracking-[0.08em] text-muted uppercase">
            {t('account.kicker')}
          </div>
          <h1 className="serif-display text-xl text-ink">{t('account.title')}</h1>
        </div>
        <span className={`sm-dash-pill ${me.data.ai_enabled ? 'sage' : 'amber'}`}>
          <Bot size={11} aria-hidden />{' '}
          {me.data.ai_enabled ? t('account.aiOn') : t('account.aiOff')}
        </span>
      </div>
      <div className="flex flex-wrap gap-2 border-b border-line pb-2" role="tablist">
        {(Object.keys(icons) as Tab[]).map((k) => {
          const Icon = icons[k]
          return (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              className={`sm-pill-btn ${tab === k ? 'is-primary' : ''}`}
              onClick={() => setTab(k)}
            >
              <Icon size={13} aria-hidden /> {t(`account.tab.${k}`)}
            </button>
          )
        })}
      </div>
      {tab === 'profile' && <Profile user={me.data} />}
      {tab === 'appearance' && <Appearance user={me.data} />}
      {tab === 'ai' && <AiSection user={me.data} />}
      {tab === 'privacy' && <Privacy user={me.data} />}
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="sm-ac-card">
      <h2 className="sm-ac-card-title">{title}</h2>
      {children}
    </section>
  )
}

function Profile({ user }: { user: UserT }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const update = useUpdateMe()
  const qc = useQueryClient()
  const [form, setForm] = useState({
    name: user.name,
    school_year: user.school_year ?? '',
    study_goal: user.study_goal ?? '',
    weekly_target_hours: user.weekly_target_hours ?? '',
  })
  const [email, setEmail] = useState({ new_email: '', password: '' })
  const changeEmail = useMutation({
    mutationFn: (body: Model<'EmailChange'>) => api<UserT>('/auth/email', { method: 'POST', body }),
    onSuccess: (u) => qc.setQueryData(['me'], u),
  })

  function save(e: FormEvent) {
    e.preventDefault()
    update.mutate(
      {
        name: form.name.trim(),
        school_year: form.school_year === '' ? null : Number(form.school_year),
        study_goal: form.study_goal || null,
        weekly_target_hours:
          form.weekly_target_hours === '' ? null : Number(form.weekly_target_hours),
      },
      {
        onSuccess: () => toast(t('common.savedToast')),
        onError: (err) => toast(errorText(t, err)),
      },
    )
  }

  return (
    <>
      <Section title={t('account.profile')}>
        <div className="sm-ac-profile-hero">
          <span className="sm-ac-avatar">
            {user.name
              .split(' ')
              .map((p) => p[0])
              .join('')
              .slice(0, 2)
              .toUpperCase()}
          </span>
          <div>
            <strong className="text-ink">{user.name}</strong>
            <div className="sm-ac-muted">{user.email}</div>
          </div>
        </div>
        <form className="sm-ac-form" onSubmit={save}>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="sm-ac-field">
              {t('auth.name')}
              <input
                className="sm-input"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </label>
            <label className="sm-ac-field">
              {t('account.schoolYear')}
              <input
                className="sm-input"
                type="number"
                min={1}
                max={20}
                value={form.school_year}
                onChange={(e) => setForm({ ...form, school_year: e.target.value })}
              />
            </label>
            <label className="sm-ac-field">
              {t('account.goal')}
              <input
                className="sm-input"
                value={form.study_goal}
                onChange={(e) => setForm({ ...form, study_goal: e.target.value })}
              />
            </label>
            <label className="sm-ac-field">
              {t('account.weeklyHours')}
              <input
                className="sm-input"
                type="number"
                min={0}
                max={80}
                step={0.5}
                value={form.weekly_target_hours}
                onChange={(e) => setForm({ ...form, weekly_target_hours: e.target.value })}
              />
            </label>
            <label className="sm-ac-field">
              {t('butler.level')}
              <select
                className="sm-input"
                value={user.learner_level ?? ''}
                onChange={(e) =>
                  update.mutate({
                    learner_level: (e.target.value || null) as Model<'LearnerLevel'> | null,
                  })
                }
              >
                <option value="">{t('account.levelAuto')}</option>
                {(['primary', 'middle', 'high', 'university'] as const).map((l) => (
                  <option key={l} value={l}>
                    {t(`levels.${l}`)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="sm-ac-actions">
            <button type="submit" className="sm-ac-btn-primary" disabled={update.isPending}>
              {t('account.saveProfile')}
            </button>
          </div>
        </form>
      </Section>
      <Section title={t('account.changeEmail')}>
        <form
          className="sm-ac-form"
          onSubmit={(e) => {
            e.preventDefault()
            changeEmail.mutate(email, {
              onSuccess: () => {
                setEmail({ new_email: '', password: '' })
                toast(t('account.emailChanged'))
              },
              onError: (err) => toast(errorText(t, err)),
            })
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="sm-ac-field">
              {t('account.newEmail')}
              <input
                className="sm-input"
                type="email"
                required
                autoComplete="email"
                value={email.new_email}
                onChange={(e) => setEmail({ ...email, new_email: e.target.value })}
              />
            </label>
            <label className="sm-ac-field">
              {t('account.currentPassword')}
              <input
                className="sm-input"
                type="password"
                required
                autoComplete="current-password"
                value={email.password}
                onChange={(e) => setEmail({ ...email, password: e.target.value })}
              />
            </label>
          </div>
          <div className="sm-ac-actions">
            <button type="submit" className="sm-ac-btn-primary" disabled={changeEmail.isPending}>
              {t('account.changeEmail')}
            </button>
          </div>
        </form>
      </Section>
    </>
  )
}

function Appearance({ user }: { user: UserT }) {
  const { t } = useTranslation()
  const update = useUpdateMe()
  return (
    <Section title={t('account.appearance')}>
      <div className="sm-ac-field">
        {t('account.theme')}
        <div className="sm-set-seg" role="radiogroup" aria-label={t('account.theme')}>
          {(['light', 'dark', 'system'] as const).map((th) => (
            <button
              key={th}
              type="button"
              role="radio"
              aria-checked={user.theme === th}
              className={user.theme === th ? 'is-active' : ''}
              onClick={() => {
                applyTheme(th)
                update.mutate({ theme: th })
              }}
            >
              {t(`account.themes.${th}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="sm-ac-field mt-3">
        {t('account.language')}
        <div className="sm-set-seg" role="radiogroup" aria-label={t('account.language')}>
          {(['vi', 'en'] as const).map((l) => (
            <button
              key={l}
              type="button"
              role="radio"
              aria-checked={user.language === l}
              className={user.language === l ? 'is-active' : ''}
              onClick={() => {
                setLanguage(l)
                update.mutate({ language: l })
              }}
            >
              {l === 'vi' ? 'Tiếng Việt' : 'English'}
            </button>
          ))}
        </div>
      </div>
    </Section>
  )
}

function AiSection({ user }: { user: UserT }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const qc = useQueryClient()
  const update = useUpdateMe()
  const key = useQuery({
    queryKey: ['ai-key'],
    queryFn: () => api<Model<'AiKeyPublic'> | null>('/settings/ai-key'),
  })
  const usage = useQuery({
    queryKey: ['ai-usage'],
    queryFn: () => api<Model<'AiUsage'>>('/settings/ai-usage'),
  })
  const [form, setForm] = useState<{ provider: Model<'AiKeyProvider'>; api_key: string }>({
    provider: 'gemini',
    api_key: '',
  })
  const setKey = useMutation({
    mutationFn: (body: Model<'AiKeyCreate'>) =>
      api<Model<'AiKeyPublic'>>('/settings/ai-key', { method: 'PUT', body }),
    onSuccess: (k) => qc.setQueryData(['ai-key'], k),
  })
  const removeKey = useMutation({
    mutationFn: () => api<void>('/settings/ai-key', { method: 'DELETE' }),
    onSuccess: () => qc.setQueryData(['ai-key'], null),
  })
  const test = useMutation({
    mutationFn: () => api<Model<'AiKeyPublic'>>('/settings/ai-key/test', { method: 'POST' }),
    onSuccess: (k) => qc.setQueryData(['ai-key'], k),
  })
  const setModel = useMutation({
    mutationFn: (model: string) =>
      api<Model<'AiKeyPublic'>>('/settings/ai-key', { method: 'PATCH', body: { model } }),
    onSuccess: (k) => qc.setQueryData(['ai-key'], k),
  })

  return (
    <>
      <Section title={t('account.noAiTitle')}>
        <label className="sm-toggle-row">
          <span>
            <strong>{t('account.noAi')}</strong>
            <span className="sm-ac-muted block">{t('account.noAiHint')}</span>
          </span>
          <input
            type="checkbox"
            className="sm-switch"
            checked={!user.ai_enabled}
            onChange={(e) => update.mutate({ ai_enabled: !e.target.checked })}
          />
        </label>
      </Section>
      <Section title={t('account.key')}>
        {key.data ? (
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="sm-dash-pill">{key.data.provider}</span>
              <span className="sm-ac-muted">{key.data.key_hint}</span>
              <span className={`sm-dash-pill ${key.data.status === 'ok' ? 'sage' : 'rust'}`}>
                {key.data.status === 'ok' ? t('account.keyOk') : t('account.keyFailed')}
              </span>
            </div>
            {key.data.message && <div className="sm-ac-muted">{key.data.message}</div>}
            <label className="sm-ac-field">
              {t('account.model')}
              <select
                className="sm-input"
                value={key.data.model}
                onChange={(e) => setModel.mutate(e.target.value)}
              >
                {key.data.models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.id}
                  </option>
                ))}
              </select>
            </label>
            <div className="sm-ac-actions">
              <button
                type="button"
                className="sm-pill-btn"
                disabled={test.isPending}
                onClick={() => test.mutate()}
              >
                {t('account.testKey')}
              </button>
              <button type="button" className="sm-pill-btn" onClick={() => removeKey.mutate()}>
                <Trash2 size={12} aria-hidden /> {t('account.removeKey')}
              </button>
            </div>
          </div>
        ) : (
          <form
            className="sm-ac-form"
            onSubmit={(e) => {
              e.preventDefault()
              setKey.mutate(
                { ...form, model: null },
                {
                  onSuccess: () => setForm({ ...form, api_key: '' }),
                  onError: (err) => toast(errorText(t, err)),
                },
              )
            }}
          >
            <p className="sm-ac-muted">{t('account.keyHint')}</p>
            <div className="grid gap-3 sm:grid-cols-[160px_1fr]">
              <label className="sm-ac-field">
                {t('account.provider')}
                <select
                  className="sm-input"
                  value={form.provider}
                  onChange={(e) =>
                    setForm({ ...form, provider: e.target.value as Model<'AiKeyProvider'> })
                  }
                >
                  {(
                    [
                      'anthropic',
                      'gemini',
                      'openai',
                      'openrouter',
                      'groq',
                      'mistral',
                      'deepseek',
                    ] as const
                  ).map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </label>
              <label className="sm-ac-field">
                {t('account.apiKey')}
                <input
                  className="sm-input"
                  type="password"
                  autoComplete="off"
                  required
                  value={form.api_key}
                  onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                />
              </label>
            </div>
            <div className="sm-ac-actions">
              <button type="submit" className="sm-ac-btn-primary" disabled={setKey.isPending}>
                {t('account.saveKey')}
              </button>
            </div>
          </form>
        )}
      </Section>
      <Section title={t('account.usage')}>
        {usage.data ? (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="text-muted">
                <th className="py-1">{t('account.feature')}</th>
                <th>{t('account.requestsToday')}</th>
                <th>{t('account.requestsWeek')}</th>
              </tr>
            </thead>
            <tbody>
              {usage.data.last_7_days_by_feature.map((f) => (
                <tr key={f.feature} className="border-t border-line-soft">
                  <td className="py-1">{f.feature}</td>
                  <td>
                    {usage.data!.today_by_feature.find((x) => x.feature === f.feature)?.requests ??
                      0}
                  </td>
                  <td>{f.requests}</td>
                </tr>
              ))}
              {usage.data.last_7_days_by_feature.length === 0 && (
                <tr>
                  <td colSpan={3} className="py-2 text-muted">
                    {t('account.noUsage')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        ) : (
          <Loading />
        )}
      </Section>
    </>
  )
}

function Privacy({ user }: { user: UserT }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const update = useUpdateMe()
  const signOut = useSignOut()
  const storage = useQuery({
    queryKey: ['storage'],
    queryFn: () => api<Model<'StorageUsage'>>('/storage'),
  })
  const [confirm, setConfirm] = useState('')
  const remove = useMutation({
    mutationFn: () => api<void>('/account/delete', { method: 'POST', body: { confirm } }),
  })
  useEffect(() => setConfirm(''), [])
  const mb = (b: number) => (b / 1_048_576).toFixed(1)

  return (
    <>
      <Section title={t('account.privacy')}>
        <label className="sm-toggle-row">
          <span>
            <strong>{t('account.saveChats')}</strong>
            <span className="sm-ac-muted block">{t('account.saveChatsHint')}</span>
          </span>
          <input
            type="checkbox"
            className="sm-switch"
            checked={user.save_chat_history}
            onChange={(e) => update.mutate({ save_chat_history: e.target.checked })}
          />
        </label>
        {storage.data && (
          <p className="sm-ac-muted mt-2">
            {t('account.storage', {
              used: mb(storage.data.used_bytes),
              limit: mb(storage.data.limit_bytes),
            })}
          </p>
        )}
        <div className="sm-ac-actions">
          <a className="sm-pill-btn" href="/api/v1/account/export" download>
            <Download size={12} aria-hidden /> {t('account.export')}
          </a>
          <button
            type="button"
            className="sm-pill-btn"
            onClick={() =>
              signOut.mutate(undefined, { onSettled: () => navigate('/signin', { replace: true }) })
            }
          >
            <LogOut size={12} aria-hidden /> {t('auth.signOut')}
          </button>
        </div>
      </Section>
      <Section title={t('account.delete')}>
        <p className="sm-ac-muted">{t('account.deleteHint')}</p>
        <form
          className="sm-ac-form"
          onSubmit={(e) => {
            e.preventDefault()
            remove.mutate(undefined, {
              onSuccess: () => {
                signOut.mutate()
                navigate('/signin', { replace: true })
              },
              onError: (err) => toast(errorText(t, err)),
            })
          }}
        >
          <label className="sm-ac-field">
            {t('account.typeDelete')}
            <input
              className="sm-input"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </label>
          <div className="sm-ac-actions">
            <button
              type="submit"
              className="sm-pill-btn border-bad text-bad"
              disabled={confirm !== 'DELETE' || remove.isPending}
            >
              <Trash2 size={12} aria-hidden /> {t('account.deleteButton')}
            </button>
          </div>
        </form>
      </Section>
    </>
  )
}
