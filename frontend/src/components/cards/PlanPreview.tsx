import { ChevronLeft, ChevronRight, Lock } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import {
  useAcceptPlan,
  useCurrentPlan,
  useTasks,
  type StudyPlan,
  type StudySession,
} from '../../api/hooks/planner'
import {
  addDays,
  formatHour,
  formatTimeRange,
  isoDate,
  parseDate,
  shortDate,
  startOfWeek,
  toMinutes,
  useTimeFormat,
} from '../../lib/dates'
import { Button } from '../ui/Button'
import { Chip, Segmented } from '../ui/Form'

type PreviewView = 'calendar' | 'list'

const PX = 0.6 // 36px per hour for compact modal timeline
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
  const timeFormat = useTimeFormat()
  const { data: current } = useCurrentPlan()
  const { data: tasks = [] } = useTasks()
  const accept = useAcceptPlan()
  const [accepted, setAccepted] = useState(plan.accepted)
  const [view, setView] = useState<PreviewView>('calendar')
  const currentWeek = useMemo(() => isoDate(startOfWeek(new Date())), [])
  const [selectedWeek, setSelectedWeek] = useState(currentWeek)
  const title = (id: number) => tasks.find((x) => x.id === id)?.title ?? `#${id}`

  const diff = useMemo(() => {
    const before = new Set((current?.sessions ?? []).filter((s) => s.status === 'planned').map(key))
    const after = new Set(plan.sessions.filter((s) => s.status === 'planned').map(key))
    const added = plan.sessions.filter((s) => s.status === 'planned' && !before.has(key(s)))
    const removed = (current?.sessions ?? []).filter(
      (s) => s.status === 'planned' && !after.has(key(s)) && !s.locked,
    )
    return { before, added, removed }
  }, [current, plan])

  const planned = useMemo(
    () => plan.sessions.filter((x) => x.status === 'planned'),
    [plan.sessions],
  )

  const byDay = useMemo(() => {
    const groups = new Map<string, StudySession[]>()
    for (const s of planned) {
      groups.set(s.on_date, [...(groups.get(s.on_date) ?? []), s])
    }
    return [...groups.entries()].slice(0, 7)
  }, [planned])

  const weeks = useMemo(() => {
    const set = new Set<string>([currentWeek])
    for (const s of planned) set.add(isoDate(startOfWeek(parseDate(s.on_date))))
    for (const s of diff.removed) set.add(isoDate(startOfWeek(parseDate(s.on_date))))
    return [...set].sort()
  }, [currentWeek, planned, diff.removed])

  const foundIdx = weeks.indexOf(selectedWeek)
  const safeWeekIdx = foundIdx >= 0 ? foundIdx : 0
  const monday = parseDate(weeks[safeWeekIdx])
  const weekDays = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(monday, i)), [monday])
  const weekDaySet = useMemo(() => new Set(weekDays.map(isoDate)), [weekDays])

  const { startMin, endMin } = useMemo(() => {
    const visible = [...planned, ...diff.removed].filter((s) => weekDaySet.has(s.on_date))
    if (visible.length === 0) return { startMin: 7 * 60, endMin: 22 * 60 }
    let minM = 8 * 60
    let maxM = 21 * 60
    for (const s of visible) {
      minM = Math.min(minM, Math.floor(toMinutes(s.start) / 60) * 60)
      maxM = Math.max(maxM, Math.ceil(toMinutes(s.end) / 60) * 60)
    }
    return { startMin: Math.max(0, minM), endMin: Math.min(24 * 60, Math.max(maxM, minM + 60)) }
  }, [planned, diff.removed, weekDaySet])

  const hours = useMemo(
    () => Array.from({ length: (endMin - startMin) / 60 }, (_, i) => startMin / 60 + i),
    [startMin, endMin],
  )

  const shortfalls = Object.entries(plan.shortfalls ?? {})

  async function onAccept() {
    await accept.mutateAsync(plan.id)
    setAccepted(true)
    onDone?.()
  }

  const locale = i18n.language === 'vi' ? 'vi-VN' : 'en-GB'
  const weekLabel = `${weekDays[0].toLocaleDateString(locale, { day: 'numeric', month: 'short' })} – ${weekDays[6].toLocaleDateString(locale, { day: 'numeric', month: 'short' })}`

  return (
    <div className="flex flex-col gap-4 rounded-md bg-surface-2 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone="accent">{t('plan.added', { count: diff.added.length })}</Chip>
          {current && <Chip>{t('plan.removed', { count: diff.removed.length })}</Chip>}
        </div>
        <Segmented<PreviewView>
          label={t('plan.viewMode')}
          value={view}
          onChange={setView}
          options={[
            { value: 'calendar', label: t('plan.views.calendar') },
            { value: 'list', label: t('plan.views.list') },
          ]}
        />
      </div>

      {planned.length === 0 ? (
        <p className="text-muted">{t('plan.noSessions')}</p>
      ) : view === 'list' ? (
        <ol className="flex flex-col gap-3">
          {byDay.map(([day, sessions]) => (
            <li key={day} className="flex flex-col gap-1">
              <h3 className="text-sm font-medium">{shortDate(day, i18n.language)}</h3>
              <ul className="flex flex-col gap-1">
                {sessions.map((s) => (
                  <li key={key(s)} className="flex items-center gap-3 text-sm">
                    <span className="w-28 shrink-0 tabular-nums text-muted">
                      {formatTimeRange(s.start, s.end, timeFormat)}
                    </span>
                    <span className="min-w-0 truncate">{title(s.task_id)}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      ) : (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-1">
              {weeks.length > 1 && (
                <>
                  <button
                    type="button"
                    aria-label={t('plan.previousWeek')}
                    disabled={safeWeekIdx === 0}
                    onClick={() => setSelectedWeek(weeks[Math.max(0, safeWeekIdx - 1)])}
                    className="grid size-7 place-items-center rounded-md text-muted hover:bg-surface-3 disabled:opacity-40"
                  >
                    <ChevronLeft size={14} strokeWidth={1.75} aria-hidden />
                  </button>
                  <button
                    type="button"
                    aria-label={t('plan.nextWeek')}
                    disabled={safeWeekIdx >= weeks.length - 1}
                    onClick={() =>
                      setSelectedWeek(weeks[Math.min(weeks.length - 1, safeWeekIdx + 1)])
                    }
                    className="grid size-7 place-items-center rounded-md text-muted hover:bg-surface-3 disabled:opacity-40"
                  >
                    <ChevronRight size={14} strokeWidth={1.75} aria-hidden />
                  </button>
                </>
              )}
              <span className="font-medium text-ink">{weekLabel}</span>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-muted">
              <span className="flex items-center gap-1.5">
                <span
                  className="size-2.5 rounded-xs border border-accent/50 bg-accent-soft"
                  aria-hidden
                />
                {t('plan.legendAdded')}
              </span>
              {current && (
                <>
                  <span className="flex items-center gap-1.5">
                    <span
                      className="size-2.5 rounded-xs border border-line bg-surface"
                      aria-hidden
                    />
                    {t('plan.legendKept')}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span
                      className="size-2.5 rounded-xs border border-dashed border-danger/50 bg-danger-soft/50"
                      aria-hidden
                    />
                    {t('plan.legendRemoved')}
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="overflow-x-auto rounded-md border border-line bg-surface p-2">
            <div className="grid min-w-[580px] grid-cols-[48px_repeat(7,minmax(0,1fr))] gap-1">
              <div />
              {weekDays.map((d) => (
                <div key={isoDate(d)} className="pb-1 text-center text-xs">
                  <span className="text-muted">
                    {d.toLocaleDateString(locale, { weekday: 'short' })}
                  </span>{' '}
                  <span className="font-medium">{d.getDate()}</span>
                </div>
              ))}

              <div className="relative" style={{ height: (endMin - startMin) * PX }}>
                {hours.map((h) => (
                  <span
                    key={h}
                    className="absolute right-1.5 -translate-y-1/2 text-[11px] text-muted tabular-nums"
                    style={{ top: (h * 60 - startMin) * PX }}
                  >
                    {formatHour(h, timeFormat)}
                  </span>
                ))}
              </div>

              {weekDays.map((d) => {
                const iso = isoDate(d)
                const dayPlanned = planned.filter((s) => s.on_date === iso)
                const dayRemoved = diff.removed.filter((s) => s.on_date === iso)
                return (
                  <div
                    key={iso}
                    className="relative rounded-xs bg-surface-2/40"
                    style={{ height: (endMin - startMin) * PX }}
                  >
                    {hours.map((h) => (
                      <div
                        key={h}
                        className="absolute inset-x-0 border-t border-line/60"
                        style={{ top: (h * 60 - startMin) * PX }}
                      />
                    ))}

                    {dayRemoved.map((s) => {
                      const sMin = toMinutes(s.start)
                      const eMin = toMinutes(s.end)
                      const top = (sMin - startMin) * PX
                      const height = Math.max((eMin - sMin) * PX, 16)
                      return (
                        <div
                          key={`rem-${key(s)}`}
                          title={`${title(s.task_id)} (${formatTimeRange(s.start, s.end, timeFormat)})`}
                          className="absolute inset-x-0.5 overflow-hidden rounded-xs border border-dashed border-danger/50 bg-danger-soft/50 px-1 py-0.5 text-[11px] leading-tight text-muted line-through opacity-70"
                          style={{ top, height }}
                        >
                          <span className="block truncate">{title(s.task_id)}</span>
                        </div>
                      )
                    })}

                    {dayPlanned.map((s) => {
                      const sMin = toMinutes(s.start)
                      const eMin = toMinutes(s.end)
                      const dur = eMin - sMin
                      const top = (sMin - startMin) * PX
                      const height = Math.max(dur * PX, 18)
                      const isNew = !diff.before.has(key(s))
                      const timeStr = formatTimeRange(s.start, s.end, timeFormat)
                      return (
                        <div
                          key={key(s)}
                          title={`${title(s.task_id)} (${timeStr})`}
                          className={`absolute inset-x-0.5 flex flex-col justify-center overflow-hidden rounded-xs border px-1.5 py-0.5 text-[11px] leading-tight ${
                            isNew
                              ? 'border-accent/45 bg-accent-soft text-ink'
                              : 'border-line bg-surface text-ink'
                          }`}
                          style={{ top, height }}
                        >
                          {dur <= 30 ? (
                            <span className="flex items-center gap-1 leading-none">
                              <span className="truncate font-medium">{title(s.task_id)}</span>
                              <span className="ml-auto shrink-0 text-[10px] text-muted tabular-nums">
                                {timeStr}
                              </span>
                            </span>
                          ) : (
                            <>
                              <span className="flex items-center gap-1 font-medium">
                                <span className="truncate">{title(s.task_id)}</span>
                                {s.locked && (
                                  <Lock
                                    size={10}
                                    strokeWidth={2}
                                    className="ml-auto shrink-0 text-muted"
                                    aria-hidden
                                  />
                                )}
                              </span>
                              <span className="truncate text-[10px] text-muted tabular-nums">
                                {timeStr}
                              </span>
                            </>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )
              })}
            </div>
          </div>
        </div>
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
