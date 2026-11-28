import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../../api/client'
import { useGuest } from '../../api/hooks/auth'
import { useDemo } from '../../api/hooks/settings'
import { SceneBand } from '../../components/aquarium/TankWindow'
import { setLanguage } from '../../i18n'
import { errorText } from '../../lib/apiError'

/** Public landing page (spec 1. Account). TODO (member 5): add the plan-view screenshot. */
export default function LandingPage() {
  const { t, i18n } = useTranslation()
  const other = i18n.language === 'vi' ? 'en' : 'vi'
  const navigate = useNavigate()
  const guest = useGuest()
  const demo = useDemo()

  async function tryGuest() {
    await guest.mutateAsync()
    navigate('/dashboard', { replace: true })
  }

  return (
    <div className="flex min-h-full flex-col bg-surface">
      <header className="flex h-14 items-center justify-between px-4 md:px-8">
        <span className="font-semibold">{t('app.name')}</span>
        <button
          type="button"
          onClick={() => setLanguage(other)}
          className="pressable rounded-md px-2 py-1 text-sm text-muted hover:bg-surface-2"
        >
          {other === 'vi' ? 'Tiếng Việt' : 'English'}
        </button>
      </header>
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center gap-8 px-4 py-16 md:px-8">
        <h1 className="max-w-4xl text-5xl font-semibold leading-[1.02] tracking-tight md:text-7xl">
          {t('app.pitch')}
        </h1>
        <p className="max-w-xl text-lg">{t('landing.lead')}</p>
        <div className="flex flex-wrap gap-3">
          <Link
            to="/signup"
            className="pressable inline-flex h-11 items-center rounded-md bg-accent px-5 font-medium text-accent-ink hover:bg-accent-hover"
          >
            {t('landing.createAccount')}
          </Link>
          <Link
            to="/signin"
            className="pressable inline-flex h-11 items-center rounded-md bg-surface-2 px-5 font-medium hover:bg-surface-3"
          >
            {t('landing.signIn')}
          </Link>
          <button
            type="button"
            onClick={tryGuest}
            disabled={guest.isPending}
            className="pressable inline-flex h-11 items-center rounded-md px-5 font-medium text-accent hover:bg-surface-2 disabled:opacity-60"
          >
            {t('landing.tryGuest')}
          </button>
          <button
            type="button"
            onClick={async () => {
              try {
                await demo.mutateAsync()
              } catch {
                return // the message below says what to do instead
              }
              navigate('/dashboard', { replace: true })
            }}
            disabled={demo.isPending}
            className="pressable inline-flex h-11 items-center rounded-md px-5 font-medium text-muted hover:bg-surface-2 disabled:opacity-60"
          >
            {t('landing.tryDemo')}
          </button>
        </div>
        <p className="max-w-xl text-sm text-muted">{t('auth.guestHint')}</p>
        {demo.isError && (
          <p role="alert" className="text-sm text-danger">
            {demo.error instanceof ApiError && demo.error.status === 404
              ? t('landing.demoUnavailable')
              : errorText(t, demo.error)}
          </p>
        )}
        {guest.isError && (
          <p role="alert" className="text-sm text-danger">
            {errorText(t, guest.error)}
          </p>
        )}
      </main>
      {/* The big glass: an iceberg above the water line; the penguin dives in (decorative) */}
      <SceneBand scene="landing" className="h-[clamp(140px,18vw,340px)] shrink-0" />
    </div>
  )
}
