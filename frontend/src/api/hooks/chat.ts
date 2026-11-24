import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, ApiError, type Model } from '../client'

export type ChatResponse = Model<'Response'>
export type Message = Model<'Message'>
export type Conversation = Model<'Conversation'>

/** True when the server says the conversation does not exist for this user (deleted, or
 * an old link from another account) (CHT-08). */
export function isMissingConversation(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404
}

export function useConversations() {
  return useQuery({
    queryKey: ['conversations'],
    queryFn: () => api<Conversation[]>('/conversations'),
  })
}

export function useMessages(conversationId: number | null) {
  return useQuery({
    queryKey: ['conversations', conversationId, 'messages'],
    queryFn: () => api<Message[]>(`/conversations/${conversationId}/messages`),
    enabled: conversationId !== null,
    retry: (count, error) => !isMissingConversation(error) && count < 1,
  })
}

/** Send one chat message (CHT-01..05). */
export function useSendMessage() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'ChatSend'>) => api<ChatResponse>('/chat', { method: 'POST', body }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['conversations'] })
      qc.invalidateQueries({ queryKey: ['conversations', res.conversation_id, 'messages'] })
    },
  })
}

/** Search conversations by title (CHT-08). */
export function useSearchConversations(q: string) {
  return useQuery({
    queryKey: ['conversations', 'search', q],
    queryFn: () => api<Conversation[]>(`/conversations?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length > 0,
  })
}

/** Rename or pin a conversation (CHT-08). */
export function useUpdateConversation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'ConversationUpdate'> }) =>
      api<Conversation>(`/conversations/${id}`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['conversations'] }),
  })
}

/** Delete a conversation and its logs (CHT-08). */
export function useDeleteConversation() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/conversations/${id}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['conversations'] }),
  })
}

/** Thumbs up/down with an optional reason (CHT-09). */
export function useFeedback() {
  return useMutation({
    mutationFn: (body: Model<'Feedback'>) =>
      api<void>(`/messages/${body.message_id}/feedback`, { method: 'POST', body }),
  })
}

/** Four suggested prompts from rules (CHT-13). */
export function useSuggestions() {
  return useQuery({
    queryKey: ['chat', 'suggestions'],
    queryFn: () => api<string[]>('/chat/suggestions'),
    staleTime: 60_000,
  })
}
