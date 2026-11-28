import { X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

import { panelIn, panelOut } from '../../lib/motion'

type Props = {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
  wide?: boolean
  initialFocus?: 'first-input' | 'dialog'
}

/** Modal dialog: Escape and the backdrop close it, focus moves inside (frontend-design: 240ms in,
 *  170ms out; overlay and panel share the timing, F7). */
export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
  wide = false,
  initialFocus = 'first-input',
}: Props) {
  const { t } = useTranslation()
  const titleId = useId()
  const panel = useRef<HTMLDivElement>(null)
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return
    const previous = document.activeElement as HTMLElement | null
    const target =
      initialFocus === 'dialog'
        ? panel.current
        : (panel.current?.querySelector<HTMLElement>('input, select, textarea') ??
          panel.current?.querySelector<HTMLElement>('button'))
    target?.focus()
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onCloseRef.current()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      previous?.focus()
    }
  }, [open, initialFocus])

  // E2E-05: rendered on <body>. The page sheet is a size container (`@container`), which makes
  // it the containing block of `position: fixed` children, so a dialog inside it was placed
  // against the scrolled page instead of the screen (off-screen at 360 px).
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 grid place-items-center p-4">
          <motion.div
            aria-hidden
            className="absolute inset-0 bg-frame/80"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1, transition: panelIn }}
            exit={{ opacity: 0, transition: panelOut }}
            onClick={onClose}
          />
          <motion.div
            ref={panel}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1, transition: panelIn }}
            exit={{ opacity: 0, scale: 0.96, transition: panelOut }}
            className={`relative flex max-h-[90vh] w-full flex-col rounded-sheet bg-surface shadow-2xl focus:outline-none ${
              wide ? 'max-w-3xl' : 'max-w-lg'
            }`}
          >
            <div className="flex items-center justify-between gap-4 px-6 pt-5">
              <h2 id={titleId} className="text-lg font-semibold">
                {title}
              </h2>
              <button
                type="button"
                onClick={onClose}
                aria-label={t('common.close')}
                className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-surface-2"
              >
                <X size={16} strokeWidth={1.5} aria-hidden />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">{children}</div>
            {footer && <div className="flex justify-end gap-2 px-6 pb-5">{footer}</div>}
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  )
}
