import {
  CalendarArrowDown,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  SlidersHorizontal,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useCurrentPlan, useGeneratePlan, useTasks, type StudyPlan } from '../../api/hooks/planner'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { ScheduleDraftBar } from '../../components/cards/ScheduleDraftBar'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Segmented } from '../../components/ui/Form'
import { ErrorState } from '../../components/ui/States'
import { addDays, isoDate, startOfWeek } from '../../lib/dates'
import { downloadIcs } from '../../lib/ics'
import { planOutdated, REPLAN_FLAG } from '../../lib/replan'
import { CalendarView, type View } from './CalendarView'
import { FreeTimeEditor } from './FreeTimeEditor'
import { TasksPanel } from './TasksPanel'
import { errorText } from '../../lib/apiError'

type Tab = 'calendar' | 'tasks' | 'free'

const DISMISS_KEY = 'studymate.replanDismissedAt'
const SKIP_PROMPT_SESSION_KEY = 'studymate.skipReplanPrompt'

function readSkipPrompt(): boolean {
  try {
    return sessionStorage.getItem(SKIP_PROMPT_SESSION_KEY) === '1'
  } catch {
    return false
  }
}

function saveSkipPrompt(): void {
  try {
    sessionStorage.setItem(SKIP_PROMPT_SESSION_KEY, '1')
  } catch {
    // storage blocked
  }
}

function readFlag(): boolean {
  try {
    return localStorage.getItem(REPLAN_FLAG) === '1'
  } catch {
    return false
  }
}

function readDismissedAt(): number {
  try {
    return Number(localStorage.getItem(DISMISS_KEY) ?? '0') || 0
  } catch {
    return 0
  }
}

/** Schedule: calendar, tasks, free time, generate / replan with preview (SCH-01..14). */
export default function SchedulePage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [tab, setTab] = useState<Tab>('calendar')
  const [view, setView] = useState<View>('week')
  const [anchor, setAnchor] = useState(() => new Date())
  const [preview, setPreview] = useState<StudyPlan | null>(null)
  const [askReplan, setAskReplan] = useState(false)
  const [dontAskAgain, setDontAskAgain] = useState(false)
  const [replanFlagTick, setReplanFlagTick] = useState(0)
  const generate = useGeneratePlan()
  const { data: plan } = useCurrentPlan()
  const { data: tasks = [] } = useTasks()

  // SCH-07: offer a replan after a missed session, a new task or edited free time
  // (replanFlagTick re-reads the storage values after Dismiss, Update or a task change)
  const changed =
    replanFlagTick >= 0 &&
    planOutdated(plan, tasks, { flag: readFlag(), dismissedAt: readDismissedAt() })

  async function makePlan() {
    setPreview(await generate.mutateAsync())
  }

  function notifyScheduleAffected() {
    try {
      localStorage.setItem(REPLAN_FLAG, '1')
      localStorage.removeItem(DISMISS_KEY)
    } catch {
      // storage blocked
    }
    setReplanFlagTick((n) => n + 1)
    if (plan && !readSkipPrompt()) {
      setDontAskAgain(false)
      setAskReplan(true)
    }
  }

  function closeAskReplan() {
    if (dontAskAgain) saveSkipPrompt()
    setAskReplan(false)
  }

  function dismissBanner() {
    try {
      localStorage.removeItem(REPLAN_FLAG)
      localStorage.setItem(DISMISS_KEY, String(Date.now()))
    } catch {
      // storage blocked
    }
    setReplanFlagTick((n) => n + 1)
  }

  function closePreview() {
    setPreview(null)
    try {
      localStorage.removeItem(REPLAN_FLAG)
      localStorage.removeItem(DISMISS_KEY)
    } catch {
      // storage blocked
    }
    setReplanFlagTick((n) => n + 1)
  }

  function shift(direction: number) {
    const days = view === 'day' ? 1 : view === 'week' ? 7 : 0
    if (days) setAnchor((a) => addDays(a, direction * days))
    else setAnchor((a) => new Date(a.getFullYear(), a.getMonth() + direction, 1))
  }

  const [today] = useState(() => new Date())
  const towardToday: -1 | 0 | 1 = (() => {
    if (view === 'month') {
      const a = anchor.getFullYear() * 12 + anchor.getMonth()
      const b = today.getFullYear() * 12 + today.getMonth()
      return a < b ? 1 : a > b ? -1 : 0
    }
    const a = isoDate(view === 'week' ? startOfWeek(anchor) : anchor)
    const b = isoDate(view === 'week' ? startOfWeek(today) : today)
    return a < b ? 1 : a > b ? -1 : 0
  })()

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
          <Button variant="ghost" onClick={() => navigate('/settings?tab=study')}>
            <SlidersHorizontal size={16} strokeWidth={1.5} aria-hidden />
            {t('schedule.scheduleSettings')}
          </Button>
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

      {generate.isError && <ErrorState message={errorText(t, generate.error)} />}

      {changed && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-3 rounded-md bg-accent-soft px-4 py-3"
        >
          <RefreshCw size={16} strokeWidth={1.5} className="text-accent" aria-hidden />
          <p className="flex-1">{t('schedule.changed')}</p>
          <div className="flex items-center gap-2">
            <Button variant="ghost" className="h-8" onClick={dismissBanner}>
              {t('schedule.dismiss')}
            </Button>
            <Button variant="secondary" className="h-8" onClick={makePlan}>
              {t('schedule.update')}
            </Button>
          </div>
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

      {/* ADR 0019: at the top, so it covers neither the evening hours nor the Ask button */}
      <ScheduleDraftBar />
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
                className={`pressable grid size-8 place-items-center rounded-md ${
                  towardToday === -1
                    ? 'bg-accent-soft text-accent hover:bg-accent-soft/80'
                    : 'text-muted hover:bg-surface-2'
                }`}
              >
                <ChevronLeft size={16} strokeWidth={towardToday === -1 ? 2.5 : 1.5} aria-hidden />
              </button>
              <Button
                variant="ghost"
                className={`h-8 px-3 ${towardToday === 0 ? 'font-semibold text-accent' : ''}`}
                onClick={() => setAnchor(new Date())}
              >
                {t('schedule.today')}
              </Button>
              <button
                type="button"
                aria-label={t('schedule.next')}
                onClick={() => shift(1)}
                className={`pressable grid size-8 place-items-center rounded-md ${
                  towardToday === 1
                    ? 'bg-accent-soft text-accent hover:bg-accent-soft/80'
                    : 'text-muted hover:bg-surface-2'
                }`}
              >
                <ChevronRight size={16} strokeWidth={towardToday === 1 ? 2.5 : 1.5} aria-hidden />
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
      {tab === 'tasks' && <TasksPanel onScheduleAffected={notifyScheduleAffected} />}
      {tab === 'free' && <FreeTimeEditor />}

      <Dialog
        open={askReplan}
        onClose={closeAskReplan}
        title={t('schedule.replanPromptTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={closeAskReplan}>
              {t('schedule.replanLater')}
            </Button>
            <Button
              disabled={generate.isPending}
              onClick={async () => {
                closeAskReplan()
                await makePlan()
              }}
            >
              {t('schedule.replanNow')}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <p className="text-sm text-muted">{t('schedule.replanPromptBody')}</p>
          <label className="flex cursor-pointer items-center gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={dontAskAgain}
              onChange={(e) => setDontAskAgain(e.target.checked)}
              className="size-4 accent-(--color-accent)"
            />
            {t('schedule.replanDontAskSession')}
          </label>
        </div>
      </Dialog>

      <Dialog open={preview !== null} onClose={closePreview} title={t('plan.previewTitle')} wide>
        {preview && <PlanPreview plan={preview} onDone={closePreview} onCancel={closePreview} />}
      </Dialog>
    </section>
  )
}
