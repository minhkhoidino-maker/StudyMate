import { Check, ChevronDown, Clock } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useLesson } from '../../api/hooks/lesson'
import type { LessonView, SubGoalView, SubUnitView, UnitView } from '../../api/lessonTypes'
import { Button } from '../../components/ui/Button'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'

export type TreeJump = { label: string; value: string }

/** The side chat's lesson tab (CHT-17, message-parts.md 2.10): loads the conversation's lesson. */
export function LessonTab({
  conversationId,
  onJump,
  onStart,
}: {
  conversationId: number | null
  onJump: (jump: TreeJump) => void
  /** Opens the chat with a lesson prompt and the file picker (the empty state's button). */
  onStart: () => void
}) {
  const { t } = useTranslation()
  const lesson = useLesson(conversationId)
  const empty = (
    <EmptyState
      title={t('chat.lesson.empty')}
      body={t('chat.lesson.emptyBody')}
      action={<Button onClick={onStart}>{t('chat.lesson.start')}</Button>}
    />
  )
  if (conversationId === null || lesson.data === null) return empty
  if (lesson.isLoading) return <Loading />
  if (lesson.isError) return <ErrorState message={t('chat.lesson.error')} />
  if (!lesson.data) return empty
  return <LessonTree lesson={lesson.data} onJump={onJump} />
}

function useWide(): boolean {
  const query = '(min-width: 768px)'
  const [wide, setWide] = useState(() =>
    typeof window === 'undefined' ? true : (window.matchMedia?.(query).matches ?? true),
  )
  useEffect(() => {
    const m = window.matchMedia?.(query)
    if (!m) return
    const on = () => setWide(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  return wide
}

/**
 * The whole plan as a tree: units → steps with minutes and status, "you are here", total and
 * remaining time, terms learned so far (with pages) and steps to revisit (neutral wording). A
 * step is a button: it sends choice {part_id: "tree", value: "u2.s3"} through the chat. Keyboard:
 * Up/Down move between steps (no animation), Home/End jump, Enter/Space go. On phones only the
 * current unit starts open.
 */
export function LessonTree({
  lesson,
  onJump,
}: {
  lesson: LessonView
  onJump: (jump: TreeJump) => void
}) {
  const { t } = useTranslation()
  const wide = useWide()
  const list = useRef<HTMLDivElement>(null)

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return
    const steps = [...(list.current?.querySelectorAll<HTMLButtonElement>('[data-step]') ?? [])]
    if (!steps.length) return
    e.preventDefault()
    const at = steps.indexOf(document.activeElement as HTMLButtonElement)
    const next =
      e.key === 'Home'
        ? 0
        : e.key === 'End'
          ? steps.length - 1
          : Math.min(steps.length - 1, Math.max(0, at + (e.key === 'ArrowDown' ? 1 : -1)))
    steps[next].focus()
  }

  const items = lesson.mode === 'lesson' ? lesson.units : []
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 pt-2 pb-4">
      <header className="flex flex-col gap-1">
        <h3 className="font-semibold">{lesson.title}</h3>
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span className="inline-flex items-center gap-1">
            <Clock size={14} strokeWidth={1.75} aria-hidden />
            {t('chat.lesson.left', { left: lesson.minutes_left, total: lesson.minutes_total })}
          </span>
          {lesson.files.length > 0 && <span>{lesson.files.map((f) => f.name).join(', ')}</span>}
        </p>
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
          <div
            className="h-full origin-left rounded-full bg-accent transition-transform duration-(--dur-celebrate) ease-(--ease-out)"
            style={{
              transform: `scaleX(${lesson.minutes_total ? 1 - lesson.minutes_left / lesson.minutes_total : 0})`,
            }}
          />
        </div>
      </header>

      {/* nav landmark with one tab stop per step; arrow keys move between steps */}
      <nav aria-label={t('chat.lesson.plan')}>
        <div ref={list} onKeyDown={onKeyDown} className="flex flex-col gap-2">
          {items.map((unit) => (
            <Unit
              key={unit.index}
              unit={unit}
              lesson={lesson}
              open={wide || unit.index === lesson.current_unit}
              onJump={onJump}
            />
          ))}
          {lesson.mode !== 'lesson' &&
            lesson.subgoals.map((g) => (
              <Step
                key={g.index}
                step={g}
                here={g.index === lesson.current_unit}
                value={`u${g.index}.s0`}
                onJump={onJump}
              />
            ))}
        </div>
      </nav>

      {lesson.weak.length > 0 && (
        <section className="flex flex-col gap-1">
          <h4 className="text-sm font-semibold">{t('chat.lesson.revisit')}</h4>
          <ul className="list-disc pl-5 text-sm">
            {lesson.weak.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </section>
      )}

      {lesson.terms.length > 0 && (
        <section className="flex flex-col gap-1">
          <h4 className="text-sm font-semibold">{t('chat.lesson.terms')}</h4>
          <ul className="flex flex-col gap-1 text-sm">
            {lesson.terms.map((term) => (
              <li key={term.term_id}>
                <span className="font-medium">{term.term}</span>
                <span className="text-muted"> · {term.definition}</span>
                {term.page != null && (
                  <span className="text-muted"> · {t('chat.parts.page', { page: term.page })}</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function Unit({
  unit,
  lesson,
  open: startOpen,
  onJump,
}: {
  unit: UnitView
  lesson: LessonView
  open: boolean
  onJump: (jump: TreeJump) => void
}) {
  const { t } = useTranslation()
  // the student's own toggle wins; until then the unit follows the layout (phones: current only)
  const [toggled, setToggled] = useState<boolean | null>(null)
  const open = toggled ?? startOpen
  const current = unit.index === lesson.current_unit
  return (
    <section className={`rounded-md ${current ? 'bg-surface-2' : ''}`}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setToggled(!open)}
        className="pressable flex w-full items-center gap-2 rounded-md px-3 py-2 text-left hover:bg-surface-2"
      >
        <ChevronDown
          size={16}
          strokeWidth={1.75}
          aria-hidden
          className={`shrink-0 transition-transform duration-(--dur-fast) ${open ? '' : '-rotate-90'}`}
        />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">
            {t('chat.lesson.unit', { n: unit.index })} · {unit.title}
          </span>
          {unit.goal && <span className="block text-xs text-muted">{unit.goal}</span>}
        </span>
        <StatusMark status={unit.status} />
        <span className="shrink-0 text-xs text-muted tabular-nums">
          {t('chat.lesson.minutes', { n: unit.minutes })}
        </span>
      </button>
      {open && (
        <ol className="flex flex-col gap-0.5 pb-2 pl-6">
          {unit.sub_units.map((s) => (
            <li key={s.index}>
              <Step
                step={s}
                here={current && s.index === lesson.current_sub_unit}
                value={`u${unit.index}.s${s.index}`}
                onJump={onJump}
              />
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function Step({
  step,
  here,
  value,
  onJump,
}: {
  // SubGoalView has no goal field.
  step: SubUnitView | SubGoalView
  here: boolean
  value: string
  onJump: (jump: TreeJump) => void
}) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      data-step
      aria-current={here ? 'step' : undefined}
      aria-label={`${step.title}, ${t(`chat.lesson.status.${step.status}`)}, ${t('chat.lesson.minutes', { n: step.minutes })}${here ? `, ${t('chat.lesson.here')}` : ''}`}
      onClick={() => onJump({ label: t('chat.lesson.goTo', { title: step.title }), value })}
      className={`pressable flex min-h-9 w-full items-center gap-2 rounded-md px-3 py-1.5 text-left text-sm hover:bg-surface-3 ${
        here ? 'bg-accent-soft font-medium' : ''
      }`}
    >
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{step.title}</span>
      {here && (
        <span className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-accent">
          <span className="here-dot size-2 rounded-full bg-accent" aria-hidden />
          {t('chat.lesson.here')}
        </span>
      )}
      <StatusMark status={step.status} />
      <span className="shrink-0 text-xs text-muted tabular-nums">
        {t('chat.lesson.minutes', { n: step.minutes })}
      </span>
    </button>
  )
}

/** done = a check; weak / retaught = a neutral word (no red, no shaming); others nothing. */
function StatusMark({ status }: { status: SubUnitView['status'] }) {
  const { t } = useTranslation()
  if (status === 'done')
    return (
      <span className="shrink-0 text-ok" title={t('chat.lesson.status.done')}>
        <Check size={14} strokeWidth={2} aria-hidden />
      </span>
    )
  if (status === 'weak' || status === 'retaught')
    return (
      <span className="shrink-0 rounded-full bg-surface px-2 py-0.5 text-xs text-muted">
        {t(`chat.lesson.status.${status}`)}
      </span>
    )
  return null
}
