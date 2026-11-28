import { FileText } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { Model } from '../../../api/client'
import { useFiles } from '../../../api/hooks/library'

type TermBlockPart = Model<'TermBlockPart'>

/** The step's terms before the explanation (message-parts.md 2.2): new terms first, then the
 *  ones to recall. Rows enter one after another (40 ms stagger, CSS; a fade only under reduced
 *  motion). The page chip opens the file at that page. */
export function TermBlock({ part }: { part: TermBlockPart }) {
  const { t } = useTranslation()
  // TermView carries the file's name, not its id (schema v1.17), so the chip finds the file in
  // the student's library by name; without a match it shows the page as plain text
  const files = useFiles({})
  const fileId = (name: string) => (files.data ?? []).find((f) => f.name === name)?.id
  if (part.terms.length === 0) return null
  const ordered = [...part.terms].sort(
    (a, b) => Number(a.status !== 'new') - Number(b.status !== 'new'),
  )
  return (
    <section aria-label={t('chat.parts.terms')} className="rounded-md bg-surface-2 p-3">
      <h3 className="mb-2 text-sm font-semibold">{t('chat.parts.terms')}</h3>
      <dl className="flex flex-col gap-2">
        {ordered.map((term, i) => (
          <div
            key={term.term_id}
            className="part-stagger flex flex-col gap-0.5"
            style={{ ['--i' as string]: Math.min(i, 5) }}
          >
            <dt className="flex flex-wrap items-center gap-2">
              <span
                className={
                  term.status === 'new'
                    ? 'font-semibold underline decoration-accent decoration-2 underline-offset-4'
                    : 'italic underline decoration-muted decoration-dotted underline-offset-4'
                }
              >
                {term.term}
              </span>
              <span className="rounded-full bg-surface px-2 py-0.5 text-xs text-muted">
                {term.status === 'new' ? t('chat.parts.newTerm') : t('chat.parts.recallTerm')}
              </span>
              {term.page != null &&
                (fileId(term.file_name) ? (
                  <Link
                    to={`/library?file=${fileId(term.file_name)}&page=${term.page}`}
                    className="pressable inline-flex items-center gap-1 rounded-full bg-surface px-2 py-0.5 text-xs hover:bg-surface-3"
                    aria-label={t('chat.parts.openPage', { file: term.file_name, page: term.page })}
                  >
                    <FileText size={12} strokeWidth={1.75} aria-hidden />
                    {t('chat.parts.page', { page: term.page })}
                  </Link>
                ) : (
                  <span className="text-xs text-muted">
                    {t('chat.parts.page', { page: term.page })}
                  </span>
                ))}
            </dt>
            <dd className="text-sm">
              {term.definition}
              {term.example && (
                <code className="ml-2 rounded-sm bg-surface px-1 text-xs" translate="no">
                  {term.example}
                </code>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
