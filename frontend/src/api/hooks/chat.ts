import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, ApiError, apiStream, type Model } from '../client'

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

/** The side chats of one main conversation, newest first (CHT-19). */
export function useSideChats(mainId: number | null) {
  return useQuery({
    queryKey: ['chat', 'side', mainId],
    queryFn: () => api<Conversation[]>(`/chat/conversations/${mainId}/side`),
    enabled: mainId !== null,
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

export type ChatStreamEvent = Model<'ChatStreamEvent'>
export type ChatStreamStep = Model<'ChatStreamStep'>

/** What the assistant is doing while a message is sent: the current step and the answer text
 *  written so far (CHT-01, ADR 0014). */
export type LiveAnswer = {
  step: ChatStreamStep | null
  /** the tool behind a `running_tool` step (v1.17 ChatStreamEvent.tool) */
  tool: string | null
  /** every step of this turn in order: a turn can plan, run tools, check and rewrite */
  steps: ChatStreamStep[]
  text: string
}

const NO_ANSWER: LiveAnswer = { step: null, tool: null, steps: [], text: '' }
// Answers that were shown piece by piece before they arrived whole
const streamedAnswers = new WeakSet<ChatResponse>()

/** Send one chat message (CHT-01..05). The answer streams into `live` while it is written;
 *  the mutation resolves with the same Response as POST /chat. `live` stays until the page
 *  calls `finishLive(res)` in the same update that adds the answer, so the text never blinks. */
export function useSendMessage() {
  const qc = useQueryClient()
  const [live, setLive] = useState<LiveAnswer>(NO_ANSWER)
  const mutation = useMutation({
    mutationFn: async (body: Model<'ChatSend'>) => {
      setLive(NO_ANSWER)
      let result: ChatResponse | null = null
      let streamed = false
      let failure: ApiError | null = null
      await apiStream<ChatStreamEvent>('/chat/stream', body, (event) => {
        if (event.kind === 'status')
          setLive((prev) => ({
            ...prev,
            step: event.step ?? null,
            tool: event.tool ?? null,
            steps: event.step ? [...prev.steps, event.step] : prev.steps,
          }))
        else if (event.kind === 'delta') {
          streamed = true
          setLive((prev) => ({ ...prev, text: prev.text + event.text }))
        } else if (event.kind === 'replace')
          setLive((prev) => ({ ...prev, text: event.text ?? '' }))
        else if (event.kind === 'done') result = event.response ?? null
        else if (event.kind === 'error')
          failure = new ApiError(0, event.code ?? 'UNKNOWN', event.text ?? '', null)
      })
      if (failure) throw failure
      if (!result) throw new ApiError(0, 'NETWORK_ERROR', 'The connection was interrupted', null)
      if (streamed) streamedAnswers.add(result)
      return result as ChatResponse
    },
    onError: () => setLive(NO_ANSWER), // a half answer is not kept; the error state shows
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['conversations'] })
      qc.invalidateQueries({ queryKey: ['conversations', res.conversation_id, 'messages'] })
      qc.invalidateQueries({ queryKey: ['chat', 'side'] }) // CHT-19: a side chat was added to
    },
  })
  /** Clear the live answer; true when some of it was shown while it was written. */
  function finishLive(res: ChatResponse): boolean {
    setLive(NO_ANSWER)
    return streamedAnswers.has(res)
  }
  return Object.assign(mutation, { live, finishLive })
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
