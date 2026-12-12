import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Task = Model<'Task'>
export type StudySession = Model<'StudySession'>
export type FreeSlot = Model<'FreeSlot'>
export type WeekProgress = Model<'WeekProgress'>
export type StudyPrefs = Model<'StudyPreferences'>

const CHANGED = ['tasks', 'sessions', 'today', 'plan', 'progress', 'book-cards']
function refresh(qc: ReturnType<typeof useQueryClient>) {
  CHANGED.forEach((k) => void qc.invalidateQueries({ queryKey: [k] }))
}

export function useTasks(courseId?: number) {
  return useQuery({
    queryKey: ['tasks', courseId ?? 'all'],
    queryFn: () => api<Task[]>(`/tasks${courseId ? `?course_id=${courseId}` : ''}`),
  })
}

export function useCreateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'TaskCreate'>) => api<Task>('/tasks', { method: 'POST', body }),
    onSuccess: () => refresh(qc),
  })
}

/** A sentence → task fields, checked by the student before saving (SCH-01, AI-first). */
export function useParseTask() {
  return useMutation({
    mutationFn: (text: string) =>
      api<Model<'ActionCard'>>('/tasks/parse', { method: 'POST', body: { text } }),
  })
}

export function useUpdateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'TaskUpdate'> & { id: number }) =>
      api<Task>(`/tasks/${id}`, { method: 'PATCH', body }),
    onSuccess: () => refresh(qc),
  })
}

export function useDeleteTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/tasks/${id}`, { method: 'DELETE' }),
    onSuccess: () => refresh(qc),
  })
}

/** Study sessions between two dates (Calendar tab). */
export function useSessions(start: string, end: string) {
  return useQuery({
    queryKey: ['sessions', start, end],
    queryFn: () => api<StudySession[]>(`/sessions?start=${start}&end=${end}`),
  })
}

/** Mark a mission done / partial / missed, move it or lock it (SCH-06). */
export function useUpdateSession() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'SessionUpdate'> & { id: number }) =>
      api<StudySession>(`/sessions/${id}`, { method: 'PATCH', body }),
    onSuccess: () => refresh(qc),
  })
}

export function useDeleteSession() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/sessions/${id}`, { method: 'DELETE' }),
    onSuccess: () => refresh(qc),
  })
}

/** Rebuild the plan now (SCH-04); the planner also replans on its own (S10). */
export function useGeneratePlan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<Model<'StudyPlan'>>('/plans/generate', { method: 'POST' }),
    onSuccess: () => refresh(qc),
  })
}

export function usePrioritySuggestion() {
  return useQuery({
    queryKey: ['plan', 'priority-suggestion'],
    queryFn: () => api<Model<'PrioritySuggestion'> | null>('/plans/priority-suggestion'),
  })
}

export function useAnswerPrioritySuggestion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'PrioritySuggestionAnswer'>) =>
      api<unknown>('/plans/priority-suggestion', { method: 'POST', body }),
    onSuccess: () => refresh(qc),
  })
}

/** Planned vs studied minutes per day of a week (weekly ring). */
export function useWeek(start?: string) {
  return useQuery({
    queryKey: ['progress', 'week', start ?? 'this'],
    queryFn: () => api<WeekProgress>(`/progress/week${start ? `?start=${start}` : ''}`),
  })
}

export function useFreeSlots() {
  return useQuery({ queryKey: ['free-slots'], queryFn: () => api<FreeSlot[]>('/free-slots') })
}

export function useStudyPrefs() {
  return useQuery({
    queryKey: ['study-preferences'],
    queryFn: () => api<StudyPrefs>('/settings/study-preferences'),
  })
}

export function useUpdateStudyPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'StudyPreferencesUpdate'>) =>
      api<StudyPrefs>('/settings/study-preferences', { method: 'PATCH', body }),
    onSuccess: (data) => {
      qc.setQueryData(['study-preferences'], data)
      refresh(qc)
    },
  })
}

/** Log minutes studied from the focus timer (A22). */
export function useLogStudyTime() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'StudyTimeCreate'>) =>
      api<unknown>('/study-time', { method: 'POST', body }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['progress'] }),
  })
}
