import {
  AlertTriangle,
  BookOpen,
  Check,
  History,
  Maximize2,
  Plus,
  Send,
  Sparkles,
  Square,
  Undo2,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'

import { useMe, useUpdateMe } from '../../api/hooks/auth'
import {
  useButlerActions,
  useButlerSend,
  useButlerStep,
  useButlerStop,
  useButlerSuggestions,
  useButlerUndo,
  type ButlerAction,
  type ButlerReply,
} from '../../api/hooks/butler'
import { errorText } from '../../lib/apiError'
import { butlerPage, pageName } from '../../app/pages'

type NewMsg =
  { role: 'user'; text: string } | { role: 'butler'; reply: ButlerReply; failed?: boolean }
type Msg = NewMsg & { id: number; time: string }

const LEVELS = ['primary', 'middle', 'high', 'university'] as const

/** Numbered plan lines ("1. Move …") become the live step labels. */
export function planSteps(text: string): string[] {
  return text
    .split('\n')
    .map((l) => /^\s*\d+\.\s+(.*)$/.exec(l)?.[1])
    .filter((s): s is string => Boolean(s))
}

function now() {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

/**
 * The global butler (A20): the floating pill and its glass panel on every page. Questions get an
 * answer from the student's Books; commands become a plan the student confirms in their own
 * words, then run live step by step with Stop and Undo. Off without AI.
 */
export function ButlerPanel({
  open,
  onOpenChange,
  prefill,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  prefill: { text: string; n: number } | null
}) {
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const me = useMe()
  const updateMe = useUpdateMe()
  const [tab, setTab] = useState<'chat' | 'history'>('chat')
  const [messages, setMessages] = useState<Msg[]>([])
  const [conversationId, setConversationId] = useState<number | null>(null)
  const [input, setInput] = useState('')
  const [labels, setLabels] = useState<Record<string, string[]>>({})
  const [dismissed, setDismissed] = useState(false)
  const bodyRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const stopRef = useRef(false)
  const nextId = useRef(1)

  const send = useButlerSend()
  const step = useButlerStep()
  const stop = useButlerStop()
  const undo = useButlerUndo()
  const suggestions = useButlerSuggestions(open && !dismissed)
  const actions = useButlerActions(open && tab === 'history')
  const aiOff = me.data ? !me.data.ai_enabled : false
  const page = pageName(location.pathname)

  useEffect(() => {
    if (prefill) {
      setInput(prefill.text)
      setTab('chat')
      requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [prefill])

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight })
  }, [messages])

  function push(m: NewMsg) {
    const msg = { ...m, id: nextId.current++, time: now() } as Msg
    setMessages((list) => [...list, msg])
    return msg.id
  }

  function replace(id: number, reply: ButlerReply) {
    setMessages((list) =>
      list.map((m) => (m.id === id && m.role === 'butler' ? { ...m, reply } : m)),
    )
  }

  /** Run a confirmed plan one action at a time so the student sees each change land. */
  async function runLive(msgId: number, first: ButlerReply) {
    let reply = first
    stopRef.current = false
    while (reply.kind === 'running' && reply.plan_id && !stopRef.current) {
      try {
        reply = await step.mutateAsync(reply.plan_id)
        replace(msgId, reply)
      } catch (e) {
        push({
          role: 'butler',
          reply: { ...reply, kind: 'clarify', text: errorText(t, e) },
          failed: true,
        })
        return
      }
    }
  }

  async function submit(text: string) {
    const clean = text.trim()
    if (!clean || send.isPending) return
    setInput('')
    setTab('chat')
    push({ role: 'user', text: clean })
    try {
      const reply = await send.mutateAsync({
        text: clean,
        conversation_id: conversationId,
        page: butlerPage(location.pathname),
      })
      if (reply.conversation_id) setConversationId(reply.conversation_id)
      if (reply.kind === 'plan' && reply.plan_id) {
        setLabels((l) => ({ ...l, [reply.plan_id!]: planSteps(reply.text) }))
      }
      const id = push({ role: 'butler', reply })
      if (reply.kind === 'running') void runLive(id, reply)
    } catch (e) {
      push({
        role: 'butler',
        reply: {
          kind: 'clarify',
          text: errorText(t, e),
          actions: [],
          conversation_id: null,
          plan_id: null,
          response: null,
        },
        failed: true,
      })
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void submit(input)
  }

  async function onStop(msgId: number, planId: string) {
    stopRef.current = true
    try {
      replace(msgId, await stop.mutateAsync(planId))
    } catch {
      // the loop already stopped; the next step call would have failed the same way
    }
  }

  async function onUndo(msgId: number | null, planId: string) {
    try {
      const reply = await undo.mutateAsync(planId)
      if (msgId) replace(msgId, reply)
    } catch (e) {
      push({
        role: 'butler',
        reply: {
          kind: 'clarify',
          text: errorText(t, e),
          actions: [],
          conversation_id: null,
          plan_id: null,
          response: null,
        },
        failed: true,
      })
    }
  }

  function cycleLevel() {
    const current = me.data?.learner_level ?? 'university'
    const next = LEVELS[(LEVELS.indexOf(current) + 1) % LEVELS.length]
    updateMe.mutate({ learner_level: next })
  }

  const suggestion = !dismissed ? suggestions.data?.[0] : undefined

  if (location.pathname === '/chat') return null

  return (
    <div className="sm-bt-float-wrap">
      {open && (
        <section className="sm-bt-panel" aria-label={t('butler.title')}>
          <div className="sm-bt-header">
            <div className="sm-bt-title-group">
              <span className="sm-bt-logo">
                <Sparkles size={14} aria-hidden />
              </span>
              <h2 className="serif-display sm-bt-title">{t('butler.title')}</h2>
              {aiOff && <span className="sm-bt-noai-badge">{t('butler.noAi')}</span>}
            </div>
            <div className="sm-bt-head-actions">
              <button
                type="button"
                className={`sm-bt-icon-btn ${tab === 'history' ? 'is-active' : ''}`}
                aria-label={t('butler.history')}
                aria-pressed={tab === 'history'}
                onClick={() => setTab(tab === 'history' ? 'chat' : 'history')}
              >
                <History size={14} aria-hidden />
              </button>
              <button
                type="button"
                className="sm-bt-icon-btn"
                aria-label={t('butler.expand')}
                onClick={() => {
                  onOpenChange(false)
                  navigate('/chat')
                }}
              >
                <Maximize2 size={14} aria-hidden />
              </button>
              <button
                type="button"
                className="sm-bt-icon-btn"
                aria-label={t('common.close')}
                onClick={() => onOpenChange(false)}
              >
                <X size={14} aria-hidden />
              </button>
            </div>
          </div>

          <div className="sm-bt-subbar">
            <span className="sm-bt-context-pill">
              {t('butler.context', { page: t(`nav.${page}`) })}
            </span>
            <div className="sm-bt-switcher">
              <button
                type="button"
                className="sm-bt-mini-btn"
                aria-label={t('butler.newChat')}
                onClick={() => {
                  setMessages([])
                  setConversationId(null)
                }}
              >
                <Plus size={13} aria-hidden />
              </button>
            </div>
          </div>

          {tab === 'chat' && suggestion && (
            <div className="sm-bt-proactive-slot">
              <div className="sm-bt-proactive">
                <button
                  type="button"
                  className="sm-bt-proactive-btn"
                  onClick={() => void submit(suggestion.text)}
                >
                  <span className="sm-bt-proactive-dot" />
                  <span>{suggestion.text}</span>
                </button>
                <button
                  type="button"
                  className="sm-bt-proactive-x"
                  aria-label={t('butler.dismiss')}
                  onClick={() => setDismissed(true)}
                >
                  ×
                </button>
              </div>
            </div>
          )}

          <div className="sm-bt-body" ref={bodyRef} aria-live="polite">
            {tab === 'history' ? (
              <History_
                actions={actions.data ?? []}
                loading={actions.isPending}
                onUndo={(p) => void onUndo(null, p)}
                labels={labels}
              />
            ) : messages.length === 0 ? (
              <div className="sm-bt-empty">{aiOff ? t('butler.offHint') : t('butler.empty')}</div>
            ) : (
              messages.map((m) =>
                m.role === 'user' ? (
                  <div key={m.id} className="sm-bt-msg sm-bt-msg-user">
                    <div className="sm-bt-bubble sm-bt-bubble-user">{m.text}</div>
                    <div className="sm-bt-meta">{m.time}</div>
                  </div>
                ) : (
                  <ButlerMessage
                    key={m.id}
                    msg={m}
                    labels={labels}
                    onConfirmHint={() => {
                      setInput(t('butler.confirmWords'))
                      inputRef.current?.focus()
                    }}
                    onStop={(p) => void onStop(m.id, p)}
                    onUndo={(p) => void onUndo(m.id, p)}
                    onOpenBook={(id) => navigate(`/books/${id}`)}
                  />
                ),
              )
            )}
            {send.isPending && <div className="sm-bt-typing">{t('butler.thinking')}</div>}
          </div>

          {tab === 'chat' && (
            <div className="sm-bt-footer">
              <div className="sm-bt-controls-row">
                <button
                  type="button"
                  className="sm-bt-ctrl-chip"
                  onClick={cycleLevel}
                  title={t('butler.levelHint')}
                >
                  {t('butler.level')}:{' '}
                  <strong>{t(`levels.${me.data?.learner_level ?? 'university'}`)}</strong>
                </button>
              </div>
              <form className="sm-bt-input-row" onSubmit={onSubmit}>
                <label className="sm-visually-hidden" htmlFor="butler-input">
                  {t('butler.placeholder')}
                </label>
                <input
                  id="butler-input"
                  ref={inputRef}
                  className="sm-bt-input"
                  placeholder={t('butler.placeholder')}
                  autoComplete="off"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  disabled={aiOff}
                />
                <button
                  type="submit"
                  className="sm-bt-send-btn"
                  aria-label={t('butler.send')}
                  disabled={aiOff || !input.trim() || send.isPending}
                >
                  <Send size={14} aria-hidden />
                </button>
              </form>
            </div>
          )}
        </section>
      )}

      <button
        type="button"
        className={`sm-bt-pill ${open ? 'is-open' : ''}`}
        aria-expanded={open}
        onClick={() => onOpenChange(!open)}
      >
        <span className="sm-bt-pill-icon">
          <Sparkles size={14} aria-hidden />
        </span>
        <span className="sm-bt-pill-label">{t('butler.title')}</span>
        {(suggestions.data?.length ?? 0) > 0 && !dismissed && <span className="sm-bt-pill-dot" />}
      </button>
    </div>
  )
}

function ButlerMessage({
  msg,
  labels,
  onConfirmHint,
  onStop,
  onUndo,
  onOpenBook,
}: {
  msg: Extract<Msg, { role: 'butler' }>
  labels: Record<string, string[]>
  onConfirmHint: () => void
  onStop: (planId: string) => void
  onUndo: (planId: string) => void
  onOpenBook: (bookId: number) => void
}) {
  const { t } = useTranslation()
  const r = msg.reply
  const planId = r.plan_id ?? ''

  if (r.kind === 'plan') {
    const steps = labels[planId] ?? r.actions.map((a) => a.action)
    return (
      <div className="sm-bt-msg sm-bt-msg-butler">
        <div className="sm-bt-plan-card">
          <div className="sm-bt-plan-head">
            <span>
              <Sparkles size={12} aria-hidden /> {t('butler.planTitle')}
            </span>
            <span className="sm-bt-badge sm-bt-badge-warm">
              {t('butler.steps', { count: steps.length })}
            </span>
          </div>
          <ol className="sm-bt-plan-steps">
            {steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
          <div className="sm-bt-plan-foot">
            <span className="sm-bt-plan-hint">{t('butler.confirmHint')}</span>
            <button type="button" className="sm-bt-btn-soft" onClick={onConfirmHint}>
              {t('butler.confirmButton')}
            </button>
          </div>
        </div>
        <div className="sm-bt-meta">{msg.time}</div>
      </div>
    )
  }

  if (r.kind === 'running' || r.kind === 'done' || (r.kind === 'cancelled' && r.actions.length)) {
    const steps = labels[planId] ?? []
    const total = r.actions.length || 1
    const applied = r.actions.filter((a) => a.status === 'applied').length
    const running = r.kind === 'running'
    const stopped = r.actions.some((a) => a.status === 'stopped')
    const undone =
      r.actions.length > 0 &&
      r.actions.every((a) => a.status === 'undone' || a.status === 'stopped')
    return (
      <div className="sm-bt-msg sm-bt-msg-butler">
        <div className="sm-bt-exec-card">
          <div className="sm-bt-exec-head">
            <span>
              {running ? t('butler.running') : stopped ? t('butler.stopped') : t('butler.applied')}
            </span>
            {running ? (
              <button type="button" className="sm-bt-btn-stop" onClick={() => onStop(planId)}>
                <Square size={11} aria-hidden /> {t('butler.stop')}
              </button>
            ) : undone ? (
              <span className="sm-bt-badge sm-bt-badge-muted">{t('butler.undone')}</span>
            ) : applied > 0 ? (
              <button type="button" className="sm-bt-btn-undo" onClick={() => onUndo(planId)}>
                <Undo2 size={11} aria-hidden /> {t('butler.undo')}
              </button>
            ) : null}
          </div>
          <div className="sm-bt-progress-track">
            <div
              className={`sm-bt-progress-bar ${stopped ? 'is-stopped' : ''}`}
              style={{ width: `${(applied / total) * 100}%` }}
            />
          </div>
          <ul className="sm-bt-exec-steps">
            {r.actions.map((a, i) => (
              <li key={a.id} className={`is-${stepClass(a)}`}>
                <span className="sm-bt-step-dot">
                  {a.status === 'applied' ? (
                    <Check size={10} aria-hidden />
                  ) : a.status === 'stopped' ? (
                    '×'
                  ) : (
                    '•'
                  )}
                </span>
                <span>{steps[i] ?? a.action}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="sm-bt-meta">{msg.time}</div>
      </div>
    )
  }

  const response = r.response
  const fromBooks = (response?.sources.length ?? 0) > 0
  return (
    <div className="sm-bt-msg sm-bt-msg-butler">
      <div className={`sm-bt-bubble sm-bt-bubble-butler ${msg.failed ? 'is-error' : ''}`}>
        {r.kind === 'answer' && response && (
          <div className="sm-bt-source-row">
            {fromBooks ? (
              <span className="sm-bt-badge sm-bt-badge-sage">
                <BookOpen size={11} aria-hidden /> {t('butler.fromBooks')}
              </span>
            ) : (
              <span className="sm-bt-badge sm-bt-badge-amber">
                <AlertTriangle size={11} aria-hidden /> {t('butler.notFromBooks')}
              </span>
            )}
          </div>
        )}
        {r.kind === 'off' && (
          <div className="sm-bt-source-row">
            <span className="sm-bt-badge sm-bt-badge-amber">{t('butler.noAi')}</span>
          </div>
        )}
        <div className="sm-bt-text" style={{ whiteSpace: 'pre-wrap' }}>
          {response?.text ?? r.text}
        </div>
        {fromBooks && (
          <div className="sm-bt-cites">
            {response!.sources.slice(0, 4).map((s, i) => (
              <button
                key={i}
                type="button"
                className="sm-bt-cite-pill"
                disabled={!s.book_id}
                onClick={() => s.book_id && onOpenBook(s.book_id)}
              >
                <BookOpen size={11} aria-hidden /> {s.file_name}
                {s.page ? ` · p.${s.page}` : ''}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="sm-bt-meta">{msg.time}</div>
    </div>
  )
}

function stepClass(a: ButlerAction) {
  if (a.status === 'applied') return 'done'
  if (a.status === 'stopped' || a.status === 'failed') return 'stopped'
  if (a.status === 'undone') return 'stopped'
  return 'pending'
}

/** Action history grouped by plan, newest first, each with Undo (A20). */
function History_({
  actions,
  loading,
  onUndo,
  labels,
}: {
  actions: ButlerAction[]
  loading: boolean
  onUndo: (planId: string) => void
  labels: Record<string, string[]>
}) {
  const { t } = useTranslation()
  const plans = new Map<string, ButlerAction[]>()
  for (const a of [...actions].sort((x, y) => y.id - x.id)) {
    plans.set(a.plan_id, [...(plans.get(a.plan_id) ?? []), a])
  }
  return (
    <>
      <div className="sm-bt-history-header">
        <span className="serif-display">{t('butler.history')}</span>
        <span className="sm-bt-badge sm-bt-badge-warm">
          {t('butler.logged', { count: plans.size })}
        </span>
      </div>
      {loading ? (
        <div className="sm-bt-empty">{t('common.loading')}</div>
      ) : plans.size === 0 ? (
        <div className="sm-bt-empty">{t('butler.noHistory')}</div>
      ) : (
        <div className="sm-bt-history-list">
          {[...plans.entries()].map(([planId, rows]) => {
            const ordered = [...rows].sort((a, b) => a.position - b.position)
            const undone = ordered.every((a) => a.status !== 'applied')
            const command = String((ordered[0].result as { command?: string })?.command ?? '')
            return (
              <div key={planId} className={`sm-bt-history-item ${undone ? 'is-undone' : ''}`}>
                <div className="sm-bt-history-top">
                  <div className="sm-bt-history-title">{command || ordered[0].action}</div>
                  {undone ? (
                    <span className="sm-bt-badge sm-bt-badge-muted">
                      {t(`butler.status.${ordered[0].status}`)}
                    </span>
                  ) : (
                    <button type="button" className="sm-bt-btn-undo" onClick={() => onUndo(planId)}>
                      <Undo2 size={11} aria-hidden /> {t('butler.undo')}
                    </button>
                  )}
                </div>
                <ul className="sm-bt-history-steps">
                  {ordered.map((a, i) => (
                    <li key={a.id}>
                      {labels[planId]?.[i] ?? a.action} · {t(`butler.status.${a.status}`)}
                    </li>
                  ))}
                </ul>
                <div className="sm-bt-history-foot">
                  <span>{new Date(ordered[0].created_at).toLocaleString()}</span>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </>
  )
}
