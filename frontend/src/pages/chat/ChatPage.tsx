import { MessageSquarePlus, Pencil, Pin, PinOff, Search, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import {
  useConversations,
  useDeleteConversation,
  useSearchConversations,
  useUpdateConversation,
  type Conversation,
} from '../../api/hooks/chat'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { DisputeCard } from '../exams/DisputeCard'
import { ChatThread } from './ChatThread'

/** Chat with the conversation list: new, search, rename, pin, delete (CHT-01..13). */
export default function ChatPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const current = params.get('c') ? Number(params.get('c')) : null
  const fileId = params.get('file') ? Number(params.get('file')) : null
  const prompt = params.get('prompt')
  // EXM-17: a reported question to settle beside this chat
  const dispute = params.get('dispute') ? Number(params.get('dispute')) : null
  const disputeExam = params.get('exam') ? Number(params.get('exam')) : null
  const [q, setQ] = useState('')
  const all = useConversations()
  const found = useSearchConversations(q)
  const update = useUpdateConversation()
  const remove = useDeleteConversation()
  const [renaming, setRenaming] = useState<Conversation | null>(null)
  const [title, setTitle] = useState('')
  const [deleting, setDeleting] = useState<Conversation | null>(null)
  const [gone, setGone] = useState(false) // CHT-08: the linked conversation did not exist
  const list = q.trim() ? (found.data ?? []) : (all.data ?? [])

  return (
    <section className="grid h-[calc(100dvh-9rem)] gap-6 md:grid-cols-[15rem_1fr]">
      <aside className="hidden min-h-0 flex-col gap-3 md:flex">
        <Button variant="secondary" onClick={() => setParams({})}>
          <MessageSquarePlus size={16} strokeWidth={1.5} aria-hidden />
          {t('chat.new')}
        </Button>
        <label className="relative flex items-center">
          <span className="sr-only">{t('chat.searchChats')}</span>
          <Search
            size={14}
            strokeWidth={1.5}
            className="absolute left-2.5 text-muted"
            aria-hidden
          />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t('chat.searchChats')}
            className="h-8 w-full rounded-md bg-surface-2 pl-8 pr-2 text-sm placeholder:text-muted"
          />
        </label>
        <ul className="flex min-h-0 flex-col gap-0.5 overflow-y-auto">
          {list.length === 0 && <li className="px-2 text-sm text-muted">{t('chat.noChats')}</li>}
          {list.map((c) => (
            <li key={c.id} className="group flex items-center">
              <button
                type="button"
                aria-current={current === c.id ? 'true' : undefined}
                onClick={() => setParams({ c: String(c.id) })}
                className={`pressable flex h-8 min-w-0 flex-1 items-center gap-1.5 rounded-md px-2 text-left text-sm ${
                  current === c.id
                    ? 'bg-surface-2 font-medium'
                    : 'text-muted hover:bg-surface-2 hover:text-ink'
                }`}
              >
                {c.pinned && <Pin size={12} strokeWidth={1.5} aria-hidden />}
                <span className="truncate">{c.title}</span>
              </button>
              <div className="flex opacity-0 focus-within:opacity-100 group-hover:opacity-100">
                <button
                  type="button"
                  aria-label={c.pinned ? t('chat.unpin') : t('chat.pin')}
                  onClick={() => update.mutate({ id: c.id, body: { pinned: !c.pinned } })}
                  className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2"
                >
                  {c.pinned ? (
                    <PinOff size={14} strokeWidth={1.5} aria-hidden />
                  ) : (
                    <Pin size={14} strokeWidth={1.5} aria-hidden />
                  )}
                </button>
                <button
                  type="button"
                  aria-label={t('chat.rename')}
                  onClick={() => {
                    setRenaming(c)
                    setTitle(c.title)
                  }}
                  className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2"
                >
                  <Pencil size={14} strokeWidth={1.5} aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={t('chat.delete')}
                  onClick={() => setDeleting(c)}
                  className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-danger"
                >
                  <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                </button>
              </div>
            </li>
          ))}
        </ul>
      </aside>

      <div className="flex min-h-0 min-w-0 flex-col gap-4">
        <h1 className="text-2xl font-semibold tracking-tight">{t('chat.title')}</h1>
        {dispute !== null && disputeExam !== null && (
          <DisputeCard
            questionId={dispute}
            examId={disputeExam}
            mine={params.get('mine') ?? ''}
            onClose={() => {
              const next = new URLSearchParams(params)
              for (const key of ['dispute', 'exam', 'mine', 'prompt']) next.delete(key)
              setParams(next, { replace: true })
            }}
          />
        )}
        {gone && current === null && (
          <p role="status" className="rounded-md bg-surface-2 px-3 py-2 text-sm text-muted">
            {t('chat.conversationGone')}
          </p>
        )}
        <ChatThread
          key={current ?? 'new'}
          conversationId={current}
          initialFileId={fileId}
          initialText={prompt}
          onMissingConversation={() => {
            // CHT-08: drop the dead id from the address; the thread remounts as a new chat
            setGone(true)
            const next = new URLSearchParams(params)
            next.delete('c')
            setParams(next, { replace: true })
          }}
          onConversation={(id) => {
            // Keep the dispute panel open while its conversation gets an id
            const next = new URLSearchParams(params)
            next.set('c', String(id))
            next.delete('prompt')
            setParams(next, { replace: true })
          }}
        />
      </div>

      <Dialog
        open={renaming !== null}
        onClose={() => setRenaming(null)}
        title={t('chat.rename')}
        footer={
          <Button
            disabled={!title.trim()}
            onClick={async () => {
              if (renaming)
                await update.mutateAsync({ id: renaming.id, body: { title: title.trim() } })
              setRenaming(null)
            }}
          >
            {t('common.save')}
          </Button>
        }
      >
        <label className="flex flex-col gap-1.5">
          <span className="text-sm font-medium">{t('chat.chatTitle')}</span>
          <input
            value={title}
            maxLength={120}
            onChange={(e) => setTitle(e.target.value)}
            className="h-10 rounded-md border border-line bg-surface px-3"
          />
        </label>
      </Dialog>
      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('chat.deleteTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={async () => {
                if (deleting) await remove.mutateAsync(deleting.id)
                if (deleting?.id === current) setParams({})
                setDeleting(null)
              }}
            >
              {t('chat.delete')}
            </Button>
          </>
        }
      >
        <p>{t('chat.deleteBody')}</p>
      </Dialog>
    </section>
  )
}
