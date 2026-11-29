import { beforeEach, describe, expect, it } from 'vitest'

import {
  addDraft,
  clearDrafts,
  draftKey,
  isFreshDraft,
  markFreshDrafts,
  overlaySessions,
  overlayTasks,
  removeDraft,
  resetDraftsForTests,
  undoLast,
  type ScheduleDraft,
  type StoredDraft,
} from './scheduleDrafts'
import type { StudySession, Task } from './planner'

const move: ScheduleDraft = {
  op: 'session_move',
  task_id: 1,
  session_id: 7,
  title: 'Lab 3',
  session_patch: { on_date: '2026-12-04', start: '14:00:00', end: '15:30:00' },
}
const done: ScheduleDraft = {
  op: 'task_done',
  task_id: 2,
  title: 'Report',
  task_patch: { status: 'done' },
}

// the store reads the live module state through the overlay helpers' input, so this mirrors it
function stored(...drafts: ScheduleDraft[]): StoredDraft[] {
  return drafts.map((draft) => ({ id: draftKey(draft), draft, createdAt: 0 }))
}

describe('schedule draft store (CHT-02)', () => {
  beforeEach(() => resetDraftsForTests())

  it('marks only the drafts of an answer that just arrived as fresh, also inside a picker', () => {
    const picker = {
      type: 'task_pick',
      payload: { options: [{ label: 'Lab 3', card: { type: 'schedule_draft', payload: move } }] },
    }
    expect(isFreshDraft(draftKey(move))).toBe(false)
    markFreshDrafts({ action: picker, parts: [] })
    expect(isFreshDraft(draftKey(move))).toBe(true)
    expect(isFreshDraft(draftKey(done))).toBe(false)
  })

  it('adds a draft once, however often its card is shown', () => {
    expect(addDraft(move)).toBe(true)
    expect(addDraft(move)).toBe(false)
    expect(addDraft({ ...move })).toBe(false) // same content, same card
    expect(addDraft(done)).toBe(true)
  })

  it('undo removes the newest draft and it does not come back when the card shows again', () => {
    addDraft(move)
    addDraft(done)
    expect(undoLast()?.draft).toEqual(done)
    expect(addDraft(done)).toBe(false) // already undone: a re-rendered card must not re-add it
    expect(undoLast()?.draft).toEqual(move)
    expect(undoLast()).toBeUndefined()
  })

  it('removes one draft by id and clears the rest', () => {
    addDraft(move)
    addDraft(done)
    removeDraft(draftKey(move))
    expect(undoLast()?.draft).toEqual(done)
    addDraft({ ...done, task_id: 3 })
    clearDrafts()
    expect(undoLast()).toBeUndefined()
  })
})

describe('draft overlay on the schedule', () => {
  const sessions = [
    { id: 7, task_id: 1, on_date: '2026-12-01', start: '09:00:00', end: '10:30:00' },
    { id: 8, task_id: 1, on_date: '2026-12-02', start: '09:00:00', end: '10:00:00' },
  ] as unknown as StudySession[]

  it('draws a moved session at its new place and fades the old place', () => {
    const shown = overlaySessions(sessions, stored(move))
    expect(shown).toHaveLength(3)
    expect(shown.find((s) => s.draft === 'from')).toMatchObject({ id: 7, on_date: '2026-12-01' })
    expect(shown.find((s) => s.draft === 'to')).toMatchObject({
      id: 7,
      on_date: '2026-12-04',
      start: '14:00:00',
    })
    expect(shown.find((s) => s.id === 8)?.draft).toBeUndefined()
  })

  it('skips the new place when it is outside the shown range, and marks a skip', () => {
    const shown = overlaySessions(sessions, stored(move), {
      start: '2026-12-01',
      end: '2026-12-03',
    })
    expect(shown.some((s) => s.draft === 'to')).toBe(false)
    const skipped = overlaySessions(
      sessions,
      stored({ op: 'session_skip', task_id: 1, session_id: 8, title: 'Lab 3' }),
    )
    expect(skipped.find((s) => s.id === 8)?.draft).toBe('skip')
  })

  it('shows a drafted task value with a marker and leaves other tasks alone', () => {
    const tasks = [
      { id: 2, status: 'todo', priority: 'normal' },
      { id: 3, status: 'todo', priority: 'normal' },
    ] as unknown as Task[]
    const shown = overlayTasks(tasks, stored(done))
    expect(shown[0]).toMatchObject({ id: 2, status: 'done', drafted: true })
    expect(shown[1]).toBe(tasks[1])
  })
})
