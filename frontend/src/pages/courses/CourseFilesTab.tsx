import { Eye, MessageCircle, RotateCcw, Search, Trash2, Upload } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { openAskPanel } from '../../app/askPanelBus'
import {
  useDeleteFile,
  useRetryFile,
  useUploadFile,
  type StoredFile,
} from '../../api/hooks/library'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Chip } from '../../components/ui/Form'
import { EmptyState } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { shortDate } from '../../lib/dates'

const ACCEPT_FILES =
  '.pdf,.docx,.pptx,.odp,.txt,.md,.png,.jpg,.jpeg,.webp,.py,.js,.ts,.jsx,.tsx,.java,.c,.h,.cpp,.hpp,.cs,.go,.rs,.kt,.php,.rb,.sql,.sh'

function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  if (bytes >= 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${bytes} B`
}

/** Course files management tab: search, upload linked to course, view inline, ask AI, retry, delete (LIB-01..07). */
export function CourseFilesTab({
  courseId,
  files,
  onOpenFile,
}: {
  courseId: number
  files: StoredFile[]
  onOpenFile: (file: StoredFile) => void
}) {
  const { t, i18n } = useTranslation()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const upload = useUploadFile()
  const retry = useRetryFile()
  const remove = useDeleteFile()

  const [query, setQuery] = useState('')
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<StoredFile | null>(null)

  const sorted = useMemo(
    () =>
      [...files].sort(
        (a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime(),
      ),
    [files],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return sorted
    return sorted.filter(
      (f) =>
        f.name.toLowerCase().includes(q) ||
        f.tags.some((tag) => tag.toLowerCase().includes(q)),
    )
  }, [sorted, query])

  async function handleUploadFiles(fileList: FileList) {
    setUploadError(null)
    for (const file of Array.from(fileList)) {
      try {
        await upload.mutateAsync({ file, courseId })
      } catch (err) {
        setUploadError(errorText(t, err))
        break
      }
    }
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  async function confirmDelete() {
    if (!deleting) return
    await remove.mutateAsync(deleting.id)
    setDeleting(null)
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="relative flex w-full items-center sm:w-64">
          <span className="sr-only">{t('courses.detail.files.searchPlaceholder')}</span>
          <Search size={15} strokeWidth={1.5} className="absolute left-3 text-muted" aria-hidden />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('courses.detail.files.searchPlaceholder')}
            className="h-9 w-full rounded-md bg-surface-2 pl-9 pr-3 text-sm text-ink placeholder:text-muted"
          />
        </label>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            className="h-9 gap-1.5 px-3 text-sm"
            disabled={upload.isPending}
            onClick={() => fileInputRef.current?.click()}
          >
            <Upload size={15} strokeWidth={1.75} aria-hidden />
            <span>
              {upload.isPending
                ? t('courses.detail.files.uploading')
                : t('courses.detail.files.upload')}
            </span>
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={ACCEPT_FILES}
            className="sr-only"
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                void handleUploadFiles(e.target.files)
              }
            }}
          />
        </div>
      </div>

      {uploadError && (
        <p role="alert" className="text-sm text-danger">
          {uploadError}
        </p>
      )}

      {files.length === 0 ? (
        <EmptyState
          title={t('courses.detail.files.empty')}
          body={t('courses.detail.files.emptyBody')}
          action={
            <Button
              type="button"
              disabled={upload.isPending}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={15} strokeWidth={1.75} aria-hidden />
              <span>{t('courses.detail.files.upload')}</span>
            </Button>
          }
        />
      ) : filtered.length === 0 ? (
        <p className="rounded-md bg-surface-2 p-4 text-sm text-muted">
          {t('courses.detail.files.noMatches')}
        </p>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-md bg-surface-2">
          {filtered.map((file) => (
            <li
              key={file.id}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 transition-colors duration-(--dur-fast) hover:bg-surface-3 sm:flex-nowrap"
            >
              <button
                type="button"
                onClick={() => onOpenFile(file)}
                className="flex min-w-0 flex-1 items-center gap-3 text-left"
              >
                <span className="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[11px] font-semibold text-muted">
                  {file.file_type.toUpperCase()}
                </span>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-ink">{file.name}</span>
                    {file.status === 'processing' && (
                      <Chip tone="warn">{t('library.status.processing')}</Chip>
                    )}
                    {file.status === 'failed' && (
                      <Chip tone="danger">{t('library.status.failed')}</Chip>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-x-1.5 text-xs text-muted tabular-nums">
                    {file.page_count ? (
                      <>
                        <span>{t('library.pages', { count: file.page_count })}</span>
                        <span>·</span>
                      </>
                    ) : null}
                    <span>{formatFileSize(file.size_bytes)}</span>
                    <span>·</span>
                    <span>{shortDate(file.uploaded_at, i18n.language)}</span>
                    {file.tags.length > 0 && (
                      <>
                        <span>·</span>
                        <span className="text-ink">{file.tags.join(', ')}</span>
                      </>
                    )}
                  </div>
                </div>
              </button>

              <div className="flex shrink-0 items-center gap-1">
                {file.status === 'failed' && (
                  <button
                    type="button"
                    disabled={retry.isPending}
                    onClick={() => retry.mutate(file.id)}
                    className="pressable inline-flex h-8 items-center gap-1 rounded-md bg-warn-soft px-2.5 text-xs font-medium text-warn hover:opacity-90"
                  >
                    <RotateCcw size={13} strokeWidth={1.75} aria-hidden />
                    <span>{t('common.retry')}</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onOpenFile(file)}
                  className="pressable inline-flex h-8 items-center gap-1 rounded-md px-2 text-xs font-medium text-muted hover:bg-surface hover:text-ink"
                >
                  <Eye size={14} strokeWidth={1.5} aria-hidden />
                  <span>{t('courses.detail.files.view')}</span>
                </button>
                <button
                  type="button"
                  onClick={() => openAskPanel({ fileId: file.id })}
                  aria-label={t('courses.detail.files.askAi')}
                  title={t('courses.detail.files.askAi')}
                  className="pressable inline-flex h-8 items-center gap-1 rounded-md px-2 text-xs font-medium text-accent hover:bg-surface"
                >
                  <MessageCircle size={14} strokeWidth={1.5} aria-hidden />
                  <span className="hidden md:inline">{t('courses.detail.files.askAi')}</span>
                </button>
                <button
                  type="button"
                  aria-label={t('common.delete')}
                  title={t('common.delete')}
                  onClick={() => setDeleting(file)}
                  className="pressable grid size-8 place-items-center rounded-md text-muted hover:bg-danger-soft hover:text-danger"
                >
                  <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {/* Delete confirmation dialog */}
      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('courses.detail.files.deleteConfirmTitle')}
        footer={
          <>
            <Button type="button" variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button type="button" disabled={remove.isPending} onClick={() => void confirmDelete()}>
              {t('common.delete')}
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          {deleting ? t('courses.detail.files.deleteConfirmBody', { name: deleting.name }) : ''}
        </p>
      </Dialog>
    </div>
  )
}
