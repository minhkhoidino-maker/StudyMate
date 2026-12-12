import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate } from 'react-router'

import { useMe, useSignUp } from '../../api/hooks/auth'
import { errorText } from '../../lib/apiError'
import { AuthFrame } from './SignInPage'

/** Create an account (ACC-01). */
export function SignUpPage() {
  const { t } = useTranslation()
  const me = useMe()
  const signUp = useSignUp()
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm_password: '' })

  if (me.data) return <Navigate to="/" replace />

  const mismatch = form.confirm_password !== '' && form.password !== form.confirm_password

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (mismatch) return
    signUp.mutate(form, { onSuccess: () => navigate('/', { replace: true }) })
  }

  const field = (key: keyof typeof form, label: string, type: string, auto: string) => (
    <label className="sm-auth-field">
      {label}
      <input
        type={type}
        autoComplete={auto}
        required
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  )

  return (
    <AuthFrame title={t('auth.signUpTitle')}>
      <form className="flex flex-col gap-3" onSubmit={onSubmit} noValidate>
        {field('name', t('auth.name'), 'text', 'name')}
        {field('email', t('auth.email'), 'email', 'email')}
        {field('password', t('auth.password'), 'password', 'new-password')}
        {field('confirm_password', t('auth.confirmPassword'), 'password', 'new-password')}
        <p className="text-xs text-muted">{t('auth.passwordRule')}</p>
        {mismatch && (
          <p role="alert" className="text-xs font-semibold text-bad">
            {t('auth.mismatch')}
          </p>
        )}
        {signUp.isError && (
          <p role="alert" className="text-xs font-semibold text-bad">
            {errorText(t, signUp.error)}
          </p>
        )}
        <button
          type="submit"
          className="sm-pill-btn is-primary justify-center py-2.5"
          disabled={signUp.isPending || mismatch || Object.values(form).some((v) => !v)}
        >
          {signUp.isPending ? t('common.loading') : t('auth.signUp')}
        </button>
        <p className="text-center text-xs text-muted">
          {t('auth.haveAccount')}{' '}
          <Link className="font-semibold text-accent-strong underline" to="/signin">
            {t('auth.signIn')}
          </Link>
        </p>
      </form>
    </AuthFrame>
  )
}
