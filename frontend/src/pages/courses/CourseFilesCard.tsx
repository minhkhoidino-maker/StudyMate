import { Upload } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { type StoredFile } from '../../api/hooks/library'
import { Chip } from '../../components/ui/Form'

/** Compact overview card listing up to 4 recent files for a course (LIB-02). */
export function CourseFilesCard({
  files,
  onViewAll,
  onOpenFile,
  onUploadClick,
}: {
  files: StoredFile[]
  onViewAll: () => void
  onOpenFile: (file: StoredFile) => void
  onUploadClick: () => void
}) {
  const { t } = useTranslation()

  const recent = useMemo(
    () =>
      [...files]
        .sort((a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime())
        .slice(0, 4),
    [files],
  )

  return (
    <section className="flex flex-col gap-3 rounded-md bg-surface-2 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-ink">{t('courses.detail.sections.filesTitle')}</h2>
        <button
          type="button"
          onClick={onViewAll}
          className="pressable rounded-md px-1.5 py-0.5 text-xs font-medium text-accent hover:bg-surface-3"
        >
          {t('courses.detail.files.viewAll', { count: files.length })}
        </button>
      </div>

      {recent.length === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 py-1 text-sm text-muted">
          <span>{t('courses.detail.files.empty')}</span>
          <button
            type="button"
            onClick={onUploadClick}
            className="pressable inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-accent hover:bg-surface-3"
          >
            <Upload size={13} strokeWidth={1.75} aria-hidden />
            <span>{t('courses.detail.files.upload')}</span>
          </button>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {recent.map((file) => (
            <li key={file.id}>
              <button
                type="button"
                onClick={() => onOpenFile(file)}
                className="flex w-full items-center justify-between gap-3 py-2 text-left transition-colors duration-(--dur-fast) hover:text-accent first:pt-0 last:pb-0"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="shrink-0 rounded bg-surface-3 px-1.5 py-0.5 text-[11px] font-semibold text-muted">
                    {file.file_type.toUpperCase()}
                  </span>
                  <span className="truncate text-sm font-medium text-ink">{file.name}</span>
                </div>
                <div className="flex shrink-0 items-center gap-2 text-xs text-muted tabular-nums">
                  {file.status === 'processing' && (
                    <Chip tone="warn">{t('library.status.processing')}</Chip>
                  )}
                  {file.status === 'failed' && (
                    <Chip tone="danger">{t('library.status.failed')}</Chip>
                  )}
                  {file.page_count ? (
                    <span>{t('library.pages', { count: file.page_count })}</span>
                  ) : null}
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
