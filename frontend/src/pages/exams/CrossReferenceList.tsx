import { BookOpen } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useQuestionReferences } from '../../api/hooks/exams'
import { sourceLink } from '../../lib/exams'

/**
 * Smart cross-references shown under a wrong or partial answer: links directly to the matching
 * lecture pages in the Library and highlights the theory sentence (EXM-21, LIB-06).
 */
export function CrossReferenceList({
  questionId,
  newTab = false,
}: {
  questionId: number
  newTab?: boolean
}) {
  const { t } = useTranslation()
  const refs = useQuestionReferences(questionId, true)

  if (refs.isLoading) {
    return <p className="text-xs text-muted">{t('exams.reviewLoading')}</p>
  }
  if (refs.isError || !refs.data || refs.data.length === 0) {
    return null
  }

  return (
    <div className="flex flex-col gap-2 rounded-md border border-line bg-surface p-3 text-sm">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-muted">
        <BookOpen size={14} strokeWidth={1.75} aria-hidden />
        {t('exams.reviewTheoryTitle')}
      </p>
      <ul className="flex flex-col gap-1.5">
        {refs.data.map((ref) => {
          const label = t('exams.reviewRef', { page: ref.page, file: ref.file_name })
          return (
            <li key={`${ref.file_id}:${ref.page}`}>
              <Link
                to={sourceLink(ref)}
                target={newTab ? '_blank' : undefined}
                rel={newTab ? 'noreferrer' : undefined}
                className="pressable group flex flex-col gap-0.5 rounded-md px-2.5 py-1.5 transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
              >
                <span className="font-medium text-accent underline-offset-4 group-hover:underline">
                  {label}
                </span>
                {ref.snippet && (
                  <span className="line-clamp-2 text-xs text-muted">{ref.snippet}</span>
                )}
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
