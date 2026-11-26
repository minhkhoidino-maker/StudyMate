import { FileText } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { groupSources, sourceHref, type SourceRef } from '../../lib/chat'

/** File sources under an answer: one compact chip per file with its cited pages; the file name
 *  shows on hover or keyboard focus, and each page opens the Library there (CHT-01, CHT-03). */
export function SourceChips({ sources }: { sources: SourceRef[] }) {
  const { t } = useTranslation()
  if (sources.length === 0) return null
  return (
    <ul aria-label={t('chat.sources')} className="flex flex-wrap gap-2">
      {groupSources(sources).map((group) => (
        <li
          key={group.fileId}
          className="group/src relative inline-flex max-w-full items-center gap-0.5 rounded-full bg-surface-2 py-0.5 pr-1 pl-2.5 text-sm"
        >
          <FileText size={14} strokeWidth={1.5} aria-hidden className="mr-1 shrink-0 text-muted" />
          {group.pages.map((source) => (
            <Link
              key={source.page}
              to={sourceHref(source)}
              aria-label={t('chat.sourcePage', { file: group.fileName, page: source.page })}
              className="pressable min-w-7 rounded-full px-1.5 py-0.5 text-center tabular-nums hover:bg-surface-3"
            >
              {source.page}
            </Link>
          ))}
          <span
            aria-hidden
            translate="no"
            className="pointer-events-none absolute bottom-full left-0 z-10 mb-1.5 hidden max-w-[min(20rem,80vw)] truncate rounded-md bg-ink px-2 py-1 text-xs text-surface shadow-lg group-focus-within/src:block group-hover/src:block"
          >
            {group.fileName}
          </span>
        </li>
      ))}
    </ul>
  )
}
