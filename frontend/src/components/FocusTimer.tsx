import { Pause, Play, Square } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useUpdateSession } from '../api/hooks/planner'
import { nextPhase, pauseOrResume, remaining, stopFocus, useFocus } from '../lib/focusTimer'
import { panelIn } from '../lib/motion'
import { Button } from './ui/Button'

function mmss(ms: number): string {
  const total = Math.ceil(ms / 1000)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

/** Floating Pomodoro widget; survives page changes and logs actual minutes (SCH-12). */
export function FocusTimer() {
  const { t } = useTranslation()
  const focus = useFocus()
  const update = useUpdateSession()
  const [, tick] = useState(0)

  useEffect(() => {
    if (!focus || focus.endsAt === null) return
    const id = window.setInterval(() => tick((n) => n + 1), 1000)
    return () => window.clearInterval(id)
  }, [focus])

  if (!focus) return null
  const left = remaining(focus)
  const finished = left === 0

  function finish(markDone: boolean) {
    const { sessionId, minutes } = stopFocus()
    if (sessionId && markDone) {
      update.mutate({
        id: sessionId,
        body: { status: 'done', actual_minutes: Math.max(minutes, 1) },
      })
    } else if (sessionId && minutes > 0) {
      update.mutate({ id: sessionId, body: { status: 'partial', actual_minutes: minutes } })
    }
  }

  return (
    <motion.div
      role="timer"
      aria-label={t('focus.label')}
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={panelIn}
      className="fixed bottom-20 left-4 z-30 flex items-center gap-3 rounded-full bg-surface py-1.5 pl-4 pr-1.5 shadow-lg md:bottom-6 md:left-64"
    >
      <div className="flex flex-col leading-tight">
        <span className="text-xs text-muted">
          {focus.phase === 'focus' ? t('focus.focus') : t('focus.break')} · {focus.title}
        </span>
        <span className="font-semibold tabular-nums">{mmss(left)}</span>
      </div>
      {finished ? (
        focus.phase === 'focus' ? (
          <div className="flex gap-1">
            <Button className="h-8 px-3" onClick={() => finish(true)}>
              {t('focus.done')}
            </Button>
            <Button variant="secondary" className="h-8 px-3" onClick={nextPhase}>
              {t('focus.continue')}
            </Button>
          </div>
        ) : (
          <Button className="h-8 px-3" onClick={nextPhase}>
            {t('focus.backToWork')}
          </Button>
        )
      ) : (
        <div className="flex gap-1">
          <button
            type="button"
            onClick={pauseOrResume}
            aria-label={focus.endsAt === null ? t('focus.resume') : t('focus.pause')}
            className="pressable grid size-8 place-items-center rounded-full bg-surface-2 hover:bg-surface-3"
          >
            {focus.endsAt === null ? (
              <Play size={14} strokeWidth={1.5} aria-hidden />
            ) : (
              <Pause size={14} strokeWidth={1.5} aria-hidden />
            )}
          </button>
          <button
            type="button"
            onClick={() => finish(false)}
            aria-label={t('focus.stop')}
            className="pressable grid size-8 place-items-center rounded-full bg-surface-2 hover:bg-surface-3"
          >
            <Square size={14} strokeWidth={1.5} aria-hidden />
          </button>
        </div>
      )}
    </motion.div>
  )
}
