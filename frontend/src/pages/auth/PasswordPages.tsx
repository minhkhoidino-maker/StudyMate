import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { useForgotPassword, useResetPassword } from '../../api/hooks/settings'
import { EntranceScene } from '../../components/aquarium/TankWindow'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { errorText } from '../../lib/apiError'

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main className="relative grid min-h-full place-items-center overflow-hidden bg-frame px-4 py-12">
      <EntranceScene />
      <div className="flex w-full max-w-sm flex-col gap-5 relative rounded-sheet bg-surface p-8">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {children}
      </div>
    </main>
  )
}

/** Ask for a reset link; same message whether the email exists or not (ACC-05). */
export function ForgotPasswordPage() {
  const { t } = useTranslation()
  const forgot = useForgotPassword()
  const [email, setEmail] = useState('')
  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    await forgot.mutateAsync({ email })
  }
  return (
    <Card title={t('auth.forgotTitle')}>
      {forgot.isSuccess ? (
        <p role="status">{t('auth.forgotSent')}</p>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <Field
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button type="submit" disabled={forgot.isPending}>
            {t('auth.sendLink')}
          </Button>
        </form>
      )}
      <Link to="/signin" className="text-sm font-medium text-accent">
        {t('auth.backToSignIn')}
      </Link>
    </Card>
  )
}

/** Set a new password with the single-use link (ACC-05). */
export function ResetPasswordPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const reset = useResetPassword()
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const mismatch = confirm.length > 0 && confirm !== password
  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (mismatch) return
    await reset.mutateAsync({ token: params.get('token') ?? '', password })
  }
  return (
    <Card title={t('auth.resetTitle')}>
      {reset.isSuccess ? (
        <p role="status">{t('auth.resetDone')}</p>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <Field
            label={t('auth.newPassword')}
            hint={t('auth.passwordHint')}
            type="password"
            autoComplete="new-password"
            minLength={8}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <Field
            label={t('auth.confirmPassword')}
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            error={
              mismatch ? t('auth.mismatch') : reset.isError ? errorText(t, reset.error) : undefined
            }
          />
          <Button type="submit" disabled={reset.isPending || mismatch}>
            {t('auth.resetButton')}
          </Button>
        </form>
      )}
      <Link to="/signin" className="text-sm font-medium text-accent">
        {t('auth.backToSignIn')}
      </Link>
    </Card>
  )
}
