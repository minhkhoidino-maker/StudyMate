import { ArrowRight, BookOpen, CalendarClock, Check, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ApiError } from '../../api/client'
import {
  addDraft,
  draftKey,
  isFreshDraft,
  removeDraft,
  useDraftStatus,
  useSaveDrafts,
  useScheduleDrafts,
  type ScheduleDraft,
} from '../../api/hooks/scheduleDrafts'
import {
  useCreateSession,
  useDeleteSession,
  useDeleteTask,
  useGeneratePlan,
  useUpdateSession,
  useUpdateTask,
  type ActionCard,
  type StudyPlan,
  type StudySession,
  type Task,
} from '../../api/hooks/planner'
import { useCreateFolder, useFolders, useUploadFile } from '../../api/hooks/library'
import { PlanPreview } from '../../components/cards/PlanPreview'
import { Button } from '../../components/ui/Button'
import { DateInput } from '../../components/ui/DateInput'
import { TimeInput24 } from '../../components/ui/TimeInput'
import { errorText } from '../../lib/apiError'
import { dateTime, formatTimeRange, fromMinutes, hhmm, shortDate, toMinutes } from '../../lib/dates'

type Changes = { status?: string; deadline?: string | null; priority?: string | null }
type Move = { on_date: string; start: string | null; end: string | null }

/** Turns a failed call into one line; a 404 means the task or session is already gone. */
function useErrorText() {
  const { t } = useTranslation()
  return (e: unknown) =>
    e instanceof ApiError && e.status === 404 ? t('chat.actions.gone') : errorText(t, e)
}

/** Shared frame: what changes, the buttons, then a status line once it is done. */
function Frame({
  tone = 'normal',
  icon,
  title,
  children,
  done,
  error,
  footer,
}: {
  tone?: 'normal' | 'danger'
  icon: ReactNode
  title: string
  children: ReactNode
  done?: string | null
  error?: string | null
  footer: ReactNode
}) {
  const ring = tone === 'danger' ? 'border-danger/40' : 'border-line'
  return (
    <div className={`flex flex-col gap-3 rounded-xl border ${ring} bg-surface p-4`}>
      <p
        className={`flex items-center gap-2 text-sm font-semibold ${tone === 'danger' ? 'text-danger' : 'text-ink'}`}
      >
        {icon}
        {title}
      </p>
      <div className="flex min-w-0 flex-col gap-2 text-sm">{children}</div>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {done ? (
        <p
          role="status"
          className="flex items-center gap-2 rounded-md bg-ok-soft px-3 py-2 text-sm text-ok"
        >
          <Check size={16} strokeWidth={1.5} aria-hidden />
          {done}
        </p>
      ) : (
        <div className="flex flex-wrap gap-2">{footer}</div>
      )}
    </div>
  )
}

/** "Before → after" row. */
function Change({ label, before, after }: { label: string; before: string; after: string }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="text-muted">{label}</span>
      <span className="text-muted line-through">{before}</span>
      <ArrowRight size={14} strokeWidth={1.5} className="text-muted" aria-hidden />
      <span className="font-semibold text-ink">{after}</span>
    </div>
  )
}

/** CHT-02: mark done, new deadline or new priority. Saved only by "Confirm". */
export function TaskUpdateCard({ task, changes }: { task: Task; changes: Changes }) {
  const { t, i18n } = useTranslation()
  const update = useUpdateTask()
  const errorText = useErrorText()
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lang = i18n.language

  async function confirm() {
    setError(null)
    try {
      await update.mutateAsync({ id: task.id, body: changes as never })
      setDone(true)
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <Frame
      icon={<Check size={16} strokeWidth={1.5} aria-hidden />}
      title={task.title}
      done={done ? t('chat.actions.saved') : null}
      error={error}
      footer={
        <Button onClick={confirm} disabled={update.isPending}>
          {t('chat.actions.confirm')}
        </Button>
      }
    >
      {changes.status && (
        <Change
          label={t('chat.actions.status')}
          before={t(`chat.actions.statuses.${task.status}`)}
          after={t('chat.actions.statuses.done')}
        />
      )}
      {changes.deadline && (
        <Change
          label={t('tasks.deadline')}
          before={dateTime(task.deadline, lang)}
          after={dateTime(changes.deadline, lang)}
        />
      )}
      {changes.priority && (
        <Change
          label={t('tasks.priority')}
          before={t(`tasks.priorities.${task.priority}`)}
          after={t(`tasks.priorities.${changes.priority}`)}
        />
      )}
    </Frame>
  )
}

/** CHT-02, SCH-08: delete a task and its future sessions. Red card, nothing until "Delete". */
export function TaskDeleteCard({ task, sessions }: { task: Task; sessions: number }) {
  const { t, i18n } = useTranslation()
  const remove = useDeleteTask()
  const errorText = useErrorText()
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function confirm() {
    setError(null)
    try {
      await remove.mutateAsync(task.id)
      setDone(true)
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <Frame
      tone="danger"
      icon={<Trash2 size={16} strokeWidth={1.5} aria-hidden />}
      title={task.title}
      done={done ? t('chat.actions.deleted') : null}
      error={error}
      footer={
        <Button
          onClick={confirm}
          disabled={remove.isPending}
          className="bg-danger text-accent-ink hover:bg-danger [--chunky-edge:var(--color-danger)]"
        >
          {t('common.delete')}
        </Button>
      }
    >
      <p className="text-muted">
        {t('tasks.deadline')}: {dateTime(task.deadline, i18n.language)}
      </p>
      <p>{t('chat.actions.sessionsRemoved', { count: sessions })}</p>
    </Frame>
  )
}

/** CHT-02, SCH-09: move a session (time proposed by the server, editable) or skip it. */
export function SessionChangeCard({
  op,
  session,
  taskTitle,
  move,
}: {
  op: 'session_move' | 'session_skip'
  session: StudySession
  taskTitle: string
  move: Move | null
}) {
  const { t, i18n } = useTranslation()
  const update = useUpdateSession()
  const remove = useDeleteSession()
  const generate = useGeneratePlan()
  const errorText = useErrorText()
  const length = toMinutes(session.end) - toMinutes(session.start)
  const [day, setDay] = useState(move?.on_date ?? session.on_date)
  const [start, setStart] = useState(move?.start ?? '')
  const [done, setDone] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [plan, setPlan] = useState<StudyPlan | null>(null)
  const lang = i18n.language
  const end = start ? fromMinutes(toMinutes(start) + length) : ''
  const when = `${shortDate(session.on_date, lang)}, ${formatTimeRange(session.start, session.end)}`

  async function confirm() {
    setError(null)
    try {
      if (op === 'session_move') {
        await update.mutateAsync({
          id: session.id,
          body: { on_date: day, start: hhmm(start), end: hhmm(end) },
        })
        setDone(t('chat.actions.moved'))
      } else {
        await remove.mutateAsync(session.id)
        setDone(t('chat.actions.skipped'))
      }
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function replan() {
    setError(null)
    try {
      setPlan(await generate.mutateAsync())
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <Frame
        icon={<CalendarClock size={16} strokeWidth={1.5} aria-hidden />}
        title={taskTitle}
        done={done}
        error={error}
        footer={
          <Button
            onClick={confirm}
            disabled={update.isPending || remove.isPending || (op === 'session_move' && !start)}
          >
            {op === 'session_move' ? t('chat.actions.move') : t('chat.actions.skip')}
          </Button>
        }
      >
        <p className="text-muted">{when}</p>
        {op === 'session_move' && !done && (
          <div className="grid gap-3 sm:grid-cols-2">
            <DateInput
              label={t('chat.actions.newDay')}
              value={day}
              onChange={(v) => v && setDay(v)}
            />
            <TimeInput24 label={t('chat.actions.newStart')} value={start} onChange={setStart} />
            {!move?.start && (
              <p className="text-warn sm:col-span-2">{t('chat.actions.noFreeTime')}</p>
            )}
          </div>
        )}
      </Frame>
      {done && op === 'session_skip' && !plan && (
        <div>
          <Button variant="secondary" onClick={replan} disabled={generate.isPending}>
            {t('chat.actions.replan')}
          </Button>
        </div>
      )}
      {plan && <PlanPreview plan={plan} />}
    </div>
  )
}

/** S22: confirm creating a single study session. */
export function SessionCreateCard({
  taskId,
  taskTitle,
  onDate,
  start,
  end,
}: {
  taskId: number | null
  taskTitle: string
  onDate: string
  start: string
  end: string
}) {
  const { t, i18n } = useTranslation()
  const create = useCreateSession()
  const errorText = useErrorText()
  const [day, setDay] = useState(onDate)
  const [startTime, setStartTime] = useState(hhmm(start))
  const [endTime, setEndTime] = useState(hhmm(end))
  const [done, setDone] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const when = `${shortDate(day, i18n.language)}, ${formatTimeRange(startTime, endTime)}`

  async function confirm() {
    if (!taskId) return
    setError(null)
    try {
      await create.mutateAsync({
        task_id: taskId,
        on_date: day,
        start: `${hhmm(startTime)}:00`,
        end: `${hhmm(endTime)}:00`,
        locked: true,
      })
      setDone(t('chat.actions.sessionCreated'))
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <Frame
      icon={<CalendarClock size={16} strokeWidth={1.5} aria-hidden />}
      title={taskTitle}
      done={done}
      error={error}
      footer={
        <Button onClick={confirm} disabled={create.isPending || !taskId}>
          {t('chat.actions.createSession')}
        </Button>
      }
    >
      <p className="text-muted">{when}</p>
      {!done && (
        <div className="grid gap-3 sm:grid-cols-2">
          <DateInput
            label={t('chat.actions.newDay')}
            value={day}
            onChange={(v) => v && setDay(v)}
          />
          <TimeInput24
            label={t('chat.actions.newStart')}
            value={startTime}
            onChange={(v) => {
              setStartTime(v)
              if (v && toMinutes(v) >= toMinutes(endTime)) {
                setEndTime(fromMinutes(toMinutes(v) + 60))
              }
            }}
          />
        </div>
      )}
    </Frame>
  )
}

/** CHT-02: several tasks or sessions match; each button opens its own confirm card. */
export function PickCard({
  options,
  render,
}: {
  options: { label: string; card: ActionCard }[]
  render: (card: ActionCard) => ReactNode
}) {
  const { t } = useTranslation()
  const [chosen, setChosen] = useState<number | null>(null)
  if (chosen !== null) return <>{render(options[chosen].card)}</>
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4">
      <p className="text-sm text-muted">{t('chat.actions.pick')}</p>
      <div className="flex flex-col gap-2">
        {options.map((o, i) => (
          <Button
            key={o.label}
            variant="secondary"
            className="h-auto min-h-10 justify-start py-2 text-left"
            onClick={() => setChosen(i)}
          >
            <span className="min-w-0 break-words">{o.label}</span>
          </Button>
        ))}
      </div>
    </div>
  )
}

/** One line saying what a draft changes, for its card and for the "unsaved changes" bar. */
export function draftSummary(
  t: (key: string, options?: Record<string, unknown>) => string,
  draft: ScheduleDraft,
  lang: string,
): string {
  const title = draft.title
  if (draft.op === 'session_move' && draft.session_patch?.on_date) {
    const p = draft.session_patch
    const range = p.start && p.end ? `, ${formatTimeRange(p.start, p.end)}` : ''
    return t('scheduleDraft.summary.session_move', {
      title,
      when: `${shortDate(p.on_date as string, lang)}${range}`,
    })
  }
  if (draft.op === 'task_deadline' && draft.task_patch?.deadline) {
    return t('scheduleDraft.summary.task_deadline', {
      title,
      when: dateTime(draft.task_patch.deadline, lang),
    })
  }
  if (draft.op === 'task_priority' && draft.task_patch?.priority) {
    return t('scheduleDraft.summary.task_priority', {
      title,
      priority: t(`tasks.priorities.${draft.task_patch.priority}`),
    })
  }
  return t(`scheduleDraft.summary.${draft.op}`, { title })
}

/**
 * CHT-02, ADR 0019: one small schedule change from chat. It is added to the draft store when the
 * card first appears; the schedule page shows it as a draft. Nothing is written until Save.
 */
export function ScheduleDraftCard({ draft }: { draft: ScheduleDraft }) {
  const { t, i18n } = useTranslation()
  const id = draftKey(draft)
  const status = useDraftStatus(id)
  const stored = useScheduleDrafts()
  const save = useSaveDrafts()
  const mine = stored.find((d) => d.id === id)

  const fresh = isFreshDraft(id)
  useEffect(() => {
    if (fresh) addDraft(draft, id) // an old chat's card waits for "Show on schedule"
  }, [draft, id, fresh])
  const waiting = !mine && status === 'pending' && !fresh

  const others = stored.length - (mine ? 1 : 0)
  const done =
    status === 'saved'
      ? t('scheduleDraft.savedDone')
      : status === 'undone'
        ? t('scheduleDraft.undoneDone')
        : null
  return (
    <Frame
      icon={<CalendarClock size={16} strokeWidth={1.5} aria-hidden />}
      title={draft.title}
      done={done}
      error={mine?.error ?? (save.isError ? errorText(t, save.error) : null)}
      footer={
        <>
          {waiting ? (
            <Button variant="secondary" onClick={() => addDraft(draft, id)}>
              {t('scheduleDraft.showAgain')}
            </Button>
          ) : (
            <>
              <Button variant="secondary" onClick={() => removeDraft(id)} disabled={save.isPending}>
                {t('scheduleDraft.undo')}
              </Button>
              <Button onClick={() => save.mutate()} disabled={save.isPending}>
                {save.isPending ? t('scheduleDraft.saving') : t('scheduleDraft.save')}
              </Button>
            </>
          )}
          <Link
            to="/schedule"
            className="pressable inline-flex h-10 items-center rounded-md px-3 text-sm font-semibold text-accent underline-offset-2 hover:underline"
          >
            {t('scheduleDraft.openSchedule')}
          </Link>
        </>
      }
    >
      <p className="font-medium">{draftSummary(t, draft, i18n.language)}</p>
      <p className="text-muted">
        {waiting
          ? t('scheduleDraft.oldCard')
          : others > 0
            ? t('scheduleDraft.moreDrafts', { count: others })
            : t('scheduleDraft.hint')}
      </p>
    </Frame>
  )
}

/** CHT-16 (schema v1.24): a course written from web sources. "Save to Library" uploads its
 *  Markdown through POST /files into the course folder (made once if missing); nothing is
 *  stored before the press (AGENTS.md 6.9). */
export function CourseSaveCard({
  title,
  fileName,
  folder,
  markdown,
  chapters,
  sources,
}: {
  title: string
  fileName: string
  folder: string
  markdown: string
  chapters: number
  sources: number
}) {
  const { t } = useTranslation()
  const folders = useFolders()
  const createFolder = useCreateFolder()
  const upload = useUploadFile()
  const errorText = useErrorText()
  const [savedId, setSavedId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const busy = createFolder.isPending || upload.isPending

  async function save() {
    setError(null)
    try {
      const existing = (folders.data ?? []).find((f) => f.name === folder)
      const target = existing ?? (await createFolder.mutateAsync({ name: folder }))
      const file = new File([markdown], fileName, { type: 'text/markdown' })
      const stored = await upload.mutateAsync({ file, folderId: target.id })
      setSavedId(stored.id)
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <Frame
      icon={<BookOpen size={16} strokeWidth={1.5} aria-hidden />}
      title={t('chat.actions.course.title', { title })}
      done={savedId ? t('chat.actions.course.saved', { folder }) : null}
      error={error}
      footer={
        <Button onClick={save} disabled={busy}>
          {t('chat.actions.course.save')}
        </Button>
      }
    >
      <p className="text-muted">
        {t('chat.actions.course.summary', { chapters, sources, folder })}
      </p>
      {savedId && (
        <Link
          to={`/library?file=${savedId}`}
          className="self-start text-sm font-semibold text-accent underline-offset-4 hover:underline"
        >
          {t('chat.actions.course.open')}
        </Link>
      )}
    </Frame>
  )
}
