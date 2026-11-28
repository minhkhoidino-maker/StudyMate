import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, ApiError } from '../client'
import type { LessonView, QuizResult, QuizSubmit } from '../lessonTypes'

/** The lesson tree of a conversation, or null when it has none (CHT-17). Assumes Agent 1's
 *  endpoint answers 404 when the conversation has no lesson. Refreshed after each turn. */
export function useLesson(conversationId: number | null) {
  return useQuery({
    queryKey: ['lesson', conversationId],
    enabled: conversationId !== null,
    retry: false,
    queryFn: async () => {
      try {
        return await api<LessonView>(`/chat/conversations/${conversationId}/lesson`)
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null
        throw e
      }
    },
  })
}

/** Grade one unit quiz by code (CHT-17, message-parts.md 2.4). */
export function useSubmitQuiz(lessonId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: QuizSubmit) =>
      api<QuizResult>(`/chat/lessons/${lessonId}/quiz`, { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['lesson'] }),
  })
}
