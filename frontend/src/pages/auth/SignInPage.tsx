import { BookOpen } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { useMe, useSignIn } from '../../api/hooks/auth'
import { setLanguage } from '../../i18n'
import { errorText } from '../../lib/apiError'

/** The studio's front door: wordmark, a short promise, and the form. */
export function AuthFrame({ title, children }: { title: string; children: React.ReactNode }) {
  const { t, i18n } = useTranslation()
  return (
    <div className="sm-auth">
      <div className="sm-auth-card">
        <div className="mb-5 flex items-center justify-between">
          <span className="flex items-center gap-2">
            <span className="brand-icon" aria-hidden>
              <BookOpen size={14} />
            </span>
            <span className="brand-wordmark">StudyMate</span>
          </span>
          <button
            type="button"
            className="sm-pill-btn"
            onClick={() => setLanguage(i18n.language === 'vi' ? 'en' : 'vi')}
            aria-label={t('auth.switchLanguage')}
          >
            {i18n.language === 'vi' ? 'EN' : 'VI'}
          </button>
        </div>
        <h1 className="serif-display text-xl text-ink">{title}</h1>
        <p className="mt-1 mb-5 text-sm text-muted">{t('auth.tagline')}</p>
        {children}
      </div>
    </div>
  )
}

/** Sign in (ACC-02). */
export function SignInPage() {
  const { t } = useTranslation()
  const me = useMe()
  const signIn = useSignIn()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  if (me.data) return <Navigate to={from} replace />

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    signIn.mutate(
      { email, password, remember_me: remember },
      { onSuccess: () => navigate(from, { replace: true }) },
    )
  }

  return (
    <AuthFrame title={t('auth.signInTitle')}>
      <form className="flex flex-col gap-3" onSubmit={onSubmit} noValidate>
        <label className="sm-auth-field">
          {t('auth.email')}
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="sm-auth-field">
          {t('auth.password')}
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <label className="flex items-center gap-2 text-xs text-ink-2">
          <input
            type="checkbox"
            checked={remember}
            onChange={(e) => setRemember(e.target.checked)}
          />
          {t('auth.remember')}
        </label>
        {signIn.isError && (
          <p role="alert" className="text-xs font-semibold text-bad">
            {errorText(t, signIn.error)}
          </p>
        )}
        <button
          type="submit"
          className="sm-pill-btn is-primary justify-center py-2.5"
          disabled={signIn.isPending || !email || !password}
        >
          {signIn.isPending ? t('common.loading') : t('auth.signIn')}
        </button>
        <p className="text-center text-xs text-muted">
          {t('auth.noAccount')}{' '}
          <Link className="font-semibold text-accent-strong underline" to="/signup">
            {t('auth.signUp')}
          </Link>
        </p>
      </form>
    </AuthFrame>
  )
}
