import { CornerUpLeft, History, Plus, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useDialogFocus } from '../../app/askPanelA11y'
import { useSideChats } from '../../api/hooks/chat'
import { bringText } from '../../lib/chat'
import { panelIn, panelOut } from '../../lib/motion'
import { ChatThread } from './ChatThread'

type Props = {
  /** The main conversation this panel is a side chat of */
  mainId: number
  /** A draft for the side composer (the quoted answer of "Ask in side chat") */
  draft: { id: number; text: string } | null
  /** Put text into the main composer as a draft (not sent) */
  onBring: (text: string) => void
  onClose: () => void
}

function isWide(): boolean {
  return typeof window.matchMedia !== 'function' || window.matchMedia('(min-width: 768px)').matches
}

/**
 * The side chat (CHT-19): a narrow panel beside the main chat, like Claude desktop's. It asks an
 * aside on its own thread; the server lets it read the main chat and never lets it move the
 * lesson. At 768 px and up it is a right column (an overlay under 1024 px), below that a bottom
 * sheet. The main chat stays usable: nothing here traps focus.
 */
export function SideChatPanel({ mainId, draft, onBring, onClose }: Props) {
  const { t } = useTranslation()
  const root = useRef<HTMLElement>(null)
  const [wide, setWide] = useState(isWide)
  // `opened` is a side chat picked from the earlier ones; a new one starts empty. The thread
  // remounts on `nonce`, never when its own first answer gives it an id.
  const [opened, setOpened] = useState<number | null>(null)
  const [nonce, setNonce] = useState(0)
  const [menu, setMenu] = useState(false)
  const [answer, setAnswer] = useState('')
  // a draft already used by a thread is not put into the next one ("New side chat")
  const [spentDraft, setSpentDraft] = useState<number | null>(null)
  const earlier = useSideChats(mainId)
  useDialogFocus(true, root)

  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const query = window.matchMedia('(min-width: 768px)')
    const change = () => setWide(query.matches)
    query.addEventListener?.('change', change)
    return () => query.removeEventListener?.('change', change)
  }, [])

  function startOver(id: number | null) {
    setOpened(id)
    setSpentDraft(draft?.id ?? null)
    setAnswer('')
    setNonce((n) => n + 1)
    setMenu(false)
  }

  const iconButton =
    'pressable grid size-8 shrink-0 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-ink disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-muted'

  return (
    <motion.aside
      ref={root}
      tabIndex={-1}
      aria-label={t('chat.side.title')}
      onKeyDown={(e) => {
        if (e.key !== 'Escape') return
        e.stopPropagation()
        if (menu) setMenu(false)
        else onClose()
      }}
      initial={wide ? { x: 24, opacity: 0 } : { y: 24, opacity: 0 }}
      animate={{ x: 0, y: 0, opacity: 1, transition: panelIn }}
      exit={
        wide
          ? { x: 24, opacity: 0, transition: panelOut }
          : { y: 24, opacity: 0, transition: panelOut }
      }
      className="fixed inset-x-0 bottom-16 z-40 flex h-[min(calc(80dvh-4rem),36rem)] min-h-0 flex-col rounded-t-2xl border-t border-line bg-surface shadow-2xl md:absolute md:inset-x-auto md:inset-y-0 md:right-0 md:h-auto md:w-[clamp(320px,32vw,440px)] md:rounded-none md:rounded-l-2xl md:border-t-0 md:border-l lg:static lg:z-auto lg:shadow-none"
    >
      <div className="relative flex items-center gap-1 border-b border-line px-3 py-2">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-semibold">{t('chat.side.title')}</h2>
          <p className="truncate text-xs text-muted">{t('chat.side.subtitle')}</p>
        </div>
        <button
          type="button"
          aria-label={t('chat.side.new')}
          title={t('chat.side.new')}
          onClick={() => startOver(null)}
          className={iconButton}
        >
          <Plus size={16} strokeWidth={1.5} aria-hidden />
        </button>
        <button
          type="button"
          aria-label={t('chat.side.earlier')}
          title={t('chat.side.earlier')}
          aria-expanded={menu}
          aria-haspopup="true"
          onClick={() => setMenu((v) => !v)}
          className={iconButton}
        >
          <History size={16} strokeWidth={1.5} aria-hidden />
        </button>
        <button
          type="button"
          aria-label={t('chat.side.bring')}
          title={t('chat.side.bring')}
          disabled={!answer}
          onClick={() => onBring(bringText(t('chat.side.bringPrefix'), answer))}
          className={iconButton}
        >
          <CornerUpLeft size={16} strokeWidth={1.5} aria-hidden />
        </button>
        <button
          type="button"
          aria-label={t('common.close')}
          title={t('common.close')}
          onClick={onClose}
          className={iconButton}
        >
          <X size={16} strokeWidth={1.5} aria-hidden />
        </button>
        {menu && (
          <div className="absolute top-full right-3 left-3 z-10 mt-1 flex max-h-60 flex-col overflow-y-auto rounded-md border border-line bg-surface py-1 shadow-lg">
            {earlier.isLoading && (
              <p role="status" className="px-3 py-2 text-sm text-muted">
                {t('common.loading')}
              </p>
            )}
            {earlier.isError && (
              <p role="alert" className="px-3 py-2 text-sm text-danger">
                {t('common.error')}
              </p>
            )}
            {earlier.data?.length === 0 && (
              <p className="px-3 py-2 text-sm text-muted">{t('chat.side.noEarlier')}</p>
            )}
            <ul>
              {(earlier.data ?? []).map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    aria-current={opened === c.id ? 'true' : undefined}
                    onClick={() => startOver(c.id)}
                    className={`w-full truncate px-3 py-1.5 text-left text-sm hover:bg-surface-2 ${
                      opened === c.id ? 'font-medium' : ''
                    }`}
                  >
                    {c.title}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <ChatThread
        key={`${mainId}-${nonce}`}
        compact
        sideOf={mainId}
        conversationId={opened}
        draft={draft && draft.id !== spentDraft ? draft : null}
        onAnswer={setAnswer}
      />
    </motion.aside>
  )
}
