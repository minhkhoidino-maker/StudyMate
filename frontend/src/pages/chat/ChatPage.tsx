import {
  MessageSquarePlus,
  MessagesSquare,
  Pencil,
  PanelRight,
  Pin,
  PinOff,
  Search,
  Trash2,
  X,
} from 'lucide-react'
import { AnimatePresence } from 'motion/react'
import { useRef, useState } from 'react'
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
import { tabListKeys } from '../../app/askPanelA11y'
import { DisputeCard } from '../exams/DisputeCard'
import { ChatThread } from './ChatThread'
import { SideChatPanel } from './SideChatPanel'
import { LessonTab, type TreeJump } from './LessonTree'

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
  const drawer = useRef<HTMLDialogElement>(null)
  // E2E-04: the conversation's lesson is shown here, where the chat says the plan lives
  const [tab, setTab] = useState<'chat' | 'lesson'>('chat')
  const [jump, setJump] = useState<{ id: number; label: string; value: string } | null>(null)
  const [startLesson, setStartLesson] = useState<{ id: number; text: string } | null>(null)
  function startLessonFromFile() {
    setStartLesson((prev) => ({ id: (prev?.id ?? 0) + 1, text: t('chat.lesson.startPrompt') }))
    setTab('chat') // the lesson is started in the chat, with the file picker open
  }
  // CHT-19: the side chat beside this one; drafts travel both ways as {id, text}
  const [sideOpen, setSideOpen] = useState(false)
  const [sideDraft, setSideDraft] = useState<{ id: number; text: string } | null>(null)
  const [mainDraft, setMainDraft] = useState<{ id: number; text: string } | null>(null)
  const sideShown = sideOpen && current !== null // a new, unsaved chat has nothing to side with
  function closeSide() {
    setSideOpen(false)
    setSideDraft(null)
  }
  function askSide(quote: string) {
    setSideDraft((prev) => ({ id: (prev?.id ?? 0) + 1, text: quote }))
    setSideOpen(true)
  }
  function bringToMain(text: string) {
    setMainDraft((prev) => ({ id: (prev?.id ?? 0) + 1, text }))
  }
  function jumpTo(to: TreeJump) {
    setJump((prev) => ({ id: (prev?.id ?? 0) + 1, ...to }))
    setTab('chat')
  }

  /** New chat, search and the conversation list; in the phone drawer the row buttons are
   *  always shown (no hover on touch) and picking a chat closes the drawer (CHT-08). */
  function conversationList(inDrawer: boolean) {
    function pick(next: Record<string, string>) {
      setParams(next)
      if (inDrawer) drawer.current?.close()
    }
    return (
      <>
        <Button variant="secondary" onClick={() => pick({})}>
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
                onClick={() => pick({ c: String(c.id) })}
                className={`pressable flex h-8 min-w-0 flex-1 items-center gap-1.5 rounded-md px-2 text-left text-sm ${
                  current === c.id
                    ? 'bg-surface-2 font-medium'
                    : 'text-muted hover:bg-surface-2 hover:text-ink'
                }`}
              >
                {c.pinned && <Pin size={12} strokeWidth={1.5} aria-hidden />}
                <span className="truncate">{c.title}</span>
              </button>
              <div
                className={
                  inDrawer
                    ? 'flex'
                    : 'flex opacity-0 focus-within:opacity-100 group-hover:opacity-100'
                }
              >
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
      </>
    )
  }

  return (
    <section
      className={`relative grid h-[calc(100dvh-9rem)] gap-6 md:grid-cols-[15rem_1fr] ${
        sideShown
          ? 'lg:grid-cols-[1fr_clamp(320px,32vw,440px)] 2xl:grid-cols-[15rem_1fr_clamp(320px,32vw,440px)]'
          : ''
      }`}
    >
      {/* with the side chat open the list steps aside until the screen is wide enough for both */}
      <aside
        className={`hidden min-h-0 flex-col gap-3 md:flex ${sideShown ? 'lg:hidden 2xl:flex' : ''}`}
      >
        {conversationList(false)}
      </aside>
      {/* CHT-08: under 768 px the list opens as a drawer from the left */}
      <dialog
        ref={drawer}
        aria-label={t('chat.conversations')}
        onClick={(e) => {
          if (e.target === e.currentTarget) drawer.current?.close() // the backdrop
        }}
        className="chat-drawer m-0 h-dvh max-h-dvh w-[min(20rem,85vw)] max-w-none bg-surface p-0 text-ink backdrop:bg-frame/80 shadow-lg md:hidden"
      >
        <div className="flex h-full min-h-0 flex-col gap-3 p-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">{t('chat.conversations')}</h2>
            <button
              type="button"
              aria-label={t('common.close')}
              onClick={() => drawer.current?.close()}
              className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink"
            >
              <X size={16} strokeWidth={1.5} aria-hidden />
            </button>
          </div>
          {conversationList(true)}
        </div>
      </dialog>

      <div className="flex min-h-0 min-w-0 flex-col gap-4">
        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label={t('chat.showConversations')}
            aria-haspopup="dialog"
            onClick={() => drawer.current?.showModal()}
            className="pressable -ml-1.5 grid size-9 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink md:hidden"
          >
            <MessagesSquare size={18} strokeWidth={1.5} aria-hidden />
          </button>
          <h1 className="text-xl font-semibold tracking-tight whitespace-nowrap sm:text-2xl">
            {t('chat.title')}
          </h1>
          <button
            type="button"
            aria-label={t('chat.side.open')}
            aria-expanded={sideShown}
            disabled={current === null}
            title={current === null ? t('chat.side.needsChat') : t('chat.side.open')}
            onClick={() => (sideShown ? closeSide() : setSideOpen(true))}
            className={`pressable ml-auto inline-flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm hover:bg-surface-2 disabled:opacity-40 disabled:hover:bg-transparent ${
              sideShown ? 'bg-surface-2 text-ink' : 'text-muted hover:text-ink'
            }`}
          >
            <PanelRight size={16} strokeWidth={1.5} aria-hidden />
            <span className="hidden lg:inline">{t('chat.side.title')}</span>
          </button>
          <div
            role="tablist"
            aria-label={t('chat.lesson.tabs')}
            className="inline-flex rounded-md bg-surface-2 p-0.5"
            onKeyDown={(e) =>
              tabListKeys(e, ['chat', 'lesson'] as const, tab, setTab, (x) => `chat-tab-${x}`)
            }
          >
            {(['chat', 'lesson'] as const).map((name) => (
              <button
                key={name}
                type="button"
                role="tab"
                id={`chat-tab-${name}`}
                aria-selected={tab === name}
                tabIndex={tab === name ? 0 : -1}
                aria-controls={`chat-panel-${name}`}
                onClick={() => setTab(name)}
                className={`pressable h-8 rounded-sm px-2.5 text-sm whitespace-nowrap ${
                  tab === name ? 'bg-surface font-medium text-ink' : 'text-muted hover:text-ink'
                }`}
              >
                {t(`chat.lesson.tab.${name}`)}
              </button>
            ))}
          </div>
        </div>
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
        <div
          id="chat-panel-chat"
          role="tabpanel"
          aria-labelledby="chat-tab-chat"
          hidden={tab !== 'chat'}
          className="flex min-h-0 flex-1 flex-col"
        >
          <ChatThread
            key={current ?? 'new'}
            conversationId={current}
            initialFileId={fileId}
            initialText={prompt}
            choiceRequest={
              jump
                ? { id: jump.id, label: jump.label, choice: { part_id: 'tree', value: jump.value } }
                : null
            }
            startRequest={startLesson}
            onOpenTree={() => setTab('lesson')}
            draft={mainDraft}
            onAskSide={askSide}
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
        <div
          id="chat-panel-lesson"
          role="tabpanel"
          aria-labelledby="chat-tab-lesson"
          hidden={tab !== 'lesson'}
          className="flex min-h-0 flex-1 flex-col overflow-y-auto"
        >
          {tab === 'lesson' && (
            <LessonTab conversationId={current} onJump={jumpTo} onStart={startLessonFromFile} />
          )}
        </div>
      </div>

      <AnimatePresence>
        {sideShown && current !== null && (
          <SideChatPanel
            key={current}
            mainId={current}
            draft={sideDraft}
            onBring={bringToMain}
            onClose={closeSide}
          />
        )}
      </AnimatePresence>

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
