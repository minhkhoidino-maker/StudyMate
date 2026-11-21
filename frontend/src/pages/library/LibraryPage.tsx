import { FileText, Folder as FolderIcon, FolderPlus, Library, Search, Upload } from 'lucide-react'
import { useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import {
  useCreateFolder,
  useDeleteFolder,
  useDeleteFile,
  useFiles,
  useFolders,
  useRenameFolder,
  useRetryFile,
  useSearch,
  useStorage,
  useUpdateFile,
  useUploadFile,
  type Folder,
  type StoredFile,
} from '../../api/hooks/library'
import { useCourses } from '../../api/hooks/settings'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Field } from '../../components/ui/Field'
import { Chip, Select } from '../../components/ui/Form'
import { EmptyState, ErrorState, Loading } from '../../components/ui/States'
import { shortDate } from '../../lib/dates'
import { searchNotes } from '../../lib/notes'
import { FileViewer } from './FileViewer'

type Scope = { kind: 'all' } | { kind: 'shared' } | { kind: 'folder'; id: number }
const MB = 1024 * 1024

/** Library: folders, upload, search, viewer, quota, shared files (LIB-01..11). */
export default function LibraryPage() {
  const { t, i18n } = useTranslation()
  const [params, setParams] = useSearchParams()
  const [scope, setScope] = useState<Scope>({ kind: 'all' })
  const urlQuery = params.get('q') ?? ''
  const [query, setQuery] = useState(urlQuery)
  // LIB-06: the top-bar search sets ?q= also while the Library is already open, so follow a new
  // ?q= here. Opening a file drops ?q= from the URL; that must not clear the search box.
  const [lastUrlQuery, setLastUrlQuery] = useState(urlQuery)
  if (urlQuery !== lastUrlQuery) {
    setLastUrlQuery(urlQuery)
    if (urlQuery) setQuery(urlQuery)
  }
  const [tag, setTag] = useState<string | null>(null)
  const folders = useFolders()
  const files = useFiles({
    folderId: scope.kind === 'folder' ? scope.id : null,
    shared: scope.kind === 'shared',
    tag,
  })
  const search = useSearch(query, tag)
  const upload = useUploadFile()
  const [uploadErrors, setUploadErrors] = useState<string[]>([])
  const [dragging, setDragging] = useState(false)
  const [editing, setEditing] = useState<StoredFile | null>(null)
  const [deleting, setDeleting] = useState<StoredFile | null>(null)
  const [folderDialog, setFolderDialog] = useState<Folder | 'new' | null>(null)
  const removeFile = useDeleteFile()
  const retry = useRetryFile()
  const openId = params.get('file') ? Number(params.get('file')) : null

  function openFile(id: number, page = 1, passage?: string) {
    const next = new URLSearchParams({ file: String(id), page: String(page) })
    if (passage) next.set('hl', passage.slice(0, 160))
    setParams(next)
  }

  // Chosen files wait here until the student says which course (and folder) they belong to
  const [pending, setPending] = useState<File[] | null>(null)

  function uploadAll(list: FileList | File[]) {
    const chosen = Array.from(list)
    if (chosen.length) setPending(chosen)
  }

  async function sendFiles(chosen: File[], folderId: number | null, courseId: number | null) {
    setPending(null)
    setUploadErrors([])
    for (const file of chosen) {
      try {
        await upload.mutateAsync({ file, folderId, courseId })
      } catch (err) {
        setUploadErrors((prev) => [
          ...prev,
          `${file.name}: ${err instanceof Error ? err.message : ''}`,
        ])
      }
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    if (e.dataTransfer.files.length) void uploadAll(e.dataTransfer.files)
  }

  const allTags = [...new Set((files.data ?? []).flatMap((f) => f.tags))].sort()
  const readOnly = scope.kind === 'shared'

  return (
    <section
      className="flex flex-col gap-6"
      onDragOver={(e) => {
        e.preventDefault()
        if (!readOnly) setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={readOnly ? undefined : onDrop}
    >
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{t('pages.library')}</h1>
        {!readOnly && (
          <label className="pressable inline-flex h-10 cursor-pointer items-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-ink hover:bg-accent-hover">
            <Upload size={16} strokeWidth={1.5} aria-hidden />
            {t('library.upload')}
            <input
              type="file"
              multiple
              accept=".pdf,.docx,.pptx,.txt,.md,.png,.jpg,.jpeg,.webp"
              className="sr-only"
              onChange={(e) => {
                if (e.target.files) void uploadAll(e.target.files)
                e.target.value = ''
              }}
            />
          </label>
        )}
      </header>

      <StorageBar />

      {dragging && (
        <div className="grid h-24 place-items-center rounded-md bg-accent-soft text-accent">
          {t('library.dropHere')}
        </div>
      )}
      {upload.isPending && (
        <div role="status" className="flex flex-col gap-1">
          <p className="text-sm text-muted">{t('library.uploading')}</p>
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-2">
            <div className="h-full w-1/3 animate-[slide_1.2s_linear_infinite] rounded-full bg-accent" />
          </div>
        </div>
      )}
      {uploadErrors.length > 0 && (
        <ul
          role="alert"
          className="flex flex-col gap-1 rounded-md bg-danger-soft p-3 text-sm text-danger"
        >
          {uploadErrors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      <div className="grid gap-6 md:grid-cols-[13rem_1fr]">
        <nav aria-label={t('library.folders')} className="flex flex-col gap-0.5">
          <ScopeButton
            active={scope.kind === 'all'}
            onClick={() => setScope({ kind: 'all' })}
            icon={<FileText size={16} strokeWidth={1.5} aria-hidden />}
          >
            {t('library.allFiles')}
          </ScopeButton>
          <ScopeButton
            active={scope.kind === 'shared'}
            onClick={() => setScope({ kind: 'shared' })}
            icon={<Library size={16} strokeWidth={1.5} aria-hidden />}
          >
            {t('library.shared')}
          </ScopeButton>
          <div className="mt-3 flex items-center justify-between px-2.5">
            <span className="text-sm font-medium text-muted">{t('library.folders')}</span>
            <button
              type="button"
              aria-label={t('library.newFolder')}
              onClick={() => setFolderDialog('new')}
              className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-surface-2"
            >
              <FolderPlus size={16} strokeWidth={1.5} aria-hidden />
            </button>
          </div>
          {folders.data?.map((f) => (
            <div key={f.id} className="group flex items-center">
              <ScopeButton
                active={scope.kind === 'folder' && scope.id === f.id}
                onClick={() => setScope({ kind: 'folder', id: f.id })}
                icon={<FolderIcon size={16} strokeWidth={1.5} aria-hidden />}
              >
                {f.name}
              </ScopeButton>
              <button
                type="button"
                onClick={() => setFolderDialog(f)}
                className="pressable rounded-md px-2 text-xs text-muted opacity-0 hover:bg-surface-2 focus:opacity-100 group-hover:opacity-100"
              >
                {t('library.edit')}
              </button>
            </div>
          ))}
        </nav>

        <div className="flex min-w-0 flex-col gap-4">
          <div className="flex flex-wrap gap-2">
            <label className="relative flex flex-1 items-center">
              <span className="sr-only">{t('library.search')}</span>
              <Search
                size={16}
                strokeWidth={1.5}
                className="absolute left-3 text-muted"
                aria-hidden
              />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('library.searchPlaceholder')}
                className="h-10 w-full rounded-md border border-line bg-surface pl-9 pr-3 placeholder:text-muted"
              />
            </label>
            {allTags.length > 0 && (
              <Select
                label={t('library.tag')}
                value={tag ?? ''}
                onChange={(e) => setTag(e.target.value || null)}
                className="w-40 [&>label]:sr-only"
              >
                <option value="">{t('library.allTags')}</option>
                {allTags.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
              </Select>
            )}
          </div>

          {query.trim().length >= 2 ? (
            <section aria-label={t('library.results')} className="flex flex-col gap-2">
              {search.isLoading && <Loading />}
              {search.data?.length === 0 && searchNotes(query).length === 0 && (
                <p className="text-muted">{t('library.noResults')}</p>
              )}
              {searchNotes(query).map((n) => (
                <button
                  key={`${n.fileId}:${n.page}`}
                  type="button"
                  onClick={() => openFile(n.fileId, n.page)}
                  className="pressable flex flex-col gap-1 rounded-md bg-warn-soft px-4 py-3 text-left"
                >
                  <span className="text-sm font-medium">
                    {t('library.yourNote')} ·{' '}
                    {files.data?.find((f) => f.id === n.fileId)?.name ?? `#${n.fileId}`} ·{' '}
                    {t('chat.page', { page: n.page })}
                  </span>
                  <span className="line-clamp-2 text-sm">{n.text}</span>
                </button>
              ))}
              {search.data?.map((hit) => (
                <button
                  key={hit.chunk_id}
                  type="button"
                  onClick={() => openFile(hit.file_id, hit.page, hit.snippet)}
                  className="pressable flex flex-col gap-1 rounded-md bg-surface-2 px-4 py-3 text-left hover:bg-surface-3"
                >
                  <span className="text-sm font-medium">
                    {hit.file_name} · {t('chat.page', { page: hit.page })}
                    <span className="ml-2 text-muted tabular-nums">
                      {t('library.score', { score: Math.round(hit.score * 100) })}
                    </span>
                  </span>
                  <span className="line-clamp-2 text-sm text-muted">{hit.snippet}</span>
                </button>
              ))}
            </section>
          ) : (
            <>
              {files.isLoading && <Loading />}
              {files.isError && <ErrorState onRetry={() => void files.refetch()} />}
              {files.data?.length === 0 && (
                <EmptyState
                  title={readOnly ? t('library.sharedEmpty') : t('library.emptyTitle')}
                  body={readOnly ? t('library.sharedEmptyBody') : t('library.emptyBody')}
                />
              )}
              <ul className="flex flex-col gap-2">
                {files.data?.map((f) => (
                  <li
                    key={f.id}
                    className="flex flex-wrap items-center gap-3 rounded-md bg-surface-2 px-4 py-3"
                  >
                    <button
                      type="button"
                      onClick={() => openFile(f.id)}
                      disabled={f.status !== 'ready'}
                      className="min-w-0 flex-1 text-left disabled:cursor-default"
                    >
                      <span className="block truncate font-medium">{f.name}</span>
                      <span className="text-sm text-muted tabular-nums">
                        {f.file_type.toUpperCase()} · {(f.size_bytes / MB).toFixed(1)} MB ·{' '}
                        {shortDate(f.uploaded_at, i18n.language)}
                        {f.page_count ? ` · ${t('library.pages', { count: f.page_count })}` : ''}
                        {f.user_id === null && f.source ? ` · ${f.source}, ${f.license}` : ''}
                      </span>
                    </button>
                    {f.tags.map((x) => (
                      <Chip key={x}>{x}</Chip>
                    ))}
                    {f.flagged && <Chip tone="warn">{t('library.flaggedChip')}</Chip>}
                    {f.ocr_confidence != null && (
                      <Chip tone={f.ocr_confidence < 0.6 ? 'warn' : 'neutral'}>
                        {t('library.photoChip', { pct: Math.round(f.ocr_confidence * 100) })}
                      </Chip>
                    )}
                    {f.status === 'processing' && (
                      <Chip tone="accent">{t('library.processing')}</Chip>
                    )}
                    {f.status === 'failed' && (
                      <>
                        <Chip tone="danger">{f.error ?? t('library.failed')}</Chip>
                        <Button variant="ghost" className="h-8" onClick={() => retry.mutate(f.id)}>
                          {t('common.retry')}
                        </Button>
                      </>
                    )}
                    {f.user_id !== null && (
                      <>
                        <Button variant="ghost" className="h-8" onClick={() => setEditing(f)}>
                          {t('library.edit')}
                        </Button>
                        <Button
                          variant="ghost"
                          className="h-8 text-danger"
                          onClick={() => setDeleting(f)}
                        >
                          {t('library.delete')}
                        </Button>
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>

      <Dialog
        open={openId !== null}
        onClose={() => setParams({})}
        title={files.data?.find((f) => f.id === openId)?.name ?? t('library.viewer')}
        wide
      >
        {openId !== null && (
          <FileViewer
            fileId={openId}
            initialPage={Number(params.get('page') ?? 1)}
            passage={params.get('hl')}
          />
        )}
      </Dialog>

      <UploadDialog
        files={pending}
        folders={folders.data ?? []}
        initialFolder={scope.kind === 'folder' ? scope.id : null}
        onCancel={() => setPending(null)}
        onUpload={(folderId, courseId) => pending && void sendFiles(pending, folderId, courseId)}
      />
      <EditFileDialog
        file={editing}
        folders={folders.data ?? []}
        onClose={() => setEditing(null)}
      />
      <FolderDialog
        folder={folderDialog}
        onClose={() => setFolderDialog(null)}
        onDeleted={() => setScope({ kind: 'all' })}
      />
      <Dialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        title={t('library.deleteTitle')}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={async () => {
                if (deleting) await removeFile.mutateAsync(deleting.id)
                setDeleting(null)
              }}
            >
              {t('library.delete')}
            </Button>
          </>
        }
      >
        <p>{t('library.deleteBody', { name: deleting?.name ?? '' })}</p>
      </Dialog>
    </section>
  )
}

function ScopeButton({
  active,
  onClick,
  icon,
  children,
}: {
  active: boolean
  onClick: () => void
  icon: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      aria-current={active ? 'true' : undefined}
      onClick={onClick}
      className={`pressable flex h-8 min-w-0 flex-1 items-center gap-2.5 rounded-md px-2.5 text-left text-sm ${
        active ? 'bg-surface-2 font-medium' : 'text-muted hover:bg-surface-2 hover:text-ink'
      }`}
    >
      {icon}
      <span className="truncate">{children}</span>
    </button>
  )
}

/** Storage used vs quota; warns at 90 %, upload blocked at 100 % by the server (LIB-09). */
function StorageBar() {
  const { t } = useTranslation()
  const { data } = useStorage()
  if (!data) return null
  const ratio = data.used_bytes / data.limit_bytes
  return (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between text-sm">
        <span className="text-muted">{t('library.storage')}</span>
        <span className={`tabular-nums ${ratio >= 0.9 ? 'font-medium text-danger' : 'text-muted'}`}>
          {(data.used_bytes / MB).toFixed(1)} / {Math.round(data.limit_bytes / MB)} MB
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={t('library.storage')}
        aria-valuenow={Math.round(ratio * 100)}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 overflow-hidden rounded-full bg-surface-2"
      >
        <div
          className={`h-full rounded-full ${ratio >= 0.9 ? 'bg-danger' : 'bg-accent'}`}
          style={{ width: `${Math.min(ratio * 100, 100)}%` }}
        />
      </div>
      {ratio >= 0.9 && <p className="text-sm text-danger">{t('library.quotaWarning')}</p>}
    </div>
  )
}

/** Rename, move and tag a file (LIB-04, LIB-07). */
function EditFileDialog({
  file,
  folders,
  onClose,
}: {
  file: StoredFile | null
  folders: Folder[]
  onClose: () => void
}) {
  const { t } = useTranslation()
  const update = useUpdateFile()
  const [name, setName] = useState('')
  const [folderId, setFolderId] = useState<string>('')
  const [tags, setTags] = useState('')
  const [lastId, setLastId] = useState<number | null>(null)
  if (file && file.id !== lastId) {
    setLastId(file.id)
    setName(file.name)
    setFolderId(file.folder_id ? String(file.folder_id) : '')
    setTags(file.tags.join(', '))
  }
  return (
    <Dialog
      open={file !== null}
      onClose={onClose}
      title={t('library.editTitle')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button
            onClick={async () => {
              if (!file) return
              await update.mutateAsync({
                id: file.id,
                body: {
                  name,
                  folder_id: folderId ? Number(folderId) : null,
                  tags: tags
                    .split(',')
                    .map((x) => x.trim())
                    .filter(Boolean),
                },
              })
              onClose()
            }}
          >
            {t('common.save')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <Field
          label={t('library.name')}
          value={name}
          maxLength={255}
          onChange={(e) => setName(e.target.value)}
        />
        <Select
          label={t('library.folder')}
          value={folderId}
          onChange={(e) => setFolderId(e.target.value)}
        >
          <option value="">{t('library.noFolder')}</option>
          {folders.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name}
            </option>
          ))}
        </Select>
        <Field
          label={t('library.tags')}
          hint={t('library.tagsHint')}
          value={tags}
          onChange={(e) => setTags(e.target.value)}
        />
      </div>
    </Dialog>
  )
}

/** Create, rename or delete a folder; deleting asks what to do with its files (LIB-04). */
function FolderDialog({
  folder,
  onClose,
  onDeleted,
}: {
  folder: Folder | 'new' | null
  onClose: () => void
  onDeleted: () => void
}) {
  const { t } = useTranslation()
  const create = useCreateFolder()
  const rename = useRenameFolder()
  const remove = useDeleteFolder()
  const { data: courses = [] } = useCourses()
  const [name, setName] = useState('')
  const [courseId, setCourseId] = useState('')
  const [filesAction, setFilesAction] = useState<'move_to_root' | 'delete'>('move_to_root')
  const [key, setKey] = useState<string | null>(null)
  const current = folder === null ? null : folder === 'new' ? 'new' : String(folder.id)
  if (current !== key) {
    setKey(current)
    setName(folder && folder !== 'new' ? folder.name : '')
    setCourseId(folder && folder !== 'new' && folder.course_id ? String(folder.course_id) : '')
  }
  const body = { name: name.trim(), course_id: courseId ? Number(courseId) : null }
  return (
    <Dialog
      open={folder !== null}
      onClose={onClose}
      title={folder === 'new' ? t('library.newFolder') : t('library.editFolder')}
      footer={
        <Button
          disabled={!name.trim()}
          onClick={async () => {
            if (folder === 'new') await create.mutateAsync(body)
            else if (folder) await rename.mutateAsync({ id: folder.id, body })
            onClose()
          }}
        >
          {t('common.save')}
        </Button>
      }
    >
      <div className="flex flex-col gap-3">
        <Field
          label={t('library.name')}
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
        />
        <Select
          label={t('tasks.course')}
          value={courseId}
          onChange={(e) => setCourseId(e.target.value)}
        >
          <option value="">{t('library.noCourse')}</option>
          {courses.map((c) => (
            <option key={c.id} value={c.id}>
              {c.code} · {c.name}
            </option>
          ))}
        </Select>
        {folder && folder !== 'new' && (
          <div className="flex flex-col gap-2 rounded-md bg-surface-2 p-3">
            <Select
              label={t('library.deleteFolderFiles')}
              value={filesAction}
              onChange={(e) => setFilesAction(e.target.value as 'move_to_root' | 'delete')}
            >
              <option value="move_to_root">{t('library.moveToRoot')}</option>
              <option value="delete">{t('library.deleteFiles')}</option>
            </Select>
            <Button
              variant="secondary"
              className="self-start text-danger"
              onClick={async () => {
                await remove.mutateAsync({ id: folder.id, files: filesAction })
                onDeleted()
                onClose()
              }}
            >
              {t('library.deleteFolder')}
            </Button>
          </div>
        )}
      </div>
    </Dialog>
  )
}

/**
 * Asked once per upload: which course the files belong to, and optionally a folder. The course
 * lets the exam form list a course's files without scrolling the whole library (LIB-01, EXM-01).
 */
function UploadDialog({
  files,
  folders,
  initialFolder,
  onCancel,
  onUpload,
}: {
  files: File[] | null
  folders: Folder[]
  initialFolder: number | null
  onCancel: () => void
  onUpload: (folderId: number | null, courseId: number | null) => void
}) {
  const { t } = useTranslation()
  const { data: courses = [] } = useCourses()
  return (
    <Dialog open={files !== null} onClose={onCancel} title={t('library.uploadTitle')}>
      {files && (
        <UploadForm
          key={files.map((f) => f.name).join('|')}
          files={files}
          folders={folders}
          courses={courses}
          initialFolder={initialFolder}
          onCancel={onCancel}
          onUpload={onUpload}
        />
      )}
    </Dialog>
  )
}

function UploadForm({
  files,
  folders,
  courses,
  initialFolder,
  onCancel,
  onUpload,
}: {
  files: File[]
  folders: Folder[]
  courses: { id: number; code: string; name: string }[]
  initialFolder: number | null
  onCancel: () => void
  onUpload: (folderId: number | null, courseId: number | null) => void
}) {
  const { t } = useTranslation()
  const [courseId, setCourseId] = useState('')
  const [folderId, setFolderId] = useState(initialFolder ? String(initialFolder) : '')
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        onUpload(folderId ? Number(folderId) : null, courseId ? Number(courseId) : null)
      }}
    >
      <ul className="flex max-h-32 flex-col gap-1 overflow-y-auto text-sm">
        {files.map((f) => (
          <li key={f.name} className="flex items-center gap-2">
            <FileText size={14} strokeWidth={1.5} className="shrink-0 text-muted" aria-hidden />
            <span className="truncate">{f.name}</span>
          </li>
        ))}
      </ul>
      <Select
        label={t('library.uploadCourse')}
        hint={t('library.uploadCourseHint')}
        value={courseId}
        onChange={(e) => setCourseId(e.target.value)}
      >
        <option value="">{t('library.noCourse')}</option>
        {courses.map((c) => (
          <option key={c.id} value={c.id}>
            {c.code} · {c.name}
          </option>
        ))}
      </Select>
      <Select
        label={t('library.folder')}
        value={folderId}
        onChange={(e) => setFolderId(e.target.value)}
      >
        <option value="">{t('library.noFolder')}</option>
        {folders.map((f) => (
          <option key={f.id} value={f.id}>
            {f.name}
          </option>
        ))}
      </Select>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button type="submit">{t('library.uploadConfirm', { count: files.length })}</Button>
      </div>
    </form>
  )
}
