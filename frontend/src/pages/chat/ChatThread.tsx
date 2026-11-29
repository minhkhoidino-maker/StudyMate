import {
  ArrowUp,
  Check,
  Copy,
  FileText,
  Globe,
  Wrench,
  GraduationCap,
  Info,
  MessageSquareQuote,
  Mic,
  Paperclip,
  ThumbsDown,
  ThumbsUp,
  Upload,
  X,
} from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import {
  isMissingConversation,
  useFeedback,
  useMessages,
  useSendMessage,
  useSuggestions,
  type ChatResponse,
} from '../../api/hooks/chat'
import { useMe } from '../../api/hooks/auth'
import { useFiles, useUploadFile } from '../../api/hooks/library'
import { Mascot } from '../../components/Mascot'
import { ErrorState } from '../../components/ui/States'
import { hostOf, quoteOf, showsSources } from '../../lib/chat'
import { DUR, EASE_OUT, fastIn, fastOut } from '../../lib/motion'
import { markFreshDrafts } from '../../api/hooks/scheduleDrafts'
import { ActionCardView } from './ActionCards'
import { ChatMarkdown } from './ChatMarkdown'
import { knownParts, MessageParts } from './parts/MessageParts'
import { SourceChips } from './SourceChips'
import { errorText } from '../../lib/apiError'

type Turn = {
  role: 'user' | 'assistant'
  text: string
  response?: ChatResponse
  messageId?: number | null
  streamed?: boolean // CHT-01: already shown while written, so no entrance animation
  files?: { id: number; name: string }[] // CHT-07: the files sent with this message
}
type Queued = { value: string; choice: Model<'ChoiceAnswer'> | null }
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
  /** CHT-17: a jump picked in the lesson tab, sent as a chat turn with its choice value */
  choiceRequest?: { id: number; label: string; choice: Model<'ChoiceAnswer'> } | null
  /** CHT-17: fill the composer with a prompt and open the file picker (lesson tab's empty state) */
  startRequest?: { id: number; text: string } | null
  /** CHT-17: open the lesson tab (the "See the plan" link of a unit progress line) */
  onOpenTree?: () => void
  /** CHT-19: this thread is a side chat of the main conversation with this id; the first
   *  message starts it (`side_of`), then it continues on its own conversation */
  sideOf?: number
  /** CHT-19: fill the composer with a draft and focus it (a quoted answer, or "Bring to main") */
  draft?: { id: number; text: string } | null
  /** CHT-19: show "Ask in side chat" on each stored answer; gets the quoted answer as a draft */
  onAskSide?: (quote: string) => void
  /** CHT-19: the latest answer of this thread (when it arrives or the chat is reopened) */
  onAnswer?: (text: string) => void
}

/** A message rises from the composer (docs/agents/agent2/assets-motion.md, Chat). */
const bubbleIn = { duration: DUR.page, ease: EASE_OUT }

const DRAFT_KEY = 'studymate.chatDraft'
// CHT-01: keep following a streaming answer while the end is this close below the screen
const FOLLOW_STREAM_PX = 160
// Answers received in this tab, by message id. A new chat remounts the thread once it gets its
// id (?c=), and stored messages have no quick replies or checks, so keep the live ones here.
const liveResponses = new Map<number, ChatResponse>()
// CHT-07: the files sent with each message of a conversation, kept in this tab so the message
// still shows its file chip after the thread remounts or the chat is reopened. Messages do not
// store attachments, so they are matched by their text, in order.
const SENT_FILES_KEY = 'studymate.sentFiles.'
type SentFile = { id: number; name: string }
type SentFiles = { text: string; files: SentFile[] }

function readSentFiles(conversationId: number | null): SentFiles[] {
  if (conversationId === null) return []
  try {
    const raw = JSON.parse(sessionStorage.getItem(SENT_FILES_KEY + conversationId) ?? '[]')
    return Array.isArray(raw) ? raw : []
  } catch {
    return []
  }
}

function rememberSentFiles(conversationId: number, entry: SentFiles) {
  try {
    const all = [...readSentFiles(conversationId), entry].slice(-50)
    sessionStorage.setItem(SENT_FILES_KEY + conversationId, JSON.stringify(all))
  } catch {
    // storage blocked: the chip shows until the page reloads
  }
}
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
  choiceRequest = null,
  startRequest = null,
  onOpenTree,
  sideOf,
  draft = null,
  onAskSide,
  onAnswer,
}: Props) {
  const { t, i18n } = useTranslation()
  const [conversationId, setConversationId] = useState<number | null>(initialId)
  const [turns, setTurns] = useState<Turn[]>([])
  const side = sideOf !== undefined
  // a side chat keeps its own unsent text out of the main chat's saved draft (CHT-19)
  const [text, setText] = useState(() => initialText ?? (side ? '' : readPref(DRAFT_KEY, '')))
  const [level, setLevel] = useState<Level>('normal')
  const [attached, setAttached] = useState<number[]>(initialFileId ? [initialFileId] : [])
  const [picking, setPicking] = useState(false)
  // E2E-04: "Start a lesson from a file" waits here for a file, then sends the teach request
  const [pendingStart, setPendingStart] = useState<string | null>(null)
  // CHT-07: a message sent while its file is still being read waits here, then goes by itself
  const [queued, setQueued] = useState<Queued | null>(null)
  // CHT-07: files dragged over the chat
  const [dragging, setDragging] = useState(false)
  const dragDepth = useRef(0)
  // CHT-07: files uploaded from the chat go to the Library root and are attached right away
  const [uploaded, setUploaded] = useState<Record<number, string>>({})
  const [uploadError, setUploadError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)
  const [listening, setListening] = useState(false)
  const [gone, setGone] = useState(false) // CHT-08: the opened conversation no longer exists
  const recognizer = useRef<SpeechRecognitionLike | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const me = useMe()
  const send = useSendMessage()
  const qc = useQueryClient()
  const history = useMessages(initialId)
  const suggestions = useSuggestions()
  const files = useFiles({})
  const upload = useUploadFile()
  const processingIds = attached.filter(
    (id) =>
      (files.data ?? []).find((f) => f.id === id)?.status === 'processing' ||
      (uploaded[id] !== undefined && !(files.data ?? []).some((f) => f.id === id)),
  )
  useEffect(() => {
    if (processingIds.length === 0) return
    const every = window.setInterval(() => void files.refetch(), 2000) // until the Library has read it
    return () => window.clearInterval(every)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [processingIds.join(',')])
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
    const sentBefore = readSentFiles(initialId)
    const filesOf = (text: string) => {
      const at = sentBefore.findIndex((e) => e.text === text)
      return at < 0 ? undefined : sentBefore.splice(at, 1)[0].files
    }
    const lastAnswer = [...history.data].reverse().find((m) => m.role !== 'user')
    if (lastAnswer) onAnswer?.(lastAnswer.text)
    setTurns(
      history.data.map((m) => ({
        role: m.role === 'user' ? 'user' : 'assistant',
        text: m.text,
        messageId: m.id,
        files: m.role === 'user' ? filesOf(m.text) : undefined,
        response:
          m.role === 'user'
            ? undefined
            : (liveResponses.get(m.id) ??
              ({
                route: m.route ?? 'fallback',
                text: m.text,
                sources: m.sources,
                web_sources: m.web_sources ?? [],
                parts: m.parts ?? [],
                action: m.action ?? null,
                quick_replies: [],
                checks_passed: [],
                ai_calls: [],
                message_id: m.id,
              } as ChatResponse)),
      })),
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [history.data])

  useEffect(() => {
    if (!side)
      try {
        localStorage.setItem(DRAFT_KEY, text) // ACC-04: unsent text survives a session timeout
      } catch {
        // storage blocked
      }
    // The box grows with the text up to its max height, then scrolls
    const box = input.current
    if (box) {
      box.style.height = 'auto'
      box.style.height = `${box.scrollHeight}px`
    }
  }, [text, side])

  const streaming = send.live.text.length > 0 // CHT-01: scroll once when the answer starts
  useEffect(() => {
    // braces matter: newer Chrome returns a Promise from scrollIntoView, and an effect must
    // return nothing or a cleanup function
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [turns.length, send.isPending, streaming])

  useEffect(() => {
    // CHT-01: follow the answer while it streams, unless the student scrolled up to read
    const end = bottom.current
    if (!end || !send.live.text) return
    if (end.getBoundingClientRect().top - window.innerHeight < FOLLOW_STREAM_PX) {
      end.scrollIntoView({ block: 'end' })
    }
  }, [send.live.text])

  /** Upload files to the Library and attach them to the next message (CHT-07). A file the
   *  Library already has (same name and size) is attached as it is, not uploaded again. */
  async function uploadFromChat(chosen: File[]) {
    setUploadError('')
    for (const file of chosen) {
      const known = (files.data ?? []).find(
        (f) => f.name === file.name && f.size_bytes === file.size && f.status !== 'failed',
      )
      if (known) {
        setAttached((prev) => (prev.includes(known.id) ? prev : [...prev, known.id]))
        continue
      }
      try {
        const stored = await upload.mutateAsync({ file })
        setUploaded((prev) => ({ ...prev, [stored.id]: stored.name }))
        setAttached((prev) => (prev.includes(stored.id) ? prev : [...prev, stored.id]))
      } catch (error) {
        setUploadError(`${file.name}: ${errorText(t, error)}`)
      }
    }
  }

  const hasFiles = (e: DragEvent<HTMLElement>) => Array.from(e.dataTransfer.types).includes('Files')
  function onDragEnter(e: DragEvent<HTMLElement>) {
    if (!hasFiles(e)) return
    e.preventDefault()
    dragDepth.current += 1
    setDragging(true)
  }
  function onDragOver(e: DragEvent<HTMLElement>) {
    if (!hasFiles(e)) return
    e.preventDefault() // lets the drop happen
    e.dataTransfer.dropEffect = 'copy'
  }
  function onDragLeave(e: DragEvent<HTMLElement>) {
    if (!hasFiles(e)) return
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setDragging(false)
  }
  function onDrop(e: DragEvent<HTMLElement>) {
    if (!hasFiles(e)) return
    e.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    void uploadFromChat(Array.from(e.dataTransfer.files))
  }

  async function submit(
    value: string,
    choice: Model<'ChoiceAnswer'> | null = null,
    fromQueue = false,
  ) {
    const trimmed = value.trim()
    if (!trimmed || send.isPending || (queued && !fromQueue)) return
    if (waitingForFile) {
      // the file is still being read: keep the message and send it when the file is ready
      setPendingStart(null)
      setText('')
      setQueued({ value: trimmed, choice })
      return
    }
    setPendingStart(null)
    setText('')
    const sentFiles = attached
      .filter((id) => statusOf(id) !== 'failed')
      .map((id) => ({ id, name: fileById.get(id)?.name ?? uploaded[id] ?? `#${id}` }))
    setAttached([]) // the chip moves into the message below
    setTurns((prev) => [
      ...prev,
      { role: 'user', text: trimmed, files: sentFiles.length ? sentFiles : undefined },
    ])
    const body = {
      text: trimmed,
      conversation_id: conversationId,
      side_of: conversationId === null && side ? sideOf : null, // CHT-19: the first message only
      page_context: pageContext,
      attached_file_ids: sentFiles.map((f) => f.id),
      explain_level: level,
      guided: false, // the server starts the teaching protocols by itself (CHT-14)
      choice, // CHT-17: a chip, quiz or tree press carries its value, not only its wording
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
    if (res.message_id) liveResponses.set(res.message_id, res)
    markFreshDrafts(res) // ADR 0019: only this answer's drafts go on the schedule by themselves
    const talkId = res.conversation_id ?? conversationId
    if (talkId && sentFiles.length) rememberSentFiles(talkId, { text: trimmed, files: sentFiles })
    if (res.conversation_id && res.conversation_id !== conversationId) {
      setConversationId(res.conversation_id)
      onConversation?.(res.conversation_id)
    }
    void qc.invalidateQueries({ queryKey: ['lesson'] }) // the lesson tab follows each turn
    onAnswer?.(res.text)
    const streamed = send.finishLive(res) // same update as the new turn: the text never blinks
    setTurns((prev) => [
      ...prev,
      { role: 'assistant', text: res.text, response: res, messageId: res.message_id, streamed },
    ])
  }

  const lastChoice = useRef(choiceRequest?.id)
  useEffect(() => {
    if (!choiceRequest || lastChoice.current === choiceRequest.id) return
    lastChoice.current = choiceRequest.id
    void submit(choiceRequest.label, choiceRequest.choice)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [choiceRequest])

  const lastDraft = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (!draft || lastDraft.current === draft.id) return
    lastDraft.current = draft.id
    setText(draft.text)
    input.current?.focus()
  }, [draft])

  const lastStart = useRef(startRequest?.id)
  useEffect(() => {
    if (!startRequest || lastStart.current === startRequest.id) return
    lastStart.current = startRequest.id
    setPicking(true)
    if (attached.length > 0) {
      void submit(startRequest.text) // a file is already attached: teach it now
    } else {
      setPendingStart(startRequest.text)
      input.current?.focus()
    }
  }, [startRequest])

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
  const fileById = new Map((files.data ?? []).map((f) => [f.id, f]))
  const statusOf = (id: number) =>
    fileById.get(id)?.status ?? (uploaded[id] ? 'processing' : 'ready')
  const waitingForFile = upload.isPending || processingIds.length > 0

  // CHT-07: the file is read: send the waiting message with it
  useEffect(() => {
    if (!queued || waitingForFile || send.isPending) return
    const next = queued
    setQueued(null)
    void submit(next.value, next.choice, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queued, waitingForFile])

  // E2E-04: the file the student picked (or uploaded) starts the lesson
  useEffect(() => {
    if (pendingStart === null || attached.length === 0 || waitingForFile || send.isPending) return
    const prompt = pendingStart
    setPendingStart(null)
    setPicking(false)
    void submit(prompt)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingStart, attached.length, waitingForFile])
  const prompts = suggestions.data?.length
    ? suggestions.data
    : ['chat.suggest1', 'chat.suggest2', 'chat.suggest3', 'chat.suggest4'].map((k) => t(k))

  const lastAssistant = turns.map((x) => x.role).lastIndexOf('assistant')
  const column = compact ? 'w-full' : 'mx-auto w-full max-w-3xl'

  return (
    <div
      className="relative flex min-h-0 min-w-0 flex-1 flex-col"
      onDragEnter={onDragEnter}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
    >
      {dragging && (
        <div
          role="status"
          className="pointer-events-none absolute inset-1 z-20 grid place-items-center rounded-2xl border-2 border-dashed border-accent bg-surface/90"
        >
          <p className="flex flex-col items-center gap-2 text-center font-medium text-accent">
            <Upload size={28} strokeWidth={1.5} aria-hidden />
            {t('chat.dropHere')}
          </p>
        </div>
      )}
      <div
        className={`min-h-0 flex-1 overflow-x-hidden overflow-y-auto ${compact ? 'px-4' : 'px-1'}`}
      >
        <div className={`${column} flex flex-col gap-6 py-4`} aria-live="polite">
          {gone && (
            <p role="status" className="rounded-md bg-surface-2 px-3 py-2 text-sm text-muted">
              {t('chat.conversationGone')}
            </p>
          )}
          {side && history.isLoading && initialId !== null && (
            <p role="status" className="text-sm text-muted">
              {t('common.loading')}
            </p>
          )}
          {side && history.isError && !isMissingConversation(history.error) && (
            <ErrorState
              message={errorText(t, history.error)}
              onRetry={() => void history.refetch()}
            />
          )}
          {side && turns.length === 0 && !history.isLoading && !history.isError && (
            <div className="flex flex-col items-center gap-3 py-6 text-center">
              <span aria-hidden>
                <Mascot size={56} mood="wink" />
              </span>
              <p className="text-sm text-muted">{t('chat.side.empty')}</p>
            </div>
          )}
          {!side && turns.length === 0 && !history.isLoading && (
            <div
              className={`flex flex-col items-center gap-5 text-center ${compact ? 'py-4' : 'py-10'}`}
            >
              <span aria-hidden>
                <Mascot size={compact ? 64 : 96} mood="wink" />
              </span>
              <div className="flex flex-col gap-1.5">
                <h2 className={`font-semibold tracking-tight ${compact ? 'text-lg' : 'text-2xl'}`}>
                  {me.data?.name
                    ? t('chat.greetingName', { name: me.data.name })
                    : t('chat.greeting')}
                </h2>
                <p className="text-muted">{t('chat.empty')}</p>
              </div>
              <div
                className={`grid w-full gap-2 text-left ${compact ? 'grid-cols-1' : 'sm:grid-cols-2'}`}
              >
                {prompts.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => void submit(p)}
                    className="pressable rounded-md bg-surface-2 px-4 py-3 text-left text-sm hover:bg-surface-3"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}
          {turns.map((turn, i) =>
            turn.role === 'user' ? (
              <motion.article
                key={i}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={bubbleIn}
                className="flex justify-end"
              >
                <span className="sr-only">{t('chat.you')}</span>
                <div className="flex max-w-[85%] flex-col items-end gap-1.5">
                  {turn.files && (
                    <ul
                      aria-label={t('chat.attachedFiles')}
                      className="flex flex-wrap justify-end gap-1.5"
                    >
                      {turn.files.map((f) => (
                        <li
                          key={f.id}
                          className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1 text-sm"
                        >
                          <FileText size={14} strokeWidth={1.5} aria-hidden className="shrink-0" />
                          <span className="truncate" translate="no">
                            {f.name}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="rounded-2xl rounded-br-md bg-accent-soft px-4 py-2.5 break-words whitespace-pre-wrap">
                    {turn.text}
                  </p>
                </div>
              </motion.article>
            ) : (
              <motion.article
                key={i}
                initial={turn.streamed ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={bubbleIn}
                className="group flex gap-3"
              >
                <span aria-hidden className="mt-0.5 shrink-0">
                  <Mascot size={compact ? 28 : 32} mood="happy" />
                </span>
                <div className="flex min-w-0 flex-1 flex-col gap-3">
                  <span className="text-sm font-semibold">{t('chat.assistant')}</span>
                  {knownParts(turn.response?.parts).length > 0 ? (
                    <MessageParts
                      parts={knownParts(turn.response?.parts)}
                      text={<ChatMarkdown text={turn.text} sources={turn.response?.sources} />}
                      live={i === turns.length - 1 && !send.isPending}
                      onChoice={(label, choice) => void submit(label, choice)}
                      onOpenTree={onOpenTree}
                    />
                  ) : (
                    <ChatMarkdown text={turn.text} sources={turn.response?.sources} />
                  )}
                  {showsSources(turn.response) && (
                    <SourceChips sources={turn.response?.sources ?? []} />
                  )}
                  {turn.response && (turn.response.web_sources ?? []).length > 0 && (
                    <ul aria-label={t('chat.webSources')} className="flex flex-wrap gap-2">
                      {(turn.response.web_sources ?? []).map((w, n) => (
                        <li key={w.url} className="max-w-full">
                          <a
                            href={w.url}
                            target="_blank"
                            rel="noopener noreferrer nofollow"
                            title={w.title}
                            aria-label={t('chat.webLink', { title: w.title })}
                            className="pressable inline-flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1 text-sm hover:bg-surface-3"
                          >
                            <Globe size={14} strokeWidth={1.5} aria-hidden />
                            <span className="shrink-0 text-muted">W{n + 1}</span>
                            <span className="truncate" translate="no">
                              {hostOf(w.url)}
                            </span>
                          </a>
                        </li>
                      ))}
                    </ul>
                  )}
                  {turn.response?.action &&
                    !knownParts(turn.response.parts).some((p) => p.kind === 'action') && (
                      <ActionCardView card={turn.response.action} />
                    )}
                  {turn.response &&
                    turn.response.quick_replies.length > 0 &&
                    i === turns.length - 1 && (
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
                  {turn.response && (
                    <AnswerFooter
                      response={turn.response}
                      text={turn.text}
                      messageId={turn.messageId ?? null}
                      showWhy={showWhy}
                      alwaysVisible={i === lastAssistant}
                      onAskSide={onAskSide ? () => onAskSide(quoteOf(turn.text)) : undefined}
                    />
                  )}
                </div>
              </motion.article>
            ),
          )}
          {send.live.text && (
            <article aria-busy="true" className="flex gap-3">
              <span aria-hidden className="mt-0.5 shrink-0">
                <Mascot size={compact ? 28 : 32} mood="think" />
              </span>
              <div className="flex min-w-0 flex-1 flex-col gap-3">
                <span className="text-sm font-semibold">{t('chat.assistant')}</span>
                <ChatMarkdown text={send.live.text} />
                <span role="status" className="sr-only">
                  {t('chat.steps.writing')}
                </span>
              </div>
            </article>
          )}
          {send.isPending && !send.live.text && (
            <div role="status" className="flex gap-3">
              <span aria-hidden className="shrink-0">
                <Mascot size={compact ? 32 : 40} mood="think" holding="telescope" />
              </span>
              {/* F8: one rhythm. The penguin's telescope carries the "working" beat; the step
                  label crossfades between steps (the three dots on their own 1s loop clashed). */}
              <p className="grid items-center text-sm text-muted">
                <AnimatePresence initial={false}>
                  <motion.span
                    key={`${send.live.steps.length}-${send.live.step ?? 'thinking'}`}
                    className="col-start-1 row-start-1"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1, transition: fastIn }}
                    exit={{ opacity: 0, transition: fastOut }}
                  >
                    {send.live.step === 'running_tool' ? (
                      // CHT-17: the tool-running chip names what it is looking at
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-2.5 py-1 text-ink">
                        <Wrench size={14} strokeWidth={1.75} aria-hidden />
                        {t(`chat.tools.${send.live.tool ?? 'default'}`, {
                          defaultValue: t('chat.tools.default'),
                        })}
                      </span>
                    ) : send.live.step ? (
                      t(`chat.steps.${send.live.step}`)
                    ) : (
                      t('chat.thinking')
                    )}
                  </motion.span>
                </AnimatePresence>
              </p>
            </div>
          )}
          {send.isError && !isMissingConversation(send.error) && (
            <ErrorState message={errorText(t, send.error)} />
          )}
          <div ref={bottom} />
        </div>
      </div>

      <div className={compact ? 'px-3 pb-3' : 'px-1 pb-1'}>
        <div className={column}>
          {attached.length > 0 && (
            <div className="flex flex-wrap gap-2 pb-2">
              {attached.map((id) => (
                <span
                  key={id}
                  className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 py-1 pr-1 pl-3 text-sm"
                >
                  <FileText size={14} strokeWidth={1.5} aria-hidden />
                  {fileById.get(id)?.name ?? uploaded[id] ?? `#${id}`}
                  {statusOf(id) === 'processing' && (
                    <span role="status" className="text-muted">
                      {t('chat.fileProcessing')}
                    </span>
                  )}
                  {statusOf(id) === 'failed' && (
                    <span role="alert" className="text-danger">
                      {t('chat.fileFailed')}
                    </span>
                  )}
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
                exit={{ opacity: 0, y: 8, transition: fastOut }}
                transition={fastIn}
                className="mb-2 flex max-h-40 flex-col overflow-y-auto rounded-md bg-surface-2 py-1"
              >
                <li>
                  <button
                    type="button"
                    onClick={() => {
                      setPicking(false)
                      fileInput.current?.click()
                    }}
                    className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm font-medium hover:bg-surface-3"
                  >
                    <Upload size={14} strokeWidth={1.5} aria-hidden />
                    {t('chat.uploadNew')}
                  </button>
                </li>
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
          <input
            ref={fileInput}
            type="file"
            multiple
            hidden
            // Accept code files alongside docs and images.
            accept=".pdf,.docx,.pptx,.odp,.txt,.md,.png,.jpg,.jpeg,.webp,.py,.js,.ts,.jsx,.tsx,.java,.c,.h,.cpp,.hpp,.cs,.go,.rs,.kt,.php,.rb,.sql,.sh"
            onChange={(e) => {
              void uploadFromChat(Array.from(e.target.files ?? []))
              e.target.value = '' // the same file can be chosen again
            }}
          />
          {(waitingForFile || queued) && (
            <p role="status" className="flex items-center gap-2 pb-2 text-sm text-muted">
              <span>{queued ? t('chat.readingFileQueued') : t('chat.readingFile')}</span>
              {queued && (
                <button
                  type="button"
                  onClick={() => {
                    setText(queued.value)
                    setQueued(null)
                  }}
                  className="pressable rounded-md px-2 py-0.5 text-accent hover:bg-surface-2"
                >
                  {t('chat.cancelQueued')}
                </button>
              )}
            </p>
          )}
          {(upload.isPending || uploadError) && (
            <p
              role={uploadError ? 'alert' : 'status'}
              className={`pb-2 text-sm ${uploadError ? 'text-danger' : 'text-muted'}`}
            >
              {uploadError || t('chat.uploading')}
            </p>
          )}
          <form
            onSubmit={onSubmit}
            className="composer rounded-2xl border border-line bg-surface p-2"
          >
            <label className="block">
              <span className="sr-only">{t('chat.placeholder')}</span>
              <textarea
                ref={input}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    void submit(text)
                  }
                }}
                rows={1}
                maxLength={4000}
                placeholder={t('chat.placeholder')}
                className="composer-field block max-h-48 w-full resize-none bg-transparent px-2 py-1.5 placeholder:text-muted"
              />
            </label>
            <div className="flex items-center gap-1 pt-1">
              <button
                type="button"
                aria-label={t('chat.attach')}
                aria-expanded={picking}
                onClick={() => setPicking((v) => !v)}
                className="pressable grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-ink"
              >
                <Paperclip size={16} strokeWidth={1.5} aria-hidden />
              </button>
              {voiceSupported && (
                <button
                  type="button"
                  aria-label={listening ? t('chat.stopVoice') : t('chat.voice')}
                  aria-pressed={listening}
                  onClick={toggleVoice}
                  className={`pressable grid size-9 shrink-0 place-items-center rounded-full ${
                    listening
                      ? 'bg-danger-soft text-danger'
                      : 'text-muted hover:bg-surface-2 hover:text-ink'
                  }`}
                >
                  <Mic size={16} strokeWidth={1.5} aria-hidden />
                </button>
              )}
              <label className="ml-1 flex min-w-0 items-center gap-1.5 text-sm text-muted">
                <GraduationCap size={16} strokeWidth={1.5} aria-hidden />
                <span className="sr-only">{t('chat.level')}</span>
                <select
                  value={level}
                  onChange={(e) => setLevel(e.target.value as Level)}
                  className="min-w-0 truncate rounded-md bg-transparent py-1 pr-1 text-sm text-ink hover:bg-surface-2"
                >
                  <option value="beginner">{t('chat.levels.beginner')}</option>
                  <option value="normal">{t('chat.levels.normal')}</option>
                  <option value="exam_ready">{t('chat.levels.exam_ready')}</option>
                </select>
              </label>
              <button
                type="submit"
                disabled={!text.trim() || send.isPending || queued !== null}
                aria-label={t('chat.send')}
                className="pressable ml-auto grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-ink hover:bg-accent-hover disabled:opacity-40"
              >
                <ArrowUp size={18} strokeWidth={2} aria-hidden />
              </button>
            </div>
          </form>
          {!compact && (
            <p className="pt-2 text-center text-xs text-muted">{t('chat.disclaimer')}</p>
          )}
        </div>
      </div>
    </div>
  )
}

/** Thumbs up/down with a reason (CHT-09) and the "Why this answer?" panel (CHT-11). */
function AnswerFooter({
  response,
  text,
  messageId,
  showWhy,
  alwaysVisible,
  onAskSide,
}: {
  response: ChatResponse
  text: string
  messageId: number | null
  showWhy: boolean
  /** The latest answer keeps its buttons visible; older ones show them on hover or focus. */
  alwaysVisible: boolean
  /** CHT-19: open the side chat with this answer quoted */
  onAskSide?: () => void
}) {
  const { t } = useTranslation()
  const feedback = useFeedback()
  const [copied, setCopied] = useState(false)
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
      <div
        className={`-ml-1.5 flex items-center gap-0.5 transition-opacity duration-(--dur-fast) ${
          alwaysVisible || rating !== null || whyOpen
            ? ''
            : 'md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100'
        }`}
      >
        <button
          type="button"
          aria-label={copied ? t('chat.copied') : t('chat.copyAnswer')}
          onClick={() => {
            void navigator.clipboard?.writeText(text).then(() => {
              setCopied(true)
              window.setTimeout(() => setCopied(false), 1500)
            })
          }}
          className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
        >
          {copied ? (
            <Check size={14} strokeWidth={1.5} aria-hidden />
          ) : (
            <Copy size={14} strokeWidth={1.5} aria-hidden />
          )}
        </button>
        {onAskSide && messageId !== null && (
          <button
            type="button"
            aria-label={t('chat.side.ask')}
            title={t('chat.side.ask')}
            onClick={onAskSide}
            className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
          >
            <MessageSquareQuote size={14} strokeWidth={1.5} aria-hidden />
          </button>
        )}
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
          <dt className="text-muted">{t('chat.whyAi')}</dt>
          <dd>
            {(response.ai_calls ?? []).length ? (
              <ul className="space-y-0.5">
                {(response.ai_calls ?? []).map((call, i) => (
                  <li key={i}>
                    <span className="font-medium">{call.step}</span>
                    {': '}
                    {call.ok ? call.provider : t('chat.whyAiFailed')}
                    {' · '}
                    {t(`chat.whyTier.${call.tier === 'hard' ? 'hard' : 'cheap'}`)}
                    {call.fallback && (
                      <span className="text-accent"> · {t('chat.whyAiFallback')}</span>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              t('chat.whyAiNone')
            )}
          </dd>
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
