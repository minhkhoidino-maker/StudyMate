import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Link,
  Navigate,
  useNavigate,
  useSearchParams
} from 'react-router'
import { useMe, useSignOut } from '../../api/hooks/auth'
import { Loading } from '../../components/ui/States'

import {
  useForgotPassword,
  useResetPassword,
  useChangePassword
} from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main className="grid min-h-full place-items-center bg-frame px-4 py-12">
      <div className="flex w-full max-w-sm flex-col gap-5 rounded-sheet bg-surface p-8">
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

    try {
      await forgot.mutateAsync({ email: email.trim() })
    } catch {
      // Hien thi loi tu forgot.error
    }
  }

  return (
    <Card title={t('auth.forgotTitle')}>
      {forgot.isSuccess ? (
        <div className="flex flex-col gap-3">
          <p role="status" className="text-sm">
            {t('auth.forgotSent')}
          </p>

          <p className="text-sm text-muted">
            {t('auth.checkInbox')}
          </p>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">

          <p className="text-sm text-muted">
            {t('auth.forgotInstruction')}
          </p>

          <Field
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          {forgot.isError && (
            <p role="alert" className="text-sm text-danger">
              {forgot.error.message}
            </p>
          )}

          <Button
            type="submit"
            disabled={forgot.isPending || !email.trim()}
          >
            {forgot.isPending
              ? t('auth.sendingResetLink')
              : t('auth.sendLink')}
          </Button>

        </form>
      )}

      <Link to="/signin" className="text-sm font-medium text-accent">
        {t('auth.backToSignIn')}
      </Link>
    </Card>
  )
}


export function ChangePasswordForm() {
  const { t } = useTranslation()
  const change = useChangePassword()
  const signOut = useSignOut()
  const navigate = useNavigate()

  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')

  const mismatch = confirm.length > 0 && next !== confirm

  async function onSubmit(e: FormEvent) {
    e.preventDefault()

    if (next.length < 8 || next !== confirm || next === current) {
      return
    }

    try {
      await change.mutateAsync({
        current_password: current,
        new_password: next
      })

      try {
        await signOut.mutateAsync()
      } catch {
        // Backend co the da huy session
      }

      navigate('/signin', { replace: true })
    } catch {
      // Hien thi loi tu change.error
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <h2 className="text-lg font-semibold">
        {t('auth.changePassword')}
      </h2>

      <Field
        label={t('auth.currentPassword')}
        type="password"
        required
        value={current}
        onChange={e => setCurrent(e.target.value)}
      />

      <Field
        label={t('auth.newPassword')}
        type="password"
        required
        minLength={8}
        value={next}
        onChange={e => setNext(e.target.value)}
      />

      <Field
        label={t('auth.confirmPassword')}
        type="password"
        required
        minLength={8}
        value={confirm}
        onChange={e => setConfirm(e.target.value)}
        error={mismatch ? t('auth.mismatch') : undefined}
      />

      {next === current && next.length > 0 && (
        <p role="alert" className="text-sm text-danger">
          {t('auth.differentPassword')}
        </p>
      )}

      {change.isError && (
        <p role="alert" className="text-sm text-danger">
          {change.error.message}
        </p>
      )}

      <Button
        type="submit"
        disabled={
          change.isPending ||
          signOut.isPending ||
          next.length < 8 ||
          next !== confirm ||
          next === current
        }
      >
        {t('auth.changePassword')}
      </Button>
    </form>
  )
}

export function ForceChangePasswordPage() {
  const { t } = useTranslation()
  const { data: user, isLoading } = useMe()
  const navigate = useNavigate()
  const signOut = useSignOut()
  const change = useChangePassword()

  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()

    if (
      next.length < 8 ||
      next !== confirm ||
      next === current
    ) {
      return
    }

    try {
      await change.mutateAsync({
        current_password: current,
        new_password: next
      })

      try {
        await signOut.mutateAsync()
      } catch {
        // Backend co the da huy session
      }

      navigate('/signin', { replace: true })
    } catch {
      // Hien thi loi tu change.error
    }
  }

  if (isLoading) return <Loading />

  if (!user) {
    return <Navigate to="/signin" replace />
  }

  if (!user.must_change_password) {
    return (
      <Navigate
        to={user.onboarding_done ? '/dashboard' : '/onboarding'}
        replace
      />
    )
  }

  return (
    <Card title={t('auth.forcePasswordTitle')}>
      <p className="text-sm text-muted">
        {t('auth.forcePasswordInstruction')}
      </p>

      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          label={t('auth.temporaryPassword')}
          type="password"
          required
          value={current}
          onChange={e => setCurrent(e.target.value)}
        />

        <Field
          label={t('auth.newPassword')}
          type="password"
          required
          minLength={8}
          value={next}
          onChange={e => setNext(e.target.value)}
        />

        <Field
          label={t('auth.confirmPassword')}
          type="password"
          required
          minLength={8}
          value={confirm}
          onChange={e => setConfirm(e.target.value)}
          error={
            confirm && next !== confirm
              ? t('auth.mismatch')
              : undefined
          }
        />

        {next === current && next.length > 0 && (
          <p role="alert" className="text-sm text-danger">
            {t('auth.differentTemporaryPassword')}
          </p>
        )}

        {change.isError && (
          <p role="alert" className="text-sm text-danger">
            {change.error.message}
          </p>
        )}

        <Button
          type="submit"
          disabled={
            change.isPending ||
            signOut.isPending ||
            next.length < 8 ||
            next !== confirm ||
            next === current
          }
        >
          {t('auth.changePassword')}
        </Button>
      </form>
    </Card>
  )
}

/** Set a new password with the single-use link (ACC-05). */
export function ResetPasswordPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const reset = useResetPassword()

  const token = params.get('token') ?? ''

  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')

  const mismatch = confirm.length > 0 && confirm !== password

  async function onSubmit(e: FormEvent) {
    e.preventDefault()

    if (!token || password.length < 8 || password !== confirm) {
      return
    }

    try {
      await reset.mutateAsync({
        token,
        password
      })
    } catch {
      // Hien thi loi tu reset.error
    }
  }

  return (
    <Card title={t('auth.resetTitle')}>

      {reset.isSuccess ? (
        <div className="flex flex-col gap-3">
          <p role="status" className="text-sm">
            {t('auth.resetSuccess')}
          </p>

          <p className="text-sm text-muted">
            {t('auth.resetSignInHint')}
          </p>
        </div>

      ) : !token ? (
        <div className="flex flex-col gap-3">
          <p role="alert" className="text-sm text-danger">
            {t('auth.invalidResetLink')}
          </p>

          <Link
            to="/forgot-password"
            className="text-sm font-medium text-accent"
          >
            {t('auth.requestNewLink')}
          </Link>
        </div>

      ) : (
        <form onSubmit={onSubmit} className="flex flex-col gap-4">

          <p className="text-sm text-muted">
            {t('auth.resetInstruction')}
          </p>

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
            minLength={8}
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            error={mismatch ? t('auth.mismatch') : undefined}
          />

          {reset.isError && (
            <p role="alert" className="text-sm text-danger">
              {reset.error.message}
            </p>
          )}

          <Button
            type="submit"
            disabled={
              reset.isPending ||
              password.length < 8 ||
              password !== confirm
            }
          >
            {reset.isPending
              ? t('auth.processingPassword')
              : t('auth.resetButton')}
          </Button>

        </form>
      )}

      <Link to="/signin" className="text-sm font-medium text-accent">
        {t('auth.backToSignIn')}
      </Link>

    </Card>
  )
}