import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type ButlerReply = Model<'ButlerReply'>
export type ButlerAction = Model<'ButlerAction'>
export type ButlerSuggestion = Model<'ButlerSuggestion'>

/** Everything a butler action may have changed: refetch it after a step or an undo. */
const CHANGED = [
  'tasks',
  'sessions',
  'today',
  'books',
  'book-cards',
  'plan',
  'lectures',
  'progress',
]

/** Send one message to the butler: a question, a command, or the own-words answer to a plan
 *  (A20). The page tells the butler where the student is. */
export function useButlerSend() {
  return useMutation({
    mutationFn: (body: Model<'ButlerMessage'>) =>
      api<ButlerReply>('/butler', { method: 'POST', body }),
  })
}

/** Run the next confirmed action of a plan (A20 live step run). */
export function useButlerStep() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (planId: string) =>
      api<ButlerReply>(`/butler/plans/${planId}/step`, { method: 'POST' }),
    onSuccess: () => CHANGED.forEach((k) => qc.invalidateQueries({ queryKey: [k] })),
  })
}

/** Stop before the next action. */
export function useButlerStop() {
  return useMutation({
    mutationFn: (planId: string) =>
      api<ButlerReply>(`/butler/plans/${planId}/stop`, { method: 'POST' }),
  })
}

/** Undo every applied action of a plan, newest first. */
export function useButlerUndo() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (planId: string) =>
      api<ButlerReply>(`/butler/plans/${planId}/undo`, { method: 'POST' }),
    onSuccess: () => {
      CHANGED.forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
      qc.invalidateQueries({ queryKey: ['butler', 'actions'] })
    },
  })
}

/** The butler's own suggestions (missions left, deadline risk, weak topic, untouched Book). */
export function useButlerSuggestions(enabled = true) {
  return useQuery({
    queryKey: ['butler', 'suggestions'],
    queryFn: () => api<ButlerSuggestion[]>('/butler/suggestions'),
    enabled,
  })
}

/** Action history with Undo (A20). */
export function useButlerActions(enabled: boolean) {
  return useQuery({
    queryKey: ['butler', 'actions'],
    queryFn: () => api<ButlerAction[]>('/butler/actions'),
    enabled,
  })
}
