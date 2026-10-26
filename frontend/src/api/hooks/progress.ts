import { useQuery } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type WeekProgress = Model<'WeekProgress'>
export type TopicMastery = Model<'TopicMastery'>
export type CourseProgress = Model<'CourseProgress'>

/** Get week progress (PRG-01). */
export function useWeekProgress(start: string | null) {
  return useQuery({
    queryKey: ['progress', 'week', start],
    queryFn: () => api<WeekProgress>(start ? `/progress/week?start=${start}` : '/progress/week'),
  })
}

/** Get topic mastery (PRG-02). */
export function useTopicMastery() {
  return useQuery({
    queryKey: ['progress', 'topics'],
    queryFn: () => api<TopicMastery[]>('/progress/topics'),
  })
}

/** Get course progress (PRG-03). */
export function useCourseProgress() {
  return useQuery({
    queryKey: ['progress', 'courses'],
    queryFn: () => api<CourseProgress[]>('/progress/courses'),
  })
}
