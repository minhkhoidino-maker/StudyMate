import { describe, expect, it } from 'vitest'

import type { Model } from '../api/client'
import { planOutdated } from './replan'

type Plan = Model<'StudyPlan'>
type Task = Model<'Task'>

const plan = (createdAt: string, sessions: { on_date: string; end: string; status: string }[]) =>
  ({ created_at: createdAt, sessions }) as unknown as Plan
const task = (createdAt: string) => ({ created_at: createdAt }) as unknown as Task
const none = { flag: false, dismissedAt: 0 }

// Times are local wall-clock, like the app's dates
const at = (local: string) => new Date(local).toISOString()

describe('planOutdated (SCH-07 "Your plan changed" bar)', () => {
  it('stays hidden after an update that kept missed sessions, past or future', () => {
    // the bug: every new plan keeps missed sessions as history, so the bar never went away
    const p = plan(at('2026-11-21T09:00:00'), [
      { on_date: '2026-11-20', end: '15:00:00', status: 'missed' },
      { on_date: '2026-11-21', end: '18:00:00', status: 'missed' },
      { on_date: '2026-11-22', end: '11:00:00', status: 'planned' },
    ])
    expect(planOutdated(p, [], none)).toBe(false)
  })

  it('shows while the change flag is set (free time saved, task changed, session missed)', () => {
    const p = plan(at('2026-11-21T09:00:00'), [])
    expect(planOutdated(p, [], { flag: true, dismissedAt: 0 })).toBe(true)
  })

  it('shows for a task created after the plan, until Dismiss', () => {
    const p = plan(at('2026-11-21T09:00:00'), [])
    const newTask = [task(at('2026-11-21T10:00:00'))]
    expect(planOutdated(p, [task(at('2026-11-21T08:00:00'))], none)).toBe(false)
    expect(planOutdated(p, newTask, none)).toBe(true)
    const dismissed = new Date('2026-11-21T10:30:00').getTime()
    expect(planOutdated(p, newTask, { flag: false, dismissedAt: dismissed })).toBe(false)
  })

  it('never shows without a plan', () => {
    expect(
      planOutdated(null, [task(at('2026-11-21T10:00:00'))], { flag: true, dismissedAt: 0 }),
    ).toBe(false)
  })
})
