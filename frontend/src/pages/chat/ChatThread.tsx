import {
  ArrowUp,
  Check,
  Copy,
  FileText,
  Footprints,
  Globe,
  GraduationCap,
  Info,
  Mic,
  Paperclip,
  ThumbsDown,
  ThumbsUp,
  Upload,
  X,
} from 'lucide-react'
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
import { useMe } from '../../api/hooks/auth'
import { useFiles, useUploadFile } from '../../api/hooks/library'
import { Mascot } from '../../components/Mascot'
import { ErrorState } from '../../components/ui/States'
import { hostOf } from '../../lib/chat'
import { ActionCardView } from './ActionCards'
import { ChatMarkdown } from './ChatMarkdown'

type Turn = {
  role: 'user' | 'assistant'
  text: string
  response?: ChatResponse
  messageId?: number | null
  streamed?: boolean // CHT-01: already shown while written, so no entrance animation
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
// CHT-01: keep following a streaming answer while the end is this close below the screen
const FOLLOW_STREAM_PX = 160
// Answers received in this tab, by message id. A new chat remounts the thread once it gets its
// id (?c=), and stored messages have no quick replies or checks, so keep the live ones here.
const liveResponses = new Map<number, ChatResponse>()
// CHT-14: guided tutor mode stays on for the whole conversation (this tab only)
const GUIDED_KEY = 'studymate.guided.'
// The next-step button "Học … từng bước" / "Teach me … step by step" turns guided mode on
const STEP_BY_STEP = /^(Học .+ từng bước|Teach me .+ step by step)$/
// Typing "dạy mình …", "giảng cho em …", "teach me …" turns it on too; the server's
// TEACH_PATTERNS (src/orchestrator/rules.py) read the same words
const ASKS_TO_BE_TAUGHT =
  /(^|[^\p{L}])((dạy|giảng)\s+(cho\s+)?(tôi|mình|em|tớ|tui)|teach\s+me|hướng\s+dẫn.{0,30}từng\s+(bước|phần))($|[^\p{L}])/iu

function readGuided(id: number | null): boolean {
  try {
    return id !== null && sessionStorage.getItem(GUIDED_KEY + id) === '1'
  } catch {
    return false
  }
}

function writeGuided(id: number | null, on: boolean) {
  if (id === null) return
  try {
    if (on) sessionStorage.setItem(GUIDED_KEY + id, '1')
    else sessionStorage.removeItem(GUIDED_KEY + id)
  } catch {
    // storage blocked: the toggle still works until the page reloads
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
}: Props) {
  const { t, i18n } = useTranslation()
  const [conversationId, setConversationId] = useState<number | null>(initialId)
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState(() => initialText ?? readPref(DRAFT_KEY, ''))
  const [level, setLevel] = useState<Level>('normal')
  const [guided, setGuided] = useState(() => readGuided(initialId))
  const [attached, setAttached] = useState<number[]>(initialFileId ? [initialFileId] : [])
  const [picking, setPicking] = useState(false)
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
    setTurns(
      history.data.map((m) => ({
        role: m.role === 'user' ? 'user' : 'assistant',
        text: m.text,
        messageId: m.id,
        response:
          m.role === 'user'
            ? undefined
            : (liveResponses.get(m.id) ??
              ({
                route: m.route ?? 'fallback',
                text: m.text,
                sources: m.sources,
                web_sources: m.web_sources ?? [],
                action: m.action ?? null,
                quick_replies: [],
                checks_passed: [],
                message_id: m.id,
              } as ChatResponse)),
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
    // The box grows with the text up to its max height, then scrolls
    const box = input.current
    if (box) {
      box.style.height = 'auto'
      box.style.height = `${box.scrollHeight}px`
    }
  }, [text])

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

  function toggleGuided(on: boolean) {
    setGuided(on)
    writeGuided(conversationId, on)
  }

  /** Upload files to the Library and attach them to the next message (CHT-07). */
  async function uploadFromChat(chosen: File[]) {
    setUploadError('')
    for (const file of chosen) {
      try {
        const stored = await upload.mutateAsync({ file })
        setUploaded((prev) => ({ ...prev, [stored.id]: stored.name }))
        setAttached((prev) => (prev.includes(stored.id) ? prev : [...prev, stored.id]))
      } catch (error) {
        setUploadError(`${file.name}: ${(error as Error).message}`)
      }
    }
  }

  async function submit(value: string, guidedAsked = guided) {
    const trimmed = value.trim()
    if (!trimmed || send.isPending || waitingForFile) return
    const guidedNow = guidedAsked || ASKS_TO_BE_TAUGHT.test(trimmed)
    if (guidedNow && !guided) toggleGuided(true) // CHT-14
    setText('')
    setTurns((prev) => [...prev, { role: 'user', text: trimmed }])
    const body = {
      text: trimmed,
      conversation_id: conversationId,
      page_context: pageContext,
      attached_file_ids: attached,
      explain_level: level,
      guided: guidedNow,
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
    if (res.conversation_id && res.conversation_id !== conversationId) {
      writeGuided(res.conversation_id, guidedNow) // the remounted thread keeps the mode
      setConversationId(res.conversation_id)
      onConversation?.(res.conversation_id)
    }
    const streamed = send.finishLive(res) // same update as the new turn: the text never blinks
    setTurns((prev) => [
      ...prev,
      { role: 'assistant', text: res.text, response: res, messageId: res.message_id, streamed },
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
  const fileById = new Map((files.data ?? []).map((f) => [f.id, f]))
  const statusOf = (id: number) =>
    fileById.get(id)?.status ?? (uploaded[id] ? 'processing' : 'ready')
  const waitingForFile = upload.isPending || processingIds.length > 0
  const prompts = suggestions.data?.length
    ? suggestions.data
    : ['chat.suggest1', 'chat.suggest2', 'chat.suggest3', 'chat.suggest4'].map((k) => t(k))

  const lastAssistant = turns.map((x) => x.role).lastIndexOf('assistant')
  const column = compact ? 'w-full' : 'mx-auto w-full max-w-3xl'

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div
        className={`min-h-0 flex-1 overflow-x-hidden overflow-y-auto ${compact ? 'px-4' : 'px-1'}`}
      >
        <div className={`${column} flex flex-col gap-6 py-4`} aria-live="polite">
          {gone && (
            <p role="status" className="rounded-md bg-surface-2 px-3 py-2 text-sm text-muted">
              {t('chat.conversationGone')}
            </p>
          )}
          {turns.length === 0 && !history.isLoading && (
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
                transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                className="flex justify-end"
              >
                <span className="sr-only">{t('chat.you')}</span>
                <p className="max-w-[85%] rounded-2xl rounded-br-md bg-accent-soft px-4 py-2.5 break-words whitespace-pre-wrap">
                  {turn.text}
                </p>
              </motion.article>
            ) : (
              <motion.article
                key={i}
                initial={turn.streamed ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                className="group flex gap-3"
              >
                <span aria-hidden className="mt-0.5 shrink-0">
                  <Mascot size={compact ? 28 : 32} mood="happy" />
                </span>
                <div className="flex min-w-0 flex-1 flex-col gap-3">
                  <span className="text-sm font-semibold">{t('chat.assistant')}</span>
                  <ChatMarkdown text={turn.text} />
                  {turn.response && turn.response.sources.length > 0 && (
                    <ul aria-label={t('chat.sources')} className="flex flex-wrap gap-2">
                      {turn.response.sources.map((s) => (
                        <li key={s.chunk_id} className="max-w-full">
                          <Link
                            to={`/library?file=${s.file_id}&page=${s.page}&hl=${encodeURIComponent((s.snippet ?? '').slice(0, 160))}`}
                            className="pressable inline-flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1 text-sm hover:bg-surface-3"
                          >
                            <FileText size={14} strokeWidth={1.5} aria-hidden />
                            <span className="truncate">{s.file_name}</span>
                            <span className="shrink-0 text-muted">
                              {t('chat.page', { page: s.page })}
                            </span>
                          </Link>
                        </li>
                      ))}
                    </ul>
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
                  {turn.response?.action && <ActionCardView card={turn.response.action} />}
                  {turn.response &&
                    turn.response.quick_replies.length > 0 &&
                    i === turns.length - 1 && (
                      <div className="flex flex-wrap gap-2">
                        {turn.response.quick_replies.map((reply) => (
                          <button
                            key={reply}
                            type="button"
                            onClick={() => {
                              if (STEP_BY_STEP.test(reply)) {
                                toggleGuided(true)
                                void submit(reply, true)
                              } else void submit(reply)
                            }}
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
              <p className="flex items-center gap-2 text-sm text-muted">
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
                {send.live.step ? t(`chat.steps.${send.live.step}`) : t('chat.thinking')}
              </p>
            </div>
          )}
          {send.isError && !isMissingConversation(send.error) && (
            <ErrorState message={send.error.message} />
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
                exit={{ opacity: 0, y: 8 }}
                transition={{ duration: 0.18 }}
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
            accept=".pdf,.docx,.pptx,.txt,.md,.png,.jpg,.jpeg,.webp"
            onChange={(e) => {
              void uploadFromChat(Array.from(e.target.files ?? []))
              e.target.value = '' // the same file can be chosen again
            }}
          />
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
            className="rounded-2xl border border-line bg-surface p-2 transition-colors duration-150 focus-within:border-accent"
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
                className="block max-h-48 w-full resize-none bg-transparent px-2 py-1.5 placeholder:text-muted focus-visible:outline-none"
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
                type="button"
                aria-pressed={guided}
                onClick={() => toggleGuided(!guided)}
                title={t('chat.guidedHint')}
                className={`pressable flex h-9 shrink-0 items-center gap-1.5 rounded-full px-3 text-sm ${
                  guided
                    ? 'bg-accent-soft font-semibold text-accent'
                    : 'text-muted hover:bg-surface-2 hover:text-ink'
                }`}
              >
                <Footprints size={16} strokeWidth={1.5} aria-hidden />
                <span className={compact ? 'sr-only' : 'max-sm:sr-only'}>{t('chat.guided')}</span>
              </button>
              <button
                type="submit"
                disabled={!text.trim() || send.isPending || waitingForFile}
                aria-label={t('chat.send')}
                className="pressable ml-auto grid size-9 shrink-0 place-items-center rounded-full bg-accent text-accent-ink hover:bg-accent-hover disabled:opacity-40"
              >
                <ArrowUp size={18} strokeWidth={2} aria-hidden />
              </button>
            </div>
          </form>
          {guided && me.data && !me.data.save_chat_history && (
            <p role="status" className="pt-2 text-center text-xs text-warn">
              {t('chat.guidedPrivate')}
            </p>
          )}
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
}: {
  response: ChatResponse
  text: string
  messageId: number | null
  showWhy: boolean
  /** The latest answer keeps its buttons visible; older ones show them on hover or focus. */
  alwaysVisible: boolean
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
        className={`-ml-1.5 flex items-center gap-0.5 transition-opacity duration-150 ${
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
