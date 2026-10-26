import { CalendarArrowDown, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useCurrentPlan, useGeneratePlan, useTasks, type StudyPlan } from '../../api/hooks/planner'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Segmented } from '../../components/ui/Form'
import { ErrorState } from '../../components/ui/States'
import { addDays, startOfWeek } from '../../lib/dates'
import { downloadIcs } from '../../lib/ics'
import { CalendarView, type View } from './CalendarView'
import { FreeTimeEditor, REPLAN_FLAG } from './FreeTimeEditor'
import { TasksPanel } from './TasksPanel'

type Tab = 'calendar' | 'tasks' | 'free'

function readFlag(): boolean {
  try {
    return localStorage.getItem(REPLAN_FLAG) === '1'
  } catch {
    return false
  }
}

/** Schedule: calendar, tasks, free time, generate / replan with preview (SCH-01..14). */
export default function SchedulePage() {
  const { t, i18n } = useTranslation()
  const [tab, setTab] = useState<Tab>('calendar')
  const [view, setView] = useState<View>('week')
  const [anchor, setAnchor] = useState(() => new Date())
  const [preview, setPreview] = useState<StudyPlan | null>(null)
  const generate = useGeneratePlan()
  const { data: plan } = useCurrentPlan()
  const { data: tasks = [] } = useTasks()

  // SCH-07: offer a replan after a missed session, a new task or edited free time
  const planTime = plan ? new Date(plan.created_at).getTime() : 0
  const changed =
    !!plan &&
    (readFlag() ||
      plan.sessions.some((s) => s.status === 'missed') ||
      tasks.some((x) => new Date(x.created_at).getTime() > planTime))

  async function makePlan() {
    setPreview(await generate.mutateAsync())
  }

  function closePreview() {
    setPreview(null)
    try {
      localStorage.removeItem(REPLAN_FLAG)
    } catch {
      // storage blocked
    }
  }

  function shift(direction: number) {
    const days = view === 'day' ? 1 : view === 'week' ? 7 : 0
    if (days) setAnchor((a) => addDays(a, direction * days))
    else setAnchor((a) => new Date(a.getFullYear(), a.getMonth() + direction, 1))
  }

  const rangeLabel =
    view === 'month'
      ? anchor.toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
          month: 'long',
          year: 'numeric',
        })
      : view === 'week'
        ? `${startOfWeek(anchor).toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', { day: 'numeric', month: 'short' })} – ${addDays(startOfWeek(anchor), 6).toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', { day: 'numeric', month: 'short' })}`
        : anchor.toLocaleDateString(i18n.language === 'vi' ? 'vi-VN' : 'en-GB', {
            weekday: 'long',
            day: 'numeric',
            month: 'long',
          })

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{t('pages.schedule')}</h1>
        <div className="flex flex-wrap items-center gap-2">
          {plan && (
            <Button variant="ghost" onClick={() => downloadIcs(plan, tasks)}>
              <CalendarArrowDown size={16} strokeWidth={1.5} aria-hidden />
              {t('schedule.exportIcs')}
            </Button>
          )}
          <Button onClick={makePlan} disabled={generate.isPending}>
            {plan ? t('schedule.replan') : t('dashboard.generate')}
          </Button>
        </div>
      </header>

      {generate.isError && <ErrorState message={generate.error.message} />}

      {changed && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-md bg-accent-soft px-4 py-3"
        >
          <RefreshCw size={16} strokeWidth={1.5} className="text-accent" aria-hidden />
          <p className="flex-1">{t('schedule.changed')}</p>
          <Button variant="secondary" className="h-8" onClick={makePlan}>
            {t('schedule.update')}
          </Button>
        </div>
      )}

      <Segmented<Tab>
        label={t('schedule.sections')}
        value={tab}
        onChange={setTab}
        options={[
          { value: 'calendar', label: t('schedule.calendar') },
          { value: 'tasks', label: t('schedule.tasks') },
          { value: 'free', label: t('schedule.freeTime') },
        ]}
      />

      {tab === 'calendar' && (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <Segmented<View>
              label={t('schedule.view')}
              value={view}
              onChange={setView}
              options={[
                { value: 'week', label: t('schedule.week') },
                { value: 'day', label: t('schedule.day') },
                { value: 'month', label: t('schedule.month') },
              ]}
            />
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label={t('schedule.previous')}
                onClick={() => shift(-1)}
                className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2"
              >
                <ChevronLeft size={16} strokeWidth={1.5} aria-hidden />
              </button>
              <Button variant="ghost" className="h-8 px-3" onClick={() => setAnchor(new Date())}>
                {t('schedule.today')}
              </Button>
              <button
                type="button"
                aria-label={t('schedule.next')}
                onClick={() => shift(1)}
                className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2"
              >
                <ChevronRight size={16} strokeWidth={1.5} aria-hidden />
              </button>
            </div>
            <p className="text-sm font-medium" aria-live="polite">
              {rangeLabel}
            </p>
          </div>
          <CalendarView
            view={view}
            anchor={anchor}
            onPickDay={(day) => {
              setAnchor(day)
              setView('day')
            }}
          />
        </div>
      )}
      {tab === 'tasks' && <TasksPanel />}
      {tab === 'free' && <FreeTimeEditor />}

      <Dialog open={preview !== null} onClose={closePreview} title={t('plan.previewTitle')} wide>
        {preview && <PlanPreview plan={preview} onDone={closePreview} onCancel={closePreview} />}
      </Dialog>
    </section>
  )
}
