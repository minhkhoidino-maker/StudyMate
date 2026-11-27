import { describe, expect, it } from 'vitest'

import type { Attempt } from '../api/hooks/exams'
import type { StudySession, Task } from '../api/hooks/planner'
import type { CourseProgress, TopicMastery, WeekProgress } from '../api/hooks/progress'
import { buildWeeklyReport } from './weeklyReport'

const makeWeek = (
  start: string,
  days: { on_date: string; planned_minutes: number; actual_minutes: number }[],
  streakDays = 3,
): WeekProgress => ({
  start,
  days,
  has_data: days.some((d) => d.planned_minutes > 0 || d.actual_minutes > 0),
  streak_days: streakDays,
})

const makeSession = (
  id: number,
  taskId: number,
  onDate: string,
  start: string,
  end: string,
  status: StudySession['status'],
  actualMinutes: number | null = null,
): StudySession => ({
  id,
  plan_id: 1,
  task_id: taskId,
  on_date: onDate,
  start,
  end,
  status,
  locked: false,
  actual_minutes: actualMinutes,
  reason: '',
  score: null,
})

const makeTask = (
  id: number,
  courseId: number,
  deadline: string,
  estHours: number,
  hoursDone = 0,
  status: Task['status'] = 'in_progress',
): Task => ({
  id,
  user_id: 1,
  course_id: courseId,
  title: `Task ${id}`,
  type: 'assignment',
  deadline,
  est_hours: estHours,
  hours_done: hoursDone,
  priority: 'normal',
  status,
  optional: false,
  created_at: '2026-11-20T00:00:00Z',
})

const makeCourse = (
  courseId: number,
  code: string,
  nextDeadline: string | null = null,
): CourseProgress => ({
  course_id: courseId,
  code,
  name: `Course ${code}`,
  color: '#1f56d6',
  tasks_done: 1,
  tasks_total: 2,
  hours_done: 2,
  hours_planned: 5,
  next_deadline: nextDeadline,
})

describe('buildWeeklyReport (PRG-04)', () => {
  it('uses elapsed planned minutes during the current week and compares with previous week', () => {
    const now = new Date('2026-11-25T15:00:00') // Wednesday
    const week = makeWeek(
      '2026-11-23',
      [
        { on_date: '2026-11-23', planned_minutes: 60, actual_minutes: 60 },
        { on_date: '2026-11-24', planned_minutes: 60, actual_minutes: 60 },
        { on_date: '2026-11-25', planned_minutes: 60, actual_minutes: 60 },
        { on_date: '2026-11-26', planned_minutes: 120, actual_minutes: 0 },
        { on_date: '2026-11-27', planned_minutes: 120, actual_minutes: 0 },
        { on_date: '2026-11-28', planned_minutes: 0, actual_minutes: 0 },
        { on_date: '2026-11-29', planned_minutes: 0, actual_minutes: 0 },
      ],
      3,
    )
    const prevWeek = makeWeek('2026-11-16', [
      { on_date: '2026-11-16', planned_minutes: 120, actual_minutes: 120 },
    ])

    const report = buildWeeklyReport({
      week,
      prevWeek,
      weeklyTargetHours: 6,
      now,
    })

    expect(report.isCurrentWeek).toBe(true)
    expect(report.plannedElapsedMinutes).toBe(180)
    expect(report.completionPct).toBe(43)
    expect(report.pacePct).toBe(100)
    expect(report.status).toBe('great')
    expect(report.deltaMinutes).toBe(60)
    expect(report.targetPct).toBe(50)
    expect(report.activeDays).toBe(3)
  })

  it('aggregates sessions, course breakdown, neglected courses, exams and rule insights', () => {
    const now = new Date('2026-11-29T20:00:00') // Sunday end of week
    const week = makeWeek('2026-11-23', [
      { on_date: '2026-11-23', planned_minutes: 60, actual_minutes: 60 },
      { on_date: '2026-11-24', planned_minutes: 120, actual_minutes: 120 },
      { on_date: '2026-11-25', planned_minutes: 60, actual_minutes: 0 },
      { on_date: '2026-11-26', planned_minutes: 60, actual_minutes: 0 },
      { on_date: '2026-11-27', planned_minutes: 0, actual_minutes: 0 },
      { on_date: '2026-11-28', planned_minutes: 0, actual_minutes: 0 },
      { on_date: '2026-11-29', planned_minutes: 0, actual_minutes: 0 },
    ])
    const courses = [
      makeCourse(1, 'CSC10014', '2026-12-03T12:00:00Z'),
      makeCourse(2, 'MTH00001', '2026-12-02T12:00:00Z'),
    ]
    const tasks = [
      makeTask(10, 1, '2026-12-03T12:00:00Z', 5, 3),
      makeTask(20, 2, '2026-12-02T12:00:00Z', 4, 0),
    ]
    const sessions = [
      makeSession(1, 10, '2026-11-23', '09:00:00', '10:00:00', 'done', 60),
      makeSession(2, 10, '2026-11-24', '09:30:00', '11:30:00', 'done', 120),
      makeSession(3, 10, '2026-11-25', '20:00:00', '21:00:00', 'missed'),
      makeSession(4, 10, '2026-11-26', '19:00:00', '20:00:00', 'missed'),
    ]
    const attempts: Attempt[] = [
      {
        id: 1,
        exam_id: 1,
        user_id: 1,
        mode: 'practice',
        started_at: '2026-11-24T10:00:00Z',
        submitted_at: '2026-11-24T10:20:00Z',
        answers: [],
        score: 80,
      },
      {
        id: 2,
        exam_id: 2,
        user_id: 1,
        mode: 'exam',
        started_at: '2026-11-26T10:00:00Z',
        submitted_at: '2026-11-26T10:30:00Z',
        answers: [],
        score: 60,
      },
      {
        id: 3,
        exam_id: 2,
        user_id: 1,
        mode: 'exam',
        started_at: '2026-11-10T10:00:00Z',
        submitted_at: '2026-11-10T10:30:00Z',
        answers: [],
        score: 100,
      },
    ]
    const topics: TopicMastery[] = [
      { topic: 'Recursion', correct: 2, total: 5, accuracy: 0.4 },
      { topic: 'Trees', correct: 4, total: 5, accuracy: 0.8 },
    ]

    const report = buildWeeklyReport({
      week,
      sessions,
      tasks,
      courses,
      attempts,
      topics,
      now,
    })

    expect(report.sessionsDone).toBe(2)
    expect(report.sessionsMissed).toBe(2)
    expect(report.bestTimeOfDay).toBe('morning')
    expect(report.mostMissedTimeOfDay).toBe('evening')
    expect(report.courseHours).toHaveLength(1)
    expect(report.courseHours[0].code).toBe('CSC10014')
    expect(report.courseHours[0].actualMinutes).toBe(180)
    expect(report.neglectedCourses.map((c) => c.code)).toEqual(['MTH00001'])
    expect(report.examsCount).toBe(2)
    expect(report.avgScorePct).toBe(70)
    expect(report.weakestTopic).toEqual({ topic: 'Recursion', pct: 40 })
    expect(report.upcomingDeadlinesCount).toBe(2)
    expect(report.upcomingHoursLeft).toBe(6)
    expect(report.insights.map((i) => i.kind)).toEqual([
      'missed_sessions',
      'neglected_course',
      'cramming',
    ])
  })

  it('returns fallback insight when no warning rules trigger', () => {
    const now = new Date('2026-11-29T20:00:00')
    const week = makeWeek('2026-11-23', [
      { on_date: '2026-11-23', planned_minutes: 60, actual_minutes: 60 },
      { on_date: '2026-11-24', planned_minutes: 60, actual_minutes: 60 },
      { on_date: '2026-11-25', planned_minutes: 60, actual_minutes: 60 },
    ])

    const report = buildWeeklyReport({ week, now })
    expect(report.insights).toEqual([{ kind: 'fallback', status: 'great' }])
  })

  it('detects past-due unlogged planned sessions and suggests updating status', () => {
    const now = new Date('2026-11-27T12:00:00') // Friday noon
    const week = makeWeek('2026-11-23', [
      { on_date: '2026-11-23', planned_minutes: 60, actual_minutes: 0 },
      { on_date: '2026-11-27', planned_minutes: 120, actual_minutes: 0 },
    ])
    const sessions = [
      makeSession(1, 10, '2026-11-23', '09:00:00', '10:00:00', 'planned'),
      makeSession(2, 10, '2026-11-27', '09:00:00', '10:00:00', 'planned'), // ended 10:00 <= 12:00
      makeSession(3, 10, '2026-11-27', '14:00:00', '15:00:00', 'planned'), // future
    ]

    const report = buildWeeklyReport({ week, sessions, now })
    expect(report.sessionsMissed).toBe(0)
    expect(report.sessionsOverdue).toBe(2)
    expect(report.insights[0]).toEqual({
      kind: 'overdue_sessions',
      count: 2,
      timeOfDay: 'morning',
    })
  })
})
