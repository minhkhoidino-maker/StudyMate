import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useSignUp } from '../../api/hooks/auth'
import { EntranceScene } from '../../components/aquarium/TankWindow'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { errorText } from '../../lib/apiError'

/** Create account (ACC-01), then onboarding (ACC-06). */
export default function SignUpPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const signUp = useSignUp()
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm_password: '' })
  const mismatch = form.confirm_password !== '' && form.password !== form.confirm_password

  function update(key: keyof typeof form) {
    return (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (mismatch) return
    await signUp.mutateAsync(form)
    navigate('/onboarding', { replace: true })
  }

  return (
    <main className="relative grid min-h-full place-items-center overflow-hidden bg-frame px-4 py-12">
      <EntranceScene />
      <form
        onSubmit={onSubmit}
        className="flex w-full max-w-sm flex-col gap-5 relative rounded-sheet bg-surface p-8"
      >
        <h1 className="text-2xl font-semibold tracking-tight">{t('auth.signUpTitle')}</h1>
        <Field
          label={t('auth.name')}
          autoComplete="name"
          required
          maxLength={80}
          value={form.name}
          onChange={update('name')}
        />
        <Field
          label={t('auth.email')}
          type="email"
          autoComplete="email"
          required
          value={form.email}
          onChange={update('email')}
          error={signUp.isError ? errorText(t, signUp.error) : undefined}
        />
        <Field
          label={t('auth.password')}
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          hint={t('auth.passwordHint')}
          value={form.password}
          onChange={update('password')}
        />
        <Field
          label={t('auth.confirmPassword')}
          type="password"
          autoComplete="new-password"
          required
          value={form.confirm_password}
          onChange={update('confirm_password')}
          error={mismatch ? t('auth.mismatch') : undefined}
        />
        <Button type="submit" disabled={signUp.isPending || mismatch}>
          {t('auth.submitSignUp')}
        </Button>
        <p className="text-sm text-muted">
          {t('auth.haveAccount')}{' '}
          <Link to="/signin" className="font-medium text-accent">
            {t('auth.submitSignIn')}
          </Link>
        </p>
      </form>
    </main>
  )
}
