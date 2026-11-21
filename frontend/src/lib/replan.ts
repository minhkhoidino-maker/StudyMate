import type { Model } from '../api/client'

type Plan = Model<'StudyPlan'>
type Task = Model<'Task'>

/** Set on this device when something the plan depends on changed; cleared by Update or Dismiss. */
export const REPLAN_FLAG = 'studymate.freeTimeChanged'

/**
 * SCH-07: remember that the plan is out of date: free time was saved, a task changed, or a
 * session was marked missed. The Schedule page shows "Your plan changed. Update it?" until the
 * student updates the plan or dismisses the bar.
 */
export function markPlanChanged(): void {
  try {
    localStorage.setItem(REPLAN_FLAG, '1')
  } catch {
    // storage blocked: no replan reminder
  }
}

/**
 * SCH-07: should the "Your plan changed. Update it?" bar show on the Schedule page?
 *
 * Yes while the change flag is set (see markPlanChanged) or when a task was created after the
 * current plan (or after the last Dismiss). Missed sessions raise the flag when they are marked.
 * The plan's own missed sessions are not counted: every new plan keeps them as history, so
 * counting them kept the bar on screen after every update.
 */
export function planOutdated(
  plan: Plan | null | undefined,
  tasks: Task[],
  { flag, dismissedAt }: { flag: boolean; dismissedAt: number },
): boolean {
  if (!plan) return false
  if (flag) return true
  const since = Math.max(new Date(plan.created_at).getTime(), dismissedAt)
  return tasks.some((task) => new Date(task.created_at).getTime() > since)
}
