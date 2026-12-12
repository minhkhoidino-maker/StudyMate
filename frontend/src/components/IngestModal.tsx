import { Plus, Sparkles, Upload, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useMe } from '../api/hooks/auth'
import { api } from '../api/client'
import {
  useBookCards,
  useBookFromCourse,
  useCourses,
  useCreateBook,
  useUpdateBook,
  useUploadToBook,
  type Asset,
} from '../api/hooks/books'
import { useQuery } from '@tanstack/react-query'
import { useShell } from '../app/shellContext'
import { errorText } from '../lib/apiError'
import '../styles/modules/dashboard.css'

type Tab = 'file' | 'course' | 'special'
type Special = 'image' | 'code' | 'sheet' | 'video'
const ACCEPT: Record<Special | 'file', string> = {
  file: '.pdf,.docx,.pptx,.md,.txt',
  image: '.png,.jpg,.jpeg,.webp',
  code: '.py,.js,.ts,.tsx,.java,.c,.cpp,.cs,.go,.rs,.sql,.html,.css',
  sheet: '.xlsx,.csv',
  video: '',
}

/**
 * "Add material & Book" (prototype ingest modal): a file becomes a new Book (cut into assets),
 * new assets in a Book, or is merged into one asset; a pasted course or syllabus becomes a Book;
 * pictures (read by OCR, A03), code, spreadsheets and video links have their own tab.
 */
export function IngestModal({
  onClose,
  courseId,
  shelfLabel,
}: {
  onClose: () => void
  courseId?: number
  shelfLabel?: string
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const me = useMe()
  const courses = useCourses()
  const cards = useBookCards()
  const upload = useUploadToBook()
  const fromCourse = useBookFromCourse()
  const createBook = useCreateBook()
  const updateBook = useUpdateBook()
  const dialogRef = useRef<HTMLDivElement>(null)

  const [tab, setTab] = useState<Tab>('file')
  const [special, setSpecial] = useState<Special>('image')
  const [file, setFile] = useState<File | null>(null)
  const [mode, setMode] = useState<'new_book' | 'into_book' | 'merge_asset'>('new_book')
  const [title, setTitle] = useState('')
  const [deadline, setDeadline] = useState('')
  const [course, setCourse] = useState<number | ''>(courseId ?? '')
  const [schedule, setSchedule] = useState(true)
  const [bookId, setBookId] = useState<number | ''>('')
  const [assetId, setAssetId] = useState<number | ''>('')
  const [markdown, setMarkdown] = useState('')
  const [videoUrl, setVideoUrl] = useState('')
  const aiOff = me.data ? !me.data.ai_enabled : false

  const books = cards.data ?? []
  const assets = useQuery({
    queryKey: ['book', bookId, 'assets'],
    queryFn: () => api<Asset[]>(`/books/${bookId}/assets`),
    enabled: mode === 'merge_asset' && bookId !== '',
  })

  useEffect(() => {
    dialogRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  useEffect(() => {
    if (bookId === '' && books[0]) setBookId(books[0].book.id)
  }, [books, bookId])

  const pending = upload.isPending || fromCourse.isPending || createBook.isPending
  const newBook = tab !== 'file' || mode === 'new_book'
  const busyLabel = useMemo(
    () => (pending ? t('ingest.working') : t('ingest.submit')),
    [pending, t],
  )

  /** Deadline, schedule switch and title are Book settings: set them after the Book exists. */
  async function finishBook(id: number, fallbackName: string) {
    const patch: { id: number; deadline?: string; schedule?: boolean; name?: string } = { id }
    if (deadline) patch.deadline = new Date(`${deadline}T23:59:00`).toISOString()
    if (!schedule) patch.schedule = false
    if (title.trim() && title.trim() !== fallbackName) patch.name = title.trim()
    if (Object.keys(patch).length > 1) await updateBook.mutateAsync(patch)
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    try {
      const courseArg = course === '' ? undefined : course
      if (tab === 'course') {
        const res = await fromCourse.mutateAsync({
          title: title.trim() || t('ingest.untitledCourse'),
          markdown,
          course_id: courseArg ?? null,
        })
        await finishBook(res.book.id, res.book.name)
        toast(t('ingest.madeBook', { name: res.book.name, count: res.assets.length }))
        onClose()
        navigate(`/books/${res.book.id}`)
        return
      }
      if (tab === 'special' && special === 'video') {
        const book = await createBook.mutateAsync({
          name: title.trim() || t('ingest.videoBook'),
          description: '',
          course_id: courseArg ?? null,
          deadline: deadline ? new Date(`${deadline}T23:59:00`).toISOString() : null,
          schedule,
          protected_default: false,
          auto_lecture_schedule: true,
        })
        await api(`/books/${book.id}/assets`, {
          method: 'POST',
          body: {
            title: title.trim() || videoUrl,
            content: { format: 'video', url: videoUrl, file_id: null, duration_s: null },
            schedule,
          },
        })
        toast(t('ingest.madeBook', { name: book.name, count: 1 }))
        onClose()
        navigate(`/books/${book.id}`)
        return
      }
      if (!file) return
      const res = await upload.mutateAsync({
        file,
        mode: tab === 'file' ? mode : 'new_book',
        bookId: mode === 'new_book' || tab !== 'file' ? undefined : Number(bookId),
        assetId: mode === 'merge_asset' ? Number(assetId) : undefined,
        courseId: newBook ? courseArg : undefined,
      })
      if (newBook) await finishBook(res.book.id, res.book.name)
      toast(
        newBook
          ? t('ingest.madeBook', { name: res.book.name, count: res.assets.length })
          : t('ingest.addedAssets', { name: res.book.name, count: res.assets.length }),
      )
      if (res.confidence < 0.6) toast(t('ingest.lowConfidence'))
      onClose()
      navigate(`/books/${res.book.id}`)
    } catch (err) {
      toast(errorText(t, err))
    }
  }

  const canSubmit =
    !pending &&
    (tab === 'course'
      ? markdown.trim().length > 0
      : tab === 'special' && special === 'video'
        ? /^https?:\/\//.test(videoUrl)
        : file !== null && (mode !== 'merge_asset' || assetId !== ''))

  const fileBox = (accept: string, hint: string) => (
    <div className="sm-dropzone">
      <div className="mb-1 text-accent-strong">
        <Upload size={18} aria-hidden />
      </div>
      <div className="mb-1 text-[12.5px] font-bold">{file?.name ?? t('ingest.chooseFile')}</div>
      <div className="mb-2 text-[11px] text-muted">{hint}</div>
      <label className="sm-dash-btn-sm cursor-pointer">
        {t('ingest.browse')}
        <input
          type="file"
          accept={accept}
          className="sm-visually-hidden"
          onChange={(e) => {
            const f = e.target.files?.[0] ?? null
            setFile(f)
            if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
          }}
        />
      </label>
    </div>
  )

  return (
    <div className="sm-modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="sm-ingest-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ingest-title"
        ref={dialogRef}
        tabIndex={-1}
      >
        <div className="sm-ingest-header">
          <div>
            <h2 className="sm-ingest-title" id="ingest-title">
              {t('ingest.title')} <em>{t('ingest.titleEm')}</em>
            </h2>
            <div className="sm-set-sub">{shelfLabel ?? t('ingest.autoPlace')}</div>
          </div>
          <button
            type="button"
            className="sm-dash-icon-btn"
            aria-label={t('common.close')}
            onClick={onClose}
          >
            <X size={14} aria-hidden />
          </button>
        </div>

        <div className="sm-ingest-tabs" role="tablist">
          {(['file', 'course', 'special'] as Tab[]).map((k) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              className={`sm-ingest-tab ${tab === k ? 'is-active' : ''}`}
              onClick={() => {
                setTab(k)
                setFile(null)
              }}
            >
              {t(`ingest.tab.${k}`)}
            </button>
          ))}
        </div>

        <form onSubmit={onSubmit}>
          {tab === 'file' && (
            <>
              {fileBox(ACCEPT.file, '.pdf, .docx, .pptx, .md, .txt')}
              <div className="sm-label">{t('ingest.how')}</div>
              <div className="sm-radio-stack">
                {(['new_book', 'into_book', 'merge_asset'] as const).map((m) => (
                  <label key={m} className={`sm-radio-card ${mode === m ? 'is-selected' : ''}`}>
                    <input
                      type="radio"
                      name="ingest-mode"
                      value={m}
                      checked={mode === m}
                      onChange={() => setMode(m)}
                    />
                    <div>
                      <strong>{t(`ingest.mode.${m}`)}</strong>
                      <div className="sm-set-sub">{t(`ingest.modeHint.${m}`)}</div>
                    </div>
                  </label>
                ))}
              </div>
              {mode !== 'new_book' && (
                <div className="sm-field">
                  <label className="sm-label" htmlFor="ingest-book">
                    {t('ingest.targetBook')}
                  </label>
                  <select
                    id="ingest-book"
                    className="sm-select sm-input"
                    value={bookId}
                    onChange={(e) => setBookId(Number(e.target.value))}
                  >
                    {books.map((c) => (
                      <option key={c.book.id} value={c.book.id}>
                        {c.book.name} ({c.course_code})
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {mode === 'merge_asset' && (
                <div className="sm-field">
                  <label className="sm-label" htmlFor="ingest-asset">
                    {t('ingest.targetAsset')}
                  </label>
                  <select
                    id="ingest-asset"
                    className="sm-select sm-input"
                    value={assetId}
                    onChange={(e) => setAssetId(Number(e.target.value))}
                  >
                    <option value="">{t('ingest.pickAsset')}</option>
                    {(assets.data ?? [])
                      .filter((a) => ['text', 'quiz', 'flashcard', 'links'].includes(a.format))
                      .map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.title}
                        </option>
                      ))}
                  </select>
                </div>
              )}
            </>
          )}

          {tab === 'course' && (
            <>
              <div className="sm-preview-box">
                <strong>
                  <Sparkles size={12} aria-hidden /> {t('ingest.courseTitle')}
                </strong>
                <div className="sm-set-sub">{t('ingest.courseHint')}</div>
              </div>
              <div className="sm-field">
                <label className="sm-label" htmlFor="ingest-md">
                  {t('ingest.courseText')}
                </label>
                <textarea
                  id="ingest-md"
                  className="sm-input"
                  rows={7}
                  value={markdown}
                  onChange={(e) => setMarkdown(e.target.value)}
                  placeholder={t('ingest.coursePlaceholder')}
                />
              </div>
            </>
          )}

          {tab === 'special' && (
            <>
              <div className="sm-seg-pills">
                {(['image', 'code', 'sheet', 'video'] as Special[]).map((s) => (
                  <button
                    key={s}
                    type="button"
                    className={`sm-seg-pill ${special === s ? 'is-active' : ''}`}
                    aria-pressed={special === s}
                    onClick={() => {
                      setSpecial(s)
                      setFile(null)
                    }}
                  >
                    {t(`ingest.special.${s}`)}
                  </button>
                ))}
              </div>
              <div className="sm-preview-box">
                <strong>{t(`ingest.specialTitle.${special}`)}</strong>
                <div className="sm-set-sub">{t(`ingest.specialHint.${special}`)}</div>
              </div>
              {special === 'video' ? (
                <div className="sm-field">
                  <label className="sm-label" htmlFor="ingest-url">
                    {t('ingest.videoUrl')}
                  </label>
                  <input
                    id="ingest-url"
                    className="sm-input"
                    type="url"
                    value={videoUrl}
                    onChange={(e) => setVideoUrl(e.target.value)}
                    placeholder="https://…"
                  />
                </div>
              ) : (
                fileBox(ACCEPT[special], ACCEPT[special].replaceAll(',', ', '))
              )}
            </>
          )}

          {newBook && (
            <>
              <div className="sm-row-2 sm-field">
                <div>
                  <label className="sm-label" htmlFor="ingest-title-input">
                    {t('ingest.bookTitle')}
                  </label>
                  <input
                    id="ingest-title-input"
                    className="sm-input"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </div>
                <div>
                  <label className="sm-label" htmlFor="ingest-deadline">
                    {t('book.deadline')}
                  </label>
                  <input
                    id="ingest-deadline"
                    className="sm-input"
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                  />
                </div>
              </div>
              <div className="sm-field">
                <label className="sm-label" htmlFor="ingest-course">
                  {t('ingest.course')}
                </label>
                <select
                  id="ingest-course"
                  className="sm-select sm-input"
                  value={course}
                  onChange={(e) => setCourse(e.target.value ? Number(e.target.value) : '')}
                >
                  <option value="">{t('ingest.unsorted')}</option>
                  {(courses.data ?? [])
                    .filter((c) => !c.unsorted)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.code} — {c.name}
                      </option>
                    ))}
                </select>
              </div>
              <label className="sm-check-row">
                <input
                  type="checkbox"
                  checked={schedule}
                  onChange={(e) => setSchedule(e.target.checked)}
                />
                <span>{t('ingest.schedule')}</span>
              </label>
            </>
          )}

          {aiOff && tab !== 'special' && <div className="sm-alert-box">{t('ingest.noAiNote')}</div>}

          <div className="mt-2 flex justify-end gap-2">
            <button type="button" className="sm-btn-secondary" onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button type="submit" className="sm-btn-primary" disabled={!canSubmit}>
              <Plus size={12} aria-hidden /> {busyLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
