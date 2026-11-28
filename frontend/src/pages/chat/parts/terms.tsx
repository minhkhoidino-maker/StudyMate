import { createContext, useContext, useId, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../../api/client'

type TermView = Model<'TermView'>

/** The terms of the current teaching turn (message-parts.md 2.2), read by ChatMarkdown so a
 *  **bold** word that is a new term, or an *italic* word that is a recalled one, gets its style
 *  and a definition popover. Matching ignores case and Vietnamese accents. */
export const TermsContext = createContext<TermView[]>([])

export function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()
    .trim()
}

/** The term a bold/italic span stands for, if any. */
export function useTermFor(text: string, status: TermView['status']): TermView | undefined {
  const terms = useContext(TermsContext)
  const key = fold(text)
  return terms.find((t) => t.status === status && fold(t.term) === key)
}

/** A marked term in an answer: new = accent underline, recall = dotted underline. Opens a small
 *  definition on hover, focus or press (keyboard: Tab to it, Enter toggles, Escape closes). */
export function TermMark({ term, children }: { term: TermView; children: ReactNode }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const id = useId()
  const isNew = term.status === 'new'
  return (
    <span className="relative inline">
      <button
        type="button"
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') setOpen(false)
        }}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onBlur={() => setOpen(false)}
        className={`term-mark rounded-sm px-0.5 ${
          isNew
            ? 'bg-accent-soft font-semibold text-ink underline decoration-accent decoration-2 underline-offset-4'
            : 'italic text-ink underline decoration-muted decoration-dotted underline-offset-4'
        }`}
      >
        {children}
      </button>
      {open && (
        <span
          role="tooltip"
          id={id}
          className="term-pop absolute bottom-full left-0 z-20 mb-1.5 w-64 max-w-[80vw] rounded-md bg-ink px-3 py-2 text-left text-sm font-normal not-italic text-surface shadow-lg"
        >
          <span className="block font-semibold">{term.term}</span>
          <span className="block">{term.definition}</span>
          {term.example && (
            <code className="mt-1 block text-xs opacity-90" translate="no">
              {term.example}
            </code>
          )}
          {!isNew && term.unit_index && (
            <span className="mt-1 block text-xs opacity-90">
              {t('chat.parts.learnedIn', { n: term.unit_index })}
            </span>
          )}
        </span>
      )}
    </span>
  )
}
