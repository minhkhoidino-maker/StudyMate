import { useQuery } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type TodayView = Model<'TodayView'>
export type DailyProgress = Model<'DailyProgress'>
export type WeeklyProgress = Model<'WeeklyProgress'>
export type CourseReadiness = Model<'CourseReadiness'>

/** Today's missions, deadlines and lesson hours (DSH-01, Schedule Today tab). */
export function useToday() {
  return useQuery({ queryKey: ['today'], queryFn: () => api<TodayView>('/dashboard/today') })
}

/** Daily stars, streak, minutes, done / left (A18). */
export function useDaily(onDate?: string) {
  return useQuery({
    queryKey: ['progress', 'daily', onDate ?? 'today'],
    queryFn: () => api<DailyProgress>(`/progress/daily${onDate ? `?day=${onDate}` : ''}`),
  })
}

/** The week's totals, changes and weak topics (A18). */
export function useWeekly() {
  return useQuery({
    queryKey: ['progress', 'weekly'],
    queryFn: () => api<WeeklyProgress>('/progress/weekly'),
  })
}

/** Exam readiness per Course (PRG, Dashboard extra). */
export function useReadiness() {
  return useQuery({
    queryKey: ['progress', 'readiness'],
    queryFn: () => api<CourseReadiness[]>('/progress/readiness'),
  })
}
