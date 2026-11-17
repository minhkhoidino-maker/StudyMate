import { FileText, FileX } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useQuestionSource } from '../../api/hooks/exams'
import { sourceLink } from '../../lib/exams'

const ICON_BUTTON =
  'pressable inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-surface hover:bg-surface-3'

/**
 * Where a question's answer comes from, as one small icon: the file name and page show on hover
 * (and to screen readers); a click opens the viewer at the sentence that carries the answer.
 * A crossed-out icon means the source passage was deleted (EXM-10, EXM-21, LIB-07).
 * `newTab` keeps an attempt in progress open.
 */
export function SourceChip({
  questionId,
  hasSource,
  newTab = false,
}: {
  questionId: number
  hasSource: boolean
  newTab?: boolean
}) {
  const { t } = useTranslation()
  const source = useQuestionSource(questionId, hasSource)
  if (!hasSource || source.isError) {
    const label = t('exams.sourceDeleted')
    return (
      <span title={label} aria-label={label} role="img" className={`${ICON_BUTTON} text-muted`}>
        <FileX size={15} strokeWidth={1.5} aria-hidden />
      </span>
    )
  }
  if (!source.data) return null
  const label = t('exams.sourceOf', {
    file: source.data.file_name,
    page: t('chat.page', { page: source.data.page }),
  })
  return (
    <Link
      to={sourceLink(source.data)}
      target={newTab ? '_blank' : undefined}
      rel={newTab ? 'noreferrer' : undefined}
      title={label}
      aria-label={label}
      className={ICON_BUTTON}
    >
      <FileText size={15} strokeWidth={1.5} aria-hidden />
    </Link>
  )
}
