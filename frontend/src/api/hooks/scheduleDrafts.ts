import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'

import { api, ApiError, type Model } from '../client'
import { errorText } from '../../lib/apiError'
import type { StudySession, Task } from './planner'

/**
 * Schedule drafts from chat (CHT-02, ADR 0019). A `schedule_draft` card is one unsaved change.
 * Drafts live in session storage until the student presses Save; Undo and closing the tab write
 * nothing. The backend's `ScheduleDraft` is not an endpoint body, so it is not in the generated
 * types: it is composed here from the generated `TaskUpdate` and `SessionUpdate`.
 */
export type ScheduleDraft = {
  op: 'task_done' | 'task_deadline' | 'task_priority' | 'session_move' | 'session_skip'
  task_id: number
  session_id?: number | null
  title: string
  task_patch?: Model<'TaskUpdate'> | null
  session_patch?: Model<'SessionUpdate'> | null
}

export type StoredDraft = {
  id: string
  draft: ScheduleDraft
  createdAt: number
  /** The translated reason the last Save of this draft failed. */
  error?: string
}

const KEY = 'studymate.scheduleDrafts'
const RESOLVED_KEY = 'studymate.scheduleDraftsResolved'

const EMPTY: StoredDraft[] = []

let drafts: StoredDraft[] = load<StoredDraft[]>(KEY, EMPTY)
let resolved: Record<string, 'saved' | 'undone'> = load(RESOLVED_KEY, {})
const listeners = new Set<() => void>()

function load<T>(key: string, fallback: T): T {
  try {
    const raw = sessionStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

function persist() {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(drafts))
    sessionStorage.setItem(RESOLVED_KEY, JSON.stringify(resolved))
  } catch {
    // storage blocked: the drafts still work until the page closes
  }
}

function emit() {
  persist()
  listeners.forEach((l) => l())
}

/** A stable id of a draft, used to add one card only once. */
export function draftKey(draft: ScheduleDraft): string {
  return JSON.stringify([
    draft.op,
    draft.task_id,
    draft.session_id ?? null,
    draft.task_patch ?? null,
    draft.session_patch ?? null,
  ])
}

// Drafts of answers that arrived in this visit. Only these go on the schedule by themselves: a
// card from an old chat may have been saved in another tab already, so it waits for a click.
const fresh = new Set<string>()

/** Remember the schedule_draft cards anywhere in a chat answer that just arrived (ADR 0019). */
export function markFreshDrafts(response: unknown): void {
  const walk = (value: unknown) => {
    if (Array.isArray(value)) return value.forEach(walk)
    if (value === null || typeof value !== 'object') return
    const obj = value as Record<string, unknown>
    if (obj.type === 'schedule_draft' && obj.payload && typeof obj.payload === 'object') {
      fresh.add(draftKey(obj.payload as ScheduleDraft))
    }
    Object.values(obj).forEach(walk)
  }
  walk(response)
}

/** True when the draft came with an answer of this visit (see markFreshDrafts). */
export function isFreshDraft(key: string): boolean {
  return fresh.has(key)
}

/** Add a draft; the same draft (same card, shown again) is added only once, and never again once
 *  it was saved or undone. Returns true when it was added. */
export function addDraft(draft: ScheduleDraft, key: string = draftKey(draft)): boolean {
  if (drafts.some((d) => d.id === key) || resolved[key]) return false
  drafts = [...drafts, { id: key, draft, createdAt: Date.now() }]
  emit()
  return true
}

/** Remove the newest draft (Undo in the bar). Returns the removed draft. */
export function undoLast(): StoredDraft | undefined {
  const last = drafts[drafts.length - 1]
  if (!last) return undefined
  removeDraft(last.id)
  return last
}

/** Remove one draft (Undo on its card). */
export function removeDraft(id: string): void {
  if (!drafts.some((d) => d.id === id)) return
  drafts = drafts.filter((d) => d.id !== id)
  resolved = { ...resolved, [id]: 'undone' }
  emit()
}

/** Throw every draft away. */
export function clearDrafts(): void {
  if (drafts.length === 0) return
  const next = { ...resolved }
  for (const d of drafts) next[d.id] = 'undone'
  drafts = []
  resolved = next
  emit()
}

function markSaved(ids: string[], errors: Record<string, string>) {
  const next = { ...resolved }
  for (const id of ids) next[id] = 'saved'
  resolved = next
  drafts = drafts
    .filter((d) => !ids.includes(d.id))
    .map((d) => (errors[d.id] ? { ...d, error: errors[d.id] } : d))
  emit()
}

/** Test helper: back to an empty store. */
export function resetDraftsForTests(): void {
  drafts = EMPTY
  resolved = {}
  emit()
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** The unsaved drafts, oldest first, live. */
export function useScheduleDrafts(): StoredDraft[] {
  return useSyncExternalStore(
    subscribe,
    () => drafts,
    () => EMPTY,
  )
}

/** What happened to a draft: still waiting, or saved or undone. */
export function useDraftStatus(id: string): 'pending' | 'saved' | 'undone' {
  return useSyncExternalStore(
    subscribe,
    () => (drafts.some((d) => d.id === id) ? 'pending' : (resolved[id] ?? 'pending')),
    () => 'pending',
  )
}

function clean<T extends object>(patch: T | null | undefined): Partial<T> {
  return Object.fromEntries(
    Object.entries(patch ?? {}).filter(([, v]) => v !== null && v !== undefined),
  ) as Partial<T>
}

/** Send one draft to the normal planner API (PATCH /tasks/{id}, PATCH /sessions/{id}, DELETE). */
export async function sendDraft(d: ScheduleDraft): Promise<void> {
  if (d.op === 'session_skip') {
    await api<void>(`/sessions/${d.session_id}`, { method: 'DELETE' })
  } else if (d.op === 'session_move') {
    await api<StudySession>(`/sessions/${d.session_id}`, {
      method: 'PATCH',
      body: clean(d.session_patch),
    })
  } else {
    await api<Task>(`/tasks/${d.task_id}`, { method: 'PATCH', body: clean(d.task_patch) })
  }
}

/**
 * Save every draft in order. Saved drafts leave the store; a failed one stays with its
 * translated error so the student can undo it or fix the cause.
 */
export function useSaveDrafts() {
  const qc = useQueryClient()
  const { t } = useTranslation()
  return useMutation({
    mutationFn: async (): Promise<{ saved: number; failed: number }> => {
      const saved: string[] = []
      const errors: Record<string, string> = {}
      for (const item of [...drafts]) {
        try {
          await sendDraft(item.draft)
          saved.push(item.id)
        } catch (e) {
          errors[item.id] =
            e instanceof ApiError && e.status === 404 ? t('chat.actions.gone') : errorText(t, e)
        }
      }
      markSaved(saved, errors)
      return { saved: saved.length, failed: Object.keys(errors).length }
    },
    onSettled: () => {
      for (const key of ['tasks', 'sessions', 'plan', 'dashboard', 'progress']) {
        qc.invalidateQueries({ queryKey: [key] })
      }
    },
  })
}

/** The sessions as they will look after Save: a moved session at its new place (`draft: 'to'`)
 *  next to a faded copy at its old place (`'from'`); a skipped one only faded. */
export type ShownSession = StudySession & { draft?: 'to' | 'from' | 'skip' }

export function overlaySessions(
  sessions: StudySession[],
  stored: StoredDraft[],
  range?: { start: string; end: string },
): ShownSession[] {
  const moves = new Map<number, ScheduleDraft>()
  for (const { draft } of stored) {
    if (draft.session_id != null && (draft.op === 'session_move' || draft.op === 'session_skip')) {
      moves.set(draft.session_id, draft)
    }
  }
  if (moves.size === 0) return sessions
  const shown: ShownSession[] = []
  for (const s of sessions) {
    const draft = moves.get(s.id)
    if (!draft) {
      shown.push(s)
    } else if (draft.op === 'session_skip') {
      shown.push({ ...s, draft: 'skip' })
    } else {
      shown.push({ ...s, draft: 'from' })
    }
  }
  // The new place of a moved session may be on a day the fetched range does not hold
  for (const [id, draft] of moves) {
    const patch = draft.session_patch
    const base = sessions.find((s) => s.id === id)
    if (draft.op !== 'session_move' || !patch || !base) continue
    const moved: ShownSession = {
      ...base,
      on_date: patch.on_date ?? base.on_date,
      start: patch.start ?? base.start,
      end: patch.end ?? base.end,
      draft: 'to',
    }
    if (!range || (moved.on_date >= range.start && moved.on_date <= range.end)) shown.push(moved)
  }
  return shown
}

/** The tasks as they will look after Save (deadline, priority, done), marked `drafted`. */
export type ShownTask = Task & { drafted?: boolean }

export function overlayTasks(tasks: Task[], stored: StoredDraft[]): ShownTask[] {
  const patches = new Map<number, Model<'TaskUpdate'>>()
  for (const { draft } of stored) {
    if (draft.op.startsWith('task_') && draft.task_patch) {
      patches.set(draft.task_id, { ...patches.get(draft.task_id), ...clean(draft.task_patch) })
    }
  }
  if (patches.size === 0) return tasks
  return tasks.map((task) => {
    const patch = patches.get(task.id)
    return patch ? ({ ...task, ...patch, drafted: true } as ShownTask) : task
  })
}
