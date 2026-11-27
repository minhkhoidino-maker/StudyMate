import type { Attempt } from '../api/hooks/exams'
import type { StudySession, Task } from '../api/hooks/planner'
import type { CourseProgress, TopicMastery, WeekProgress } from '../api/hooks/progress'
import { addDays, isoDate, parseDate, toMinutes } from './dates'

export type TimeOfDay = 'morning' | 'afternoon' | 'evening'
export type ReportStatus = 'great' | 'ok' | 'low' | 'start'

export interface CourseWeekBreakdown {
  courseId: number
  code: string
  name: string
  color: string
  actualMinutes: number
  plannedMinutes: number
  sharePct: number
}

export type WeeklyInsight =
  | { kind: 'missed_sessions'; count: number; timeOfDay: TimeOfDay | null }
  | { kind: 'overdue_sessions'; count: number; timeOfDay: TimeOfDay | null }
  | { kind: 'neglected_course'; codes: string[] }
  | { kind: 'cramming'; days: number; bestPct: number }
  | { kind: 'weak_topic'; topic: string; pct: number }
  | { kind: 'upcoming_load'; count: number; hours: number }
  | { kind: 'best_window'; timeOfDay: TimeOfDay }
  | { kind: 'fallback'; status: ReportStatus }

export interface WeeklyReportSummary {
  plannedMinutes: number
  actualMinutes: number
  plannedElapsedMinutes: number
  isCurrentWeek: boolean
  isFutureWeek: boolean
  completionPct: number
  pacePct: number | null
  status: ReportStatus
  targetHours: number | null
  targetPct: number | null
  deltaMinutes: number | null
  activeDays: number
  streakDays: number
  bestDay: { onDate: string; minutes: number } | null
  sessionsDone: number
  sessionsPartial: number
  sessionsMissed: number
  sessionsOverdue: number
  sessionsPlanned: number
  sessionsTotal: number
  bestTimeOfDay: TimeOfDay | null
  mostMissedTimeOfDay: TimeOfDay | null
  courseHours: CourseWeekBreakdown[]
  neglectedCourses: CourseProgress[]
  examsCount: number
  avgScorePct: number | null
  weakestTopic: { topic: string; pct: number } | null
  upcomingDeadlinesCount: number
  upcomingHoursLeft: number
  insights: WeeklyInsight[]
}

export interface WeeklyReportInput {
  week: WeekProgress
  prevWeek?: WeekProgress | null
  sessions?: StudySession[]
  tasks?: Task[]
  courses?: CourseProgress[]
  attempts?: Attempt[]
  topics?: TopicMastery[]
  weeklyTargetHours?: number | null
  now?: Date
}

function classifyTimeOfDay(time: string): TimeOfDay {
  const hour = Number(time.slice(0, 2))
  if (hour < 12) return 'morning'
  if (hour < 18) return 'afternoon'
  return 'evening'
}

function dominantTimeOfDay(sessions: StudySession[]): TimeOfDay | null {
  if (sessions.length < 2) return null
  const counts: Record<TimeOfDay, number> = { morning: 0, afternoon: 0, evening: 0 }
  for (const s of sessions) {
    counts[classifyTimeOfDay(s.start)] += 1
  }
  const ranked = (Object.entries(counts) as [TimeOfDay, number][]).sort((a, b) => b[1] - a[1])
  if (ranked[0][1] === 0 || ranked[0][1] === ranked[1][1]) return null
  return ranked[0][0]
}

function sessionDurationMinutes(s: StudySession): number {
  return Math.max(0, toMinutes(s.end) - toMinutes(s.start))
}

/** Deterministic weekly report metrics and rule-based suggestions (PRG-04). */
export function buildWeeklyReport({
  week,
  prevWeek = null,
  sessions = [],
  tasks = [],
  courses = [],
  attempts = [],
  topics = [],
  weeklyTargetHours = null,
  now = new Date(),
}: WeeklyReportInput): WeeklyReportSummary {
  const todayIso = isoDate(now)
  const weekStartIso = week.start
  const weekEndIso = isoDate(addDays(parseDate(week.start), 6))
  const isCurrentWeek = todayIso >= weekStartIso && todayIso <= weekEndIso
  const isFutureWeek = weekStartIso > todayIso

  const plannedMinutes = week.days.reduce((sum, d) => sum + d.planned_minutes, 0)
  const actualMinutes = week.days.reduce((sum, d) => sum + d.actual_minutes, 0)
  const plannedElapsedMinutes = week.days
    .filter((d) => d.on_date <= todayIso)
    .reduce((sum, d) => sum + d.planned_minutes, 0)

  const completionPct =
    plannedMinutes > 0 ? Math.min(Math.round((actualMinutes / plannedMinutes) * 100), 999) : 0
  const paceRatio =
    isCurrentWeek && plannedElapsedMinutes > 0
      ? actualMinutes / plannedElapsedMinutes
      : plannedMinutes > 0
        ? actualMinutes / plannedMinutes
        : 0
  const pacePct =
    isCurrentWeek && plannedElapsedMinutes > 0
      ? Math.min(Math.round(paceRatio * 100), 999)
      : null

  const status: ReportStatus =
    actualMinutes === 0
      ? 'start'
      : paceRatio >= 0.9
        ? 'great'
        : paceRatio >= 0.6
          ? 'ok'
          : 'low'

  const targetHours =
    weeklyTargetHours && weeklyTargetHours > 0 ? weeklyTargetHours : null
  const targetPct =
    targetHours !== null ? Math.min(Math.round((actualMinutes / 60 / targetHours) * 100), 999) : null

  const prevActualMinutes = prevWeek?.has_data
    ? prevWeek.days.reduce((sum, d) => sum + d.actual_minutes, 0)
    : null
  const deltaMinutes = prevActualMinutes !== null ? actualMinutes - prevActualMinutes : null

  const activeDays = week.days.filter((d) => d.actual_minutes > 0).length
  const sortedDays = [...week.days].sort((a, b) => b.actual_minutes - a.actual_minutes)
  const bestDay =
    sortedDays[0] && sortedDays[0].actual_minutes > 0
      ? { onDate: sortedDays[0].on_date, minutes: sortedDays[0].actual_minutes }
      : null

  let sessionsDone = 0
  let sessionsPartial = 0
  let sessionsMissed = 0
  let sessionsOverdue = 0
  let sessionsPlanned = 0
  const creditedSessions: StudySession[] = []
  const missedSessions: StudySession[] = []
  const overdueSessions: StudySession[] = []

  const nowTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`
  const isPastSession = (s: StudySession) =>
    s.on_date < todayIso || (s.on_date === todayIso && s.end <= nowTime)

  for (const s of sessions) {
    if (s.status === 'done') {
      sessionsDone += 1
      creditedSessions.push(s)
    } else if (s.status === 'partial') {
      sessionsPartial += 1
      creditedSessions.push(s)
    } else if (s.status === 'missed') {
      sessionsMissed += 1
      missedSessions.push(s)
    } else {
      sessionsPlanned += 1
      if (isPastSession(s)) {
        sessionsOverdue += 1
        overdueSessions.push(s)
      }
    }
  }

  const bestTimeOfDay = dominantTimeOfDay(creditedSessions)
  const mostMissedTimeOfDay = dominantTimeOfDay(missedSessions)

  const taskById = new Map(tasks.map((t) => [t.id, t]))
  const courseById = new Map(courses.map((c) => [c.course_id, c]))
  const courseTotals = new Map<number, { actual: number; planned: number }>()

  for (const s of sessions) {
    const task = taskById.get(s.task_id)
    if (!task) continue
    const entry = courseTotals.get(task.course_id) ?? { actual: 0, planned: 0 }
    const planned = sessionDurationMinutes(s)
    entry.planned += planned
    if (s.status === 'done' || s.status === 'partial') {
      entry.actual += s.actual_minutes ?? planned
    }
    courseTotals.set(task.course_id, entry)
  }

  const totalCourseActual = Array.from(courseTotals.values()).reduce((sum, c) => sum + c.actual, 0)
  const courseHours: CourseWeekBreakdown[] = Array.from(courseTotals.entries())
    .map(([courseId, mins]) => {
      const course = courseById.get(courseId)
      if (!course) return null
      return {
        courseId,
        code: course.code,
        name: course.name,
        color: course.color,
        actualMinutes: mins.actual,
        plannedMinutes: mins.planned,
        sharePct: totalCourseActual > 0 ? Math.round((mins.actual / totalCourseActual) * 100) : 0,
      }
    })
    .filter((item): item is CourseWeekBreakdown => item !== null)
    .sort((a, b) => b.actualMinutes - a.actualMinutes || b.plannedMinutes - a.plannedMinutes)

  const sevenDaysAheadMs = now.getTime() + 7 * 24 * 60 * 60 * 1000
  const neglectedCourses = courses
    .filter((c) => {
      if (!c.next_deadline) return false
      const dueMs = new Date(c.next_deadline).getTime()
      if (dueMs <= now.getTime() || dueMs > sevenDaysAheadMs) return false
      const studied = courseTotals.get(c.course_id)?.actual ?? 0
      return studied === 0
    })
    .slice(0, 2)

  const weekAttempts = attempts.filter((a) => {
    if (!a.submitted_at) return false
    const submittedIso = isoDate(new Date(a.submitted_at))
    return submittedIso >= weekStartIso && submittedIso <= weekEndIso
  })
  const scoredAttempts = weekAttempts.filter((a) => typeof a.score === 'number')
  const avgScorePct =
    scoredAttempts.length > 0
      ? Math.round(
          scoredAttempts.reduce((sum, a) => sum + (a.score ?? 0), 0) / scoredAttempts.length,
        )
      : null

  const weakTopics = topics
    .filter((t) => t.accuracy !== null && t.accuracy < 0.7)
    .sort((a, b) => (a.accuracy ?? 1) - (b.accuracy ?? 1))
  const weakestTopic =
    weakTopics[0] && weakTopics[0].accuracy !== null
      ? { topic: weakTopics[0].topic, pct: Math.round(weakTopics[0].accuracy * 100) }
      : null

  const upcomingTasks = tasks.filter((t) => {
    if (t.status === 'done') return false
    const dueMs = new Date(t.deadline).getTime()
    return dueMs > now.getTime() && dueMs <= sevenDaysAheadMs
  })
  const upcomingDeadlinesCount = upcomingTasks.length
  const upcomingHoursLeft =
    Math.round(
      upcomingTasks.reduce((sum, t) => sum + Math.max(0, t.est_hours - t.hours_done), 0) * 10,
    ) / 10

  const insights: WeeklyInsight[] = []

  if (sessionsMissed >= 2) {
    insights.push({
      kind: 'missed_sessions',
      count: sessionsMissed,
      timeOfDay: mostMissedTimeOfDay,
    })
  } else if (sessionsOverdue >= 2) {
    insights.push({
      kind: 'overdue_sessions',
      count: sessionsOverdue,
      timeOfDay: dominantTimeOfDay(overdueSessions),
    })
  }

  if (neglectedCourses.length > 0) {
    insights.push({
      kind: 'neglected_course',
      codes: neglectedCourses.map((c) => c.code),
    })
  }

  if (
    actualMinutes >= 120 &&
    activeDays <= 2 &&
    bestDay !== null &&
    bestDay.minutes / actualMinutes >= 0.6
  ) {
    insights.push({
      kind: 'cramming',
      days: activeDays,
      bestPct: Math.round((bestDay.minutes / actualMinutes) * 100),
    })
  }

  if (weakestTopic !== null) {
    insights.push({
      kind: 'weak_topic',
      topic: weakestTopic.topic,
      pct: weakestTopic.pct,
    })
  }

  if (upcomingDeadlinesCount > 0 && upcomingHoursLeft > 0) {
    insights.push({
      kind: 'upcoming_load',
      count: upcomingDeadlinesCount,
      hours: upcomingHoursLeft,
    })
  }

  if (bestTimeOfDay !== null && sessionsDone + sessionsPartial >= 2) {
    insights.push({ kind: 'best_window', timeOfDay: bestTimeOfDay })
  }

  if (insights.length === 0) {
    insights.push({ kind: 'fallback', status })
  }

  return {
    plannedMinutes,
    actualMinutes,
    plannedElapsedMinutes,
    isCurrentWeek,
    isFutureWeek,
    completionPct,
    pacePct,
    status,
    targetHours,
    targetPct,
    deltaMinutes,
    activeDays,
    streakDays: week.streak_days,
    bestDay,
    sessionsDone,
    sessionsPartial,
    sessionsMissed,
    sessionsOverdue,
    sessionsPlanned,
    sessionsTotal: sessions.length,
    bestTimeOfDay,
    mostMissedTimeOfDay,
    courseHours,
    neglectedCourses,
    examsCount: weekAttempts.length,
    avgScorePct,
    weakestTopic,
    upcomingDeadlinesCount,
    upcomingHoursLeft,
    insights: insights.slice(0, 3),
  }
}
