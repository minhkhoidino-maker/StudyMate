import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Pin, Plus, Search, Send, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { api, type Model } from '../../api/client'
import { useMe } from '../../api/hooks/auth'
import { useButlerSend, useButlerStep } from '../../api/hooks/butler'
import { useShell } from '../../app/shellContext'
import { Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import '../../styles/modules/butler.css'
import '../../styles/modules/chat.css'
import { MarkdownView } from '../books/AssetStudio'

type Conversation = Model<'Conversation'>
type Message = Model<'Message'>

/** The butler expanded to a full page (Q4 "Butler chat box → full chat page"): past
 *  conversations on the left, the thread on the right. Plans still need the student's own
 *  words to run, and run step by step. */
export default function ChatPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const qc = useQueryClient()
  const me = useMe()
  const [q, setQ] = useState('')
  const [active, setActive] = useState<number | null>(null)
  const [input, setInput] = useState('')
  const conversations = useQuery({
    queryKey: ['conversations', q],
    queryFn: () => api<Conversation[]>(`/conversations${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  })
  const messages = useQuery({
    queryKey: ['conversation', active, 'messages'],
    queryFn: () => api<Message[]>(`/conversations/${active}/messages`),
    enabled: active !== null,
  })
  const send = useButlerSend()
  const step = useButlerStep()
  const remove = useMutation({
    mutationFn: (id: number) => api<void>(`/conversations/${id}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['conversations'] }),
  })
  const pin = useMutation({
    mutationFn: (c: Conversation) =>
      api<Conversation>(`/conversations/${c.id}`, { method: 'PATCH', body: { pinned: !c.pinned } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['conversations'] }),
  })
  const bottom = useRef<HTMLDivElement>(null)
  const aiOff = me.data ? !me.data.ai_enabled : false

  useEffect(() => bottom.current?.scrollIntoView({ block: 'end' }), [messages.data])

  async function submit(e: FormEvent) {
    e.preventDefault()
    const text = input.trim()
    if (!text) return
    setInput('')
    try {
      let reply = await send.mutateAsync({ text, conversation_id: active, page: 'chat' })
      if (reply.conversation_id) setActive(reply.conversation_id)
      while (reply.kind === 'running' && reply.plan_id)
        reply = await step.mutateAsync(reply.plan_id)
      if (reply.kind !== 'answer') toast(reply.text.split('\n')[0])
      await qc.invalidateQueries({
        queryKey: ['conversation', reply.conversation_id ?? active, 'messages'],
      })
      await qc.invalidateQueries({ queryKey: ['conversations'] })
    } catch (err) {
      toast(errorText(t, err))
    }
  }

  const list = [...(conversations.data ?? [])].sort(
    (a, b) => Number(b.pinned) - Number(a.pinned) || b.id - a.id,
  )
  const current = list.find((c) => c.id === active)

  return (
    <div className="sm-cf-layout">
      <aside className="sm-cf-sidebar">
        <div className="sm-cf-side-top">
          <div className="sm-cf-side-head">
            <h2 className="sm-cf-side-title">{t('chat.conversations')}</h2>
            <button type="button" className="sm-bt-btn-primary-sm" onClick={() => setActive(null)}>
              <Plus size={12} aria-hidden /> {t('butler.newChat')}
            </button>
          </div>
          <div className="sm-cf-search-wrap">
            <Search size={12} className="sm-cf-search-ico" aria-hidden />
            <label className="sm-visually-hidden" htmlFor="cf-search">
              {t('common.search')}
            </label>
            <input
              id="cf-search"
              className="sm-cf-search"
              placeholder={t('chat.search')}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
        </div>
        <div className="sm-cf-thread-list">
          {conversations.isPending ? (
            <Loading />
          ) : list.length === 0 ? (
            <div className="sm-bt-empty">{t('chat.none')}</div>
          ) : (
            list.map((c) => (
              <div key={c.id} className={`sm-cf-thread ${c.id === active ? 'is-active' : ''}`}>
                <button
                  type="button"
                  className="sm-cf-thread-main text-left"
                  aria-current={c.id === active}
                  onClick={() => setActive(c.id)}
                >
                  <span className="sm-cf-thread-title">
                    {c.pinned && <Pin size={10} className="sm-cf-pin-mark" aria-hidden />}{' '}
                    {c.title || t('chat.untitled')}
                  </span>
                  <span className="sm-cf-thread-meta">
                    {new Date(c.created_at).toLocaleDateString()}
                  </span>
                </button>
                <span className="sm-cf-thread-acts">
                  <button
                    type="button"
                    className="sm-cf-tiny-btn"
                    aria-label={c.pinned ? t('chat.unpin') : t('chat.pin')}
                    onClick={() => pin.mutate(c)}
                  >
                    <Pin size={11} aria-hidden />
                  </button>
                  <button
                    type="button"
                    className="sm-cf-tiny-btn"
                    aria-label={t('common.delete')}
                    onClick={() =>
                      remove.mutate(c.id, { onSuccess: () => c.id === active && setActive(null) })
                    }
                  >
                    <Trash2 size={11} aria-hidden />
                  </button>
                </span>
              </div>
            ))
          )}
        </div>
      </aside>
      <section className="sm-cf-main">
        <div className="sm-cf-main-head">
          <div className="sm-cf-main-title-wrap">
            <Sparkles size={15} aria-hidden />
            <h1 className="sm-cf-main-title">{current?.title || t('chat.newTitle')}</h1>
          </div>
          {aiOff && <span className="sm-bt-noai-badge">{t('butler.noAi')}</span>}
        </div>
        <div className="sm-cf-messages" aria-live="polite">
          {active === null ? (
            <div className="sm-bt-empty">{aiOff ? t('butler.offHint') : t('butler.empty')}</div>
          ) : messages.isPending ? (
            <Loading />
          ) : (
            (messages.data ?? []).map((m) =>
              m.role === 'user' ? (
                <div key={m.id} className="sm-bt-msg sm-bt-msg-user">
                  <div className="sm-bt-bubble sm-bt-bubble-user">{m.text}</div>
                </div>
              ) : (
                <div key={m.id} className="sm-bt-msg sm-bt-msg-butler">
                  <div className="sm-bt-bubble sm-bt-bubble-butler">
                    <MarkdownView text={m.text} />
                    {m.sources.length > 0 && (
                      <div className="sm-bt-cites">
                        {m.sources.slice(0, 4).map((s, i) => (
                          <button
                            key={i}
                            type="button"
                            className="sm-bt-cite-pill"
                            disabled={!s.book_id}
                            onClick={() =>
                              s.book_id &&
                              navigate(
                                s.asset_id
                                  ? `/books/${s.book_id}/assets/${s.asset_id}`
                                  : `/books/${s.book_id}`,
                              )
                            }
                          >
                            <BookOpen size={11} aria-hidden /> {s.file_name}
                            {s.page ? ` · p.${s.page}` : ''}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ),
            )
          )}
          {send.isPending && <div className="sm-bt-typing">{t('butler.thinking')}</div>}
          <div ref={bottom} />
        </div>
        <form className="sm-cf-composer sm-bt-input-row" onSubmit={(e) => void submit(e)}>
          <label className="sm-visually-hidden" htmlFor="cf-input">
            {t('butler.placeholder')}
          </label>
          <input
            id="cf-input"
            className="sm-bt-input"
            placeholder={t('butler.placeholder')}
            value={input}
            disabled={aiOff}
            onChange={(e) => setInput(e.target.value)}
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
      </section>
    </div>
  )
}
