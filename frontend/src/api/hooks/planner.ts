import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { markPlanChanged } from '../../lib/replan'
import { api, ApiError, type Model } from '../client'

export type Task = Model<'Task'>
export type FreeSlot = Model<'FreeSlot'>
export type StudyPlan = Model<'StudyPlan'>
export type StudySession = Model<'StudySession'>
export type SessionCreate = Model<'SessionCreate'>
export type TodayView = Model<'TodayView'>
export type StudySuggestion = Model<'StudySuggestion'>
export type ActionCard = Model<'ActionCard'>

/** List tasks (SCH-02). */
export function useTasks() {
  return useQuery({
    queryKey: ['tasks'],
    queryFn: () => api<Task[]>('/tasks'),
  })
}

/** Create a task (SCH-02). */
export function useCreateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'TaskCreate'>) => api<Task>('/tasks', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Update a task (SCH-08). */
export function useUpdateTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'TaskUpdate'> }) =>
      api<Task>(`/tasks/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Delete a task (SCH-08). */
export function useDeleteTask() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/tasks/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Parse tasks (DSH-05). */
export function useParseTasks() {
  return useMutation({
    mutationFn: (body: Model<'QuickAdd'>) =>
      api<ActionCard>('/tasks/parse', { method: 'POST', body }),
  })
}

/** List free slots (SCH-03). */
export function useFreeSlots() {
  return useQuery({
    queryKey: ['free-slots'],
    queryFn: () => api<FreeSlot[]>('/free-slots'),
  })
}

/** Replace weekly free slots (SCH-03). */
export function useReplaceWeeklySlots() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'FreeSlotCreate'>[]) =>
      api<FreeSlot[]>('/free-slots/weekly', { method: 'PUT', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['free-slots'] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Create a free slot (SCH-03). */
export function useCreateSlot() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'FreeSlotCreate'>) =>
      api<FreeSlot>('/free-slots', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['free-slots'] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Update a free slot's course or label (SCH-03). */
export function useUpdateSlot() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'FreeSlotUpdate'> }) =>
      api<FreeSlot>(`/free-slots/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['free-slots'] })
    },
  })
}

/** Delete a free slot (SCH-03). */
export function useDeleteSlot() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/free-slots/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['free-slots'] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

/** Generate a study plan (SCH-04). */
export function useGeneratePlan() {
  return useMutation({
    mutationFn: () => api<StudyPlan>('/plans/generate', { method: 'POST' }),
  })
}

/** Accept a study plan (SCH-04). */
export function useAcceptPlan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<StudyPlan>(`/plans/${id}/accept`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plan'] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}

/** Get current study plan (SCH-01). */
export function useCurrentPlan() {
  return useQuery({
    queryKey: ['plan'],
    queryFn: async () => {
      try {
        return await api<StudyPlan>('/plans/current')
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null
        throw e
      }
    },
  })
}

/** List study sessions (SCH-01). */
export function useSessions(start: string, end: string) {
  return useQuery({
    queryKey: ['sessions', start, end],
    queryFn: () => api<StudySession[]>(`/sessions?start=${start}&end=${end}`),
  })
}

/** Update a study session (SCH-06). */
export function useUpdateSession() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'SessionUpdate'> }) =>
      api<StudySession>(`/sessions/${id}`, { method: 'PATCH', body }),
    onSuccess: (_session, { body }) => {
      if (body.status === 'missed') markPlanChanged() // SCH-07: offer a replan
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['progress'] })
      qc.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

/** Create a study session manually (SCH-01). */
export function useCreateSession() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'SessionCreate'>) =>
      api<StudySession>('/sessions', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['progress'] })
      qc.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

/** Delete an individual study session (SCH-01). */
export function useDeleteSession() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (sessionId: number) => api<void>(`/sessions/${sessionId}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.invalidateQueries({ queryKey: ['tasks'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['progress'] })
      qc.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

/** Get today's view (DSH-01). */
export function useToday() {
  return useQuery({
    queryKey: ['dashboard', 'today'],
    queryFn: () => api<TodayView>('/dashboard/today'),
  })
}

/** Get next study suggestion (DSH-03). */
export function useNextSuggestion() {
  return useQuery({
    queryKey: ['dashboard', 'next'],
    queryFn: () => api<StudySuggestion>('/dashboard/next'),
  })
}
