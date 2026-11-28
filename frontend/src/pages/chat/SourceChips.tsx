import { FileText } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { groupSources, sourceHref, type SourceRef } from '../../lib/chat'

/** File sources under an answer, labelled: "From your files", then one chip per file with its
 *  name and the cited pages ("p. 2, 3" / "tr. 2, 3"); each page opens the Library there
 *  (CHT-01, CHT-03). */
export function SourceChips({ sources }: { sources: SourceRef[] }) {
  const { t } = useTranslation()
  if (sources.length === 0) return null
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-xs text-muted">{t('chat.sourcesLabel')}</p>
      <ul aria-label={t('chat.sources')} className="flex flex-wrap gap-2">
        {groupSources(sources).map((group) => (
          <li
            key={group.fileId}
            className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 py-0.5 pr-1.5 pl-2.5 text-sm"
          >
            <FileText size={14} strokeWidth={1.5} aria-hidden className="shrink-0 text-muted" />
            <span className="max-w-[14rem] truncate" title={group.fileName} translate="no">
              {group.fileName}
            </span>
            <span className="shrink-0 text-muted">{t('chat.sourcePagesShort')}</span>
            <span className="flex shrink-0 items-center">
              {group.pages.map((source, i) => (
                <span key={source.page} className="inline-flex items-center">
                  <Link
                    to={sourceHref(source)}
                    aria-label={t('chat.sourcePage', { file: group.fileName, page: source.page })}
                    className="pressable rounded-full px-1 py-0.5 text-center tabular-nums hover:bg-surface-3"
                  >
                    {source.page}
                  </Link>
                  {i < group.pages.length - 1 && <span aria-hidden>,</span>}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
