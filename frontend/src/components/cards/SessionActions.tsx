import { Lock, LockOpen } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useUpdateSession, type StudySession } from '../../api/hooks/planner'
import { toMinutes } from '../../lib/dates'
import { Button } from '../ui/Button'

/** Mark a session done / partial / missed and lock it (SCH-06, SCH-10). */
export function SessionActions({ session }: { session: StudySession }) {
  const { t } = useTranslation()
  const update = useUpdateSession()
  const [askMinutes, setAskMinutes] = useState(false)
  const length = toMinutes(session.end) - toMinutes(session.start)
  const [minutes, setMinutes] = useState(Math.round(length / 2))

  function mark(status: 'done' | 'missed' | 'planned', actual?: number) {
    update.mutate({ id: session.id, body: { status, actual_minutes: actual ?? null } })
    setAskMinutes(false)
  }

  if (session.status !== 'planned') {
    return (
      <div className="flex items-center gap-2 text-sm">
        <span className="text-muted">{t(`session.status.${session.status}`)}</span>
        <button
          type="button"
          onClick={() => mark('planned')}
          className="pressable rounded-md px-2 py-1 text-accent hover:bg-surface-3"
        >
          {t('session.undo')}
        </button>
      </div>
    )
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {askMinutes ? (
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            update.mutate({ id: session.id, body: { status: 'partial', actual_minutes: minutes } })
            setAskMinutes(false)
          }}
        >
          <label className="flex items-center gap-2 text-sm">
            {t('session.minutesStudied')}
            <input
              type="number"
              min={1}
              max={600}
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
              className="h-8 w-20 rounded-md border border-line bg-surface px-2"
            />
          </label>
          <Button type="submit" className="h-8">
            {t('common.save')}
          </Button>
        </form>
      ) : (
        <>
          <Button variant="secondary" className="h-8 px-3" onClick={() => mark('done')}>
            {t('session.done')}
          </Button>
          <Button variant="ghost" className="h-8 px-3" onClick={() => setAskMinutes(true)}>
            {t('session.partial')}
          </Button>
          <Button variant="ghost" className="h-8 px-3" onClick={() => mark('missed')}>
            {t('session.missed')}
          </Button>
        </>
      )}
      <button
        type="button"
        aria-pressed={session.locked}
        aria-label={session.locked ? t('session.unlock') : t('session.lock')}
        title={session.locked ? t('session.unlock') : t('session.lock')}
        onClick={() => update.mutate({ id: session.id, body: { locked: !session.locked } })}
        className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-3 hover:text-ink"
      >
        {session.locked ? (
          <Lock size={16} strokeWidth={1.5} aria-hidden />
        ) : (
          <LockOpen size={16} strokeWidth={1.5} aria-hidden />
        )}
      </button>
    </div>
  )
}
