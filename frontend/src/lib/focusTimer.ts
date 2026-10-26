import { useSyncExternalStore } from 'react'

/**
 * Focus timer state (SCH-12). Lives outside React and in localStorage, so it survives page
 * changes and reloads. Times are stored as epoch milliseconds, so a closed tab keeps counting.
 */
export type FocusState = {
  sessionId: number | null
  title: string
  phase: 'focus' | 'break'
  focusMinutes: number
  breakMinutes: number
  endsAt: number | null // null = paused
  remainingMs: number // used while paused
  focusedMs: number // total focused time, logged as actual minutes
  phaseStartedAt: number | null
}

const KEY = 'studymate.focus'
const listeners = new Set<() => void>()

function load(): FocusState | null {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as FocusState) : null
  } catch {
    return null
  }
}

let state: FocusState | null = load()

function save(next: FocusState | null) {
  state = next
  try {
    if (next) localStorage.setItem(KEY, JSON.stringify(next))
    else localStorage.removeItem(KEY)
  } catch {
    // storage blocked: the timer still works until the page reloads
  }
  listeners.forEach((l) => l())
}

export function useFocus(): FocusState | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => state,
  )
}

/** Start a 25/5 Pomodoro for a session (lengths adjustable in the widget). */
export function startFocus(
  sessionId: number | null,
  title: string,
  focusMinutes = 25,
  breakMinutes = 5,
) {
  const now = Date.now()
  save({
    sessionId,
    title,
    phase: 'focus',
    focusMinutes,
    breakMinutes,
    endsAt: now + focusMinutes * 60_000,
    remainingMs: focusMinutes * 60_000,
    focusedMs: 0,
    phaseStartedAt: now,
  })
}

/** Milliseconds left in the current phase. */
export function remaining(s: FocusState, now = Date.now()): number {
  return s.endsAt === null ? s.remainingMs : Math.max(s.endsAt - now, 0)
}

export function pauseOrResume() {
  if (!state) return
  const now = Date.now()
  if (state.endsAt === null) {
    save({ ...state, endsAt: now + state.remainingMs, phaseStartedAt: now })
  } else {
    const focused = state.phase === 'focus' && state.phaseStartedAt ? now - state.phaseStartedAt : 0
    save({
      ...state,
      endsAt: null,
      remainingMs: remaining(state, now),
      focusedMs: state.focusedMs + focused,
      phaseStartedAt: null,
    })
  }
}

/** Move to the next phase when the current one ends (focus → break → focus …). */
export function nextPhase() {
  if (!state) return
  const now = Date.now()
  const focused = state.phase === 'focus' && state.phaseStartedAt ? now - state.phaseStartedAt : 0
  const phase = state.phase === 'focus' ? 'break' : 'focus'
  const minutes = phase === 'focus' ? state.focusMinutes : state.breakMinutes
  save({
    ...state,
    phase,
    endsAt: now + minutes * 60_000,
    remainingMs: minutes * 60_000,
    focusedMs: state.focusedMs + focused,
    phaseStartedAt: now,
  })
}

/** Stop and return the focused minutes to log. */
export function stopFocus(): { sessionId: number | null; minutes: number } {
  if (!state) return { sessionId: null, minutes: 0 }
  const now = Date.now()
  const focused = state.phase === 'focus' && state.phaseStartedAt ? now - state.phaseStartedAt : 0
  const result = {
    sessionId: state.sessionId,
    minutes: Math.round((state.focusedMs + focused) / 60_000),
  }
  save(null)
  return result
}

export function setLengths(focusMinutes: number, breakMinutes: number) {
  if (state) save({ ...state, focusMinutes, breakMinutes })
}
