import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import {
  useAcceptPlan,
  useCurrentPlan,
  useTasks,
  type StudyPlan,
  type StudySession,
} from '../../api/hooks/planner'
import { hhmm, shortDate } from '../../lib/dates'
import { Button } from '../ui/Button'
import { Chip } from '../ui/Form'

const key = (s: StudySession) => `${s.task_id}|${s.on_date}|${s.start}`

/** Before/after diff of a preview plan, shortfalls and Accept / Cancel (SCH-04, SCH-05, SCH-07). */
export function PlanPreview({
  plan,
  onDone,
  onCancel,
}: {
  plan: StudyPlan
  onDone?: () => void
  onCancel?: () => void
}) {
  const { t, i18n } = useTranslation()
  const { data: current } = useCurrentPlan()
  const { data: tasks = [] } = useTasks()
  const accept = useAcceptPlan()
  const [accepted, setAccepted] = useState(plan.accepted)
  const title = (id: number) => tasks.find((x) => x.id === id)?.title ?? `#${id}`

  const diff = useMemo(() => {
    const before = new Set((current?.sessions ?? []).filter((s) => s.status === 'planned').map(key))
    const after = new Set(plan.sessions.filter((s) => s.status === 'planned').map(key))
    const added = plan.sessions.filter((s) => s.status === 'planned' && !before.has(key(s)))
    const removed = (current?.sessions ?? []).filter(
      (s) => s.status === 'planned' && !after.has(key(s)) && !s.locked,
    )
    return { added, removed }
  }, [current, plan])

  const byDay = useMemo(() => {
    const groups = new Map<string, StudySession[]>()
    for (const s of plan.sessions.filter((x) => x.status === 'planned')) {
      groups.set(s.on_date, [...(groups.get(s.on_date) ?? []), s])
    }
    return [...groups.entries()].slice(0, 7)
  }, [plan])

  const shortfalls = Object.entries(plan.shortfalls ?? {})

  async function onAccept() {
    await accept.mutateAsync(plan.id)
    setAccepted(true)
    onDone?.()
  }

  return (
    <div className="flex flex-col gap-4 rounded-md bg-surface-2 p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Chip tone="accent">{t('plan.added', { count: diff.added.length })}</Chip>
        {current && <Chip>{t('plan.removed', { count: diff.removed.length })}</Chip>}
      </div>

      {byDay.length === 0 ? (
        <p className="text-muted">{t('plan.noSessions')}</p>
      ) : (
        <ol className="flex flex-col gap-3">
          {byDay.map(([day, sessions]) => (
            <li key={day} className="flex flex-col gap-1">
              <h3 className="text-sm font-medium">{shortDate(day, i18n.language)}</h3>
              <ul className="flex flex-col gap-1">
                {sessions.map((s) => (
                  <li key={key(s)} className="flex items-center gap-3 text-sm">
                    <span className="w-24 shrink-0 tabular-nums text-muted">
                      {hhmm(s.start)}–{hhmm(s.end)}
                    </span>
                    <span className="min-w-0 truncate">{title(s.task_id)}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}

      {shortfalls.length > 0 && (
        <div role="alert" className="flex flex-col gap-2 rounded-md bg-warn-soft p-3 text-sm">
          <p className="font-medium text-warn">{t('plan.shortfallTitle')}</p>
          <ul className="flex flex-col gap-1">
            {shortfalls.map(([taskId, hours]) => (
              <li key={taskId}>{t('plan.shortfall', { title: title(Number(taskId)), hours })}</li>
            ))}
          </ul>
          <p className="text-muted">{t('plan.shortfallHelp')}</p>
        </div>
      )}

      {accepted ? (
        <p role="status" className="text-sm font-medium text-ok">
          {t('plan.accepted')}
        </p>
      ) : (
        <div className="flex gap-2">
          <Button onClick={onAccept} disabled={accept.isPending}>
            {t('plan.accept')}
          </Button>
          {onCancel && (
            <Button variant="ghost" onClick={onCancel}>
              {t('common.cancel')}
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
