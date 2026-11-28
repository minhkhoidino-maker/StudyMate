import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useGuest, useSignIn } from '../../api/hooks/auth'
import { EntranceScene } from '../../components/aquarium/TankWindow'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { errorText } from '../../lib/apiError'

/** Sign in (ACC-02, ACC-04). The server's message is shown as-is: one generic text on failure. */
export default function SignInPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const signIn = useSignIn()
  const guest = useGuest()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const user = await signIn.mutateAsync({ email, password, remember_me: rememberMe })
    navigate(user.onboarding_done ? '/dashboard' : '/onboarding', { replace: true })
  }

  async function onGuest() {
    await guest.mutateAsync()
    navigate('/dashboard', { replace: true })
  }

  return (
    <main className="relative grid min-h-full place-items-center overflow-hidden bg-frame px-4 py-12">
      <EntranceScene />
      <form
        onSubmit={onSubmit}
        className="flex w-full max-w-sm flex-col gap-5 relative rounded-sheet bg-surface p-8"
      >
        <h1 className="text-2xl font-semibold tracking-tight">{t('auth.signInTitle')}</h1>
        <Field
          label={t('auth.email')}
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label={t('auth.password')}
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={signIn.isError ? errorText(t, signIn.error) : undefined}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={rememberMe}
            onChange={(e) => setRememberMe(e.target.checked)}
          />
          {t('auth.rememberMe')}
        </label>
        <Link to="/forgot-password" className="-mt-2 text-sm text-accent">
          {t('auth.forgot')}
        </Link>
        <Button type="submit" disabled={signIn.isPending}>
          {t('auth.submitSignIn')}
        </Button>
        <p className="text-sm text-muted">
          {t('auth.noAccount')}{' '}
          <Link to="/signup" className="font-medium text-accent">
            {t('auth.submitSignUp')}
          </Link>
        </p>
        <div className="flex flex-col gap-1 border-t border-line pt-4">
          <Button type="button" variant="secondary" onClick={onGuest} disabled={guest.isPending}>
            {t('auth.tryGuest')}
          </Button>
          <p className="text-xs text-muted">{t('auth.guestHint')}</p>
          {guest.isError && (
            <p role="alert" className="text-sm text-danger">
              {errorText(t, guest.error)}
            </p>
          )}
        </div>
      </form>
    </main>
  )
}
