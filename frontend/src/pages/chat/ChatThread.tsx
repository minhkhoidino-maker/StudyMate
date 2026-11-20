import { FileText, Info, Mic, Paperclip, Send, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Model } from '../../api/client'
import {
  isMissingConversation,
  useFeedback,
  useMessages,
  useSendMessage,
  useSuggestions,
  type ChatResponse,
} from '../../api/hooks/chat'
import { useFiles } from '../../api/hooks/library'
import { Segmented } from '../../components/ui/Form'
import { ErrorState } from '../../components/ui/States'
import { ActionCardView } from './ActionCards'

type Turn = {
  role: 'user' | 'assistant'
  text: string
  response?: ChatResponse
  messageId?: number | null
}
type Level = Model<'ExplainLevel'>
type Props = {
  pageContext?: string | null
  compact?: boolean
  conversationId?: number | null
  onConversation?: (id: number) => void
  /** The conversation no longer exists for this user; the thread already started a new one. */
  onMissingConversation?: () => void
  initialFileId?: number | null
  initialText?: string | null
}

const DRAFT_KEY = 'studymate.chatDraft'
export const SHOW_WHY_KEY = 'studymate.showWhy'

function readPref(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

type SpeechRecognitionLike = {
  lang: string
  interimResults: boolean
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

/**
 * One conversation: messages, sources, clarify chips, action cards, feedback, "why" panel,
 * explanation level, voice input, attachments (CHT-01..13).
 */
export function ChatThread({
  pageContext = null,
  compact = false,
  conversationId: initialId = null,
  onConversation,
  onMissingConversation,
  initialFileId = null,
  initialText = null,
}: Props) {
  const { t, i18n } = useTranslation()
  const [conversationId, setConversationId] = useState<number | null>(initialId)
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState(() => initialText ?? readPref(DRAFT_KEY, ''))
  const [level, setLevel] = useState<Level>('normal')
  const [attached, setAttached] = useState<number[]>(initialFileId ? [initialFileId] : [])
  const [picking, setPicking] = useState(false)
  const [listening, setListening] = useState(false)
  const [gone, setGone] = useState(false) // CHT-08: the opened conversation no longer exists
  const recognizer = useRef<SpeechRecognitionLike | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const send = useSendMessage()
  const history = useMessages(initialId)
  const suggestions = useSuggestions()
  const files = useFiles({})
  const showWhy = readPref(SHOW_WHY_KEY, '1') === '1'

  useEffect(() => {
    setConversationId(initialId)
    setTurns([])
  }, [initialId])

  // An old link (another account, or a deleted chat): start a new conversation instead of
  // failing on every message (CHT-08)
  useEffect(() => {
    if (!isMissingConversation(history.error)) return
    setConversationId(null)
    setTurns([])
    setGone(true)
    onMissingConversation?.()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [history.error])

  // Reopening a chat: rebuild turns (and cards) from stored messages (CHT-08)
  useEffect(() => {
    if (!history.data || turns.length) return
    setTurns(
      history.data.map((m) => ({
        role: m.role === 'user' ? 'user' : 'assistant',
        text: m.text,
        messageId: m.id,
        response:
          m.role === 'user'
            ? undefined
            : ({
                route: m.route ?? 'fallback',
                text: m.text,
                sources: m.sources,
                action: m.action ?? null,
                quick_replies: [],
                checks_passed: [],
                message_id: m.id,
              } as ChatResponse),
      })),
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [history.data])

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_KEY, text) // ACC-04: unsent text survives a session timeout
    } catch {
      // storage blocked
    }
  }, [text])

  useEffect(() => {
    // braces matter: newer Chrome returns a Promise from scrollIntoView, and an effect must
    // return nothing or a cleanup function
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [turns.length, send.isPending])

  async function submit(value: string) {
    const trimmed = value.trim()
    if (!trimmed || send.isPending) return
    setText('')
    setTurns((prev) => [...prev, { role: 'user', text: trimmed }])
    const body = {
      text: trimmed,
      conversation_id: conversationId,
      page_context: pageContext,
      attached_file_ids: attached,
      explain_level: level,
    }
    let res: ChatResponse
    try {
      res = await send.mutateAsync(body)
    } catch (error) {
      // The conversation was deleted meanwhile (e.g. in another tab): resend once as a new
      // chat, so the student's message is not lost (CHT-08)
      if (!conversationId || !isMissingConversation(error)) return
      setGone(true)
      onMissingConversation?.()
      try {
        res = await send.mutateAsync({ ...body, conversation_id: null })
      } catch {
        return // shown by the error state below
      }
    }
    if (res.conversation_id && res.conversation_id !== conversationId) {
      setConversationId(res.conversation_id)
      onConversation?.(res.conversation_id)
    }
    setTurns((prev) => [
      ...prev,
      { role: 'assistant', text: res.text, response: res, messageId: res.message_id },
    ])
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void submit(text)
  }

  function toggleVoice() {
    if (listening) {
      recognizer.current?.stop()
      return
    }
    const Ctor = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike
      webkitSpeechRecognition?: new () => SpeechRecognitionLike
    }
    const Recognition = Ctor.SpeechRecognition ?? Ctor.webkitSpeechRecognition
    if (!Recognition) return
    const r = new Recognition()
    r.lang = i18n.language === 'vi' ? 'vi-VN' : 'en-US'
    r.interimResults = false
    r.onresult = (e) => {
      const said = Array.from(e.results)
        .map((x) => x[0].transcript)
        .join(' ')
      setText((prev) => (prev ? `${prev} ${said}` : said)) // editable before sending (CHT-12)
    }
    r.onend = () => setListening(false)
    recognizer.current = r
    setListening(true)
    r.start()
  }

  const voiceSupported =
    typeof window !== 'undefined' &&
    ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window)
  const readyFiles = (files.data ?? []).filter((f) => f.status !== 'failed')
  const prompts = suggestions.data?.length
    ? suggestions.data
    : ['chat.suggest1', 'chat.suggest2', 'chat.suggest3', 'chat.suggest4'].map((k) => t(k))

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className={`flex items-center justify-between gap-2 pb-2 ${compact ? 'px-4' : ''}`}>
        <Segmented<Level>
          label={t('chat.level')}
          value={level}
          onChange={setLevel}
          options={[
            { value: 'beginner', label: t('chat.levels.beginner') },
            { value: 'normal', label: t('chat.levels.normal') },
            { value: 'exam_ready', label: t('chat.levels.exam_ready') },
          ]}
        />
      </div>
      <div
        className={`flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto ${compact ? 'px-4' : ''}`}
        aria-live="polite"
      >
        {gone && (
          <p role="status" className="rounded-md bg-surface-2 px-3 py-2 text-sm text-muted">
            {t('chat.conversationGone')}
          </p>
        )}
        {turns.length === 0 && !history.isLoading && (
          <div className="flex flex-col gap-3 py-4">
            <p className="text-muted">{t('chat.empty')}</p>
            <div className="flex flex-wrap gap-2">
              {prompts.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => void submit(p)}
                  className="pressable rounded-full bg-surface-2 px-3 py-1.5 text-sm hover:bg-surface-3"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((turn, i) => (
          <motion.article
            key={i}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
            className={`flex flex-col gap-2 ${turn.role === 'user' ? 'items-end' : ''}`}
          >
            <span className="sr-only">
              {turn.role === 'user' ? t('chat.you') : t('chat.assistant')}
            </span>
            <p
              className={`max-w-[42rem] whitespace-pre-wrap rounded-md px-3.5 py-2.5 ${
                turn.role === 'user' ? 'bg-accent-soft' : 'bg-surface-2'
              }`}
            >
              {turn.text}
            </p>
            {turn.response && turn.response.sources.length > 0 && (
              <ul aria-label={t('chat.sources')} className="flex flex-wrap gap-2">
                {turn.response.sources.map((s) => (
                  <li key={s.chunk_id}>
                    <Link
                      to={`/library?file=${s.file_id}&page=${s.page}&hl=${encodeURIComponent((s.snippet ?? '').slice(0, 160))}`}
                      className="pressable inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1 text-sm hover:bg-surface-3"
                    >
                      <FileText size={14} strokeWidth={1.5} aria-hidden />
                      {s.file_name}, {t('chat.page', { page: s.page })}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {turn.response?.action && (
              <div className="w-full max-w-[42rem]">
                <ActionCardView card={turn.response.action} />
              </div>
            )}
            {turn.response && turn.response.quick_replies.length > 0 && i === turns.length - 1 && (
              <div className="flex flex-wrap gap-2">
                {turn.response.quick_replies.map((reply) => (
                  <button
                    key={reply}
                    type="button"
                    onClick={() => void submit(reply)}
                    className="pressable rounded-full bg-accent-soft px-3 py-1.5 text-sm hover:bg-surface-3"
                  >
                    {reply}
                  </button>
                ))}
              </div>
            )}
            {turn.role === 'assistant' && turn.response && (
              <AnswerFooter
                response={turn.response}
                messageId={turn.messageId ?? null}
                showWhy={showWhy}
              />
            )}
          </motion.article>
        ))}
        {send.isPending && (
          <p role="status" className="flex items-center gap-2 text-sm text-muted">
            <span className="inline-flex gap-1" aria-hidden>
              {[0, 1, 2].map((d) => (
                <motion.span
                  key={d}
                  className="size-1.5 rounded-full bg-muted"
                  animate={{ opacity: [0.3, 1, 0.3] }}
                  transition={{ duration: 1, repeat: Infinity, delay: d * 0.15 }}
                />
              ))}
            </span>
            {t('chat.thinking')}
          </p>
        )}
        {send.isError && !isMissingConversation(send.error) && (
          <ErrorState message={send.error.message} />
        )}
        <div ref={bottom} />
      </div>

      {attached.length > 0 && (
        <div className={`flex flex-wrap gap-2 pt-2 ${compact ? 'px-4' : ''}`}>
          {attached.map((id) => (
            <span
              key={id}
              className="inline-flex items-center gap-1 rounded-full bg-surface-2 py-1 pl-3 pr-1 text-sm"
            >
              {readyFiles.find((f) => f.id === id)?.name ?? `#${id}`}
              <button
                type="button"
                aria-label={t('chat.detach')}
                onClick={() => setAttached(attached.filter((x) => x !== id))}
                className="pressable grid size-6 place-items-center rounded-full hover:bg-surface-3"
              >
                <X size={12} strokeWidth={1.5} aria-hidden />
              </button>
            </span>
          ))}
        </div>
      )}
      <AnimatePresence>
        {picking && (
          <motion.ul
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.18 }}
            className={`mt-2 flex max-h-40 flex-col overflow-y-auto rounded-md bg-surface-2 py-1 ${compact ? 'mx-4' : ''}`}
          >
            {readyFiles.length === 0 && (
              <li className="px-3 py-2 text-sm text-muted">{t('chat.noFiles')}</li>
            )}
            {readyFiles.map((f) => (
              <li key={f.id}>
                <button
                  type="button"
                  onClick={() => {
                    setAttached((prev) => (prev.includes(f.id) ? prev : [...prev, f.id]))
                    setPicking(false)
                  }}
                  className="w-full truncate px-3 py-1.5 text-left text-sm hover:bg-surface-3"
                >
                  {f.name}
                </button>
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
      <form onSubmit={onSubmit} className={`flex items-end gap-2 py-3 ${compact ? 'px-4' : ''}`}>
        <button
          type="button"
          aria-label={t('chat.attach')}
          aria-expanded={picking}
          onClick={() => setPicking((v) => !v)}
          className="pressable grid size-10 shrink-0 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
        >
          <Paperclip size={16} strokeWidth={1.5} aria-hidden />
        </button>
        <label className="flex-1">
          <span className="sr-only">{t('chat.placeholder')}</span>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void submit(text)
              }
            }}
            rows={2}
            maxLength={4000}
            placeholder={t('chat.placeholder')}
            className="w-full resize-none rounded-md border border-line bg-surface px-3 py-2 placeholder:text-muted"
          />
        </label>
        {voiceSupported && (
          <button
            type="button"
            aria-label={listening ? t('chat.stopVoice') : t('chat.voice')}
            aria-pressed={listening}
            onClick={toggleVoice}
            className={`pressable grid size-10 shrink-0 place-items-center rounded-md ${
              listening
                ? 'bg-danger-soft text-danger'
                : 'text-muted hover:bg-surface-2 hover:text-ink'
            }`}
          >
            <Mic size={16} strokeWidth={1.5} aria-hidden />
          </button>
        )}
        <button
          type="submit"
          disabled={!text.trim() || send.isPending}
          aria-label={t('chat.send')}
          className="pressable grid size-10 shrink-0 place-items-center rounded-md bg-accent text-accent-ink hover:bg-accent-hover disabled:opacity-50"
        >
          <Send size={16} strokeWidth={1.5} aria-hidden />
        </button>
      </form>
    </div>
  )
}

/** Thumbs up/down with a reason (CHT-09) and the "Why this answer?" panel (CHT-11). */
function AnswerFooter({
  response,
  messageId,
  showWhy,
}: {
  response: ChatResponse
  messageId: number | null
  showWhy: boolean
}) {
  const { t } = useTranslation()
  const feedback = useFeedback()
  const [rating, setRating] = useState<1 | -1 | null>(null)
  const [askReason, setAskReason] = useState(false)
  const [whyOpen, setWhyOpen] = useState(false)
  const reasons = ['wrong', 'not_from_files', 'unclear', 'unsafe'] as const

  function rate(value: 1 | -1, reason: (typeof reasons)[number] | null = null) {
    if (messageId === null) return
    setRating(value)
    feedback.mutate({ message_id: messageId, rating: value, reason })
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-1">
        {messageId !== null && (
          <>
            <button
              type="button"
              aria-label={t('chat.helpful')}
              aria-pressed={rating === 1}
              onClick={() => rate(1)}
              className={`pressable grid size-7 place-items-center rounded-md hover:bg-surface-2 ${rating === 1 ? 'text-accent' : 'text-muted'}`}
            >
              <ThumbsUp size={14} strokeWidth={1.5} aria-hidden />
            </button>
            <button
              type="button"
              aria-label={t('chat.notHelpful')}
              aria-pressed={rating === -1}
              onClick={() => setAskReason((v) => !v)}
              className={`pressable grid size-7 place-items-center rounded-md hover:bg-surface-2 ${rating === -1 ? 'text-danger' : 'text-muted'}`}
            >
              <ThumbsDown size={14} strokeWidth={1.5} aria-hidden />
            </button>
          </>
        )}
        {showWhy && (
          <button
            type="button"
            aria-expanded={whyOpen}
            onClick={() => setWhyOpen((v) => !v)}
            className="pressable inline-flex h-7 items-center gap-1 rounded-md px-2 text-xs text-muted hover:bg-surface-2"
          >
            <Info size={14} strokeWidth={1.5} aria-hidden />
            {t('chat.why')}
          </button>
        )}
      </div>
      {askReason && rating !== -1 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label={t('chat.whyNotHelpful')}>
          {reasons.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => {
                rate(-1, r)
                setAskReason(false)
              }}
              className="pressable rounded-full bg-surface-2 px-3 py-1 text-xs hover:bg-surface-3"
            >
              {t(`chat.reasons.${r}`)}
            </button>
          ))}
        </div>
      )}
      {whyOpen && (
        <dl className="grid max-w-[42rem] grid-cols-[8rem_1fr] gap-x-3 gap-y-1 rounded-md bg-surface-2 p-3 text-xs">
          <dt className="text-muted">{t('chat.whyRoute')}</dt>
          <dd>{t(`chat.routes.${response.route}`)}</dd>
          <dt className="text-muted">{t('chat.whyDecidedBy')}</dt>
          <dd>{response.decided_by ? t(`chat.decidedBy.${response.decided_by}`) : '—'}</dd>
          <dt className="text-muted">{t('chat.whyChecks')}</dt>
          <dd>{response.checks_passed.length ? response.checks_passed.join(', ') : '—'}</dd>
          <dt className="text-muted">{t('chat.whySources')}</dt>
          <dd>
            {response.sources.length
              ? response.sources
                  .map((s) => `${s.file_name} p.${s.page} (${Math.round(s.score * 100)}%)`)
                  .join('; ')
              : t('chat.noSources')}
          </dd>
        </dl>
      )}
    </div>
  )
}
