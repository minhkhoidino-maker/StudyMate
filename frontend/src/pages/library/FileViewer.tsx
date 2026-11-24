import { ChevronLeft, ChevronRight, Download, MessageCircle } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { downloadUrl, useCheatSheet, useFile, usePageText, useSummary } from '../../api/hooks/library'
import { MathFormula } from '../../components/MathFormula'
import { Button } from '../../components/ui/Button'
import { Segmented } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { getNote, saveNote } from '../../lib/notes'

const IMAGE_TYPES = ['png', 'jpg', 'jpeg', 'webp']

/** Split text around the highlighted passage, ignoring whitespace differences (CHT-03). */
function highlight(text: string, passage: string | null): [string, string, string] | null {
  if (!passage) return null
  const words = passage.trim().split(/\s+/).slice(0, 12)
  if (words.length < 3) return null
  const pattern = new RegExp(
    words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+'),
    'i',
  )
  const m = pattern.exec(text)
  if (!m) return null
  const end = Math.min(text.length, m.index + Math.max(passage.length, m[0].length))
  return [text.slice(0, m.index), text.slice(m.index, end), text.slice(end)]
}

/** Built-in viewer: jump to page, highlight the cited passage, summary (LIB-05, LIB-08, CHT-03). */
export function FileViewer({
  fileId,
  initialPage,
  passage,
}: {
  fileId: number
  initialPage: number
  passage: string | null
}) {
  const { t } = useTranslation()
  const file = useFile(fileId)
  const [page, setPage] = useState(initialPage)
  const [tab, setTab] = useState<'text' | 'original' | 'summary' | 'cheat_sheet'>('text')
  useEffect(() => {
    setPage(initialPage)
  }, [fileId, initialPage])
  const text = usePageText(file.data?.status === 'ready' ? fileId : null, page)
  const summary = useSummary(fileId, tab === 'summary')
  const cheatSheet = useCheatSheet(fileId, tab === 'cheat_sheet')
  const parts = useMemo(
    () => (text.data && page === initialPage ? highlight(text.data.text, passage) : null),
    [text.data, page, initialPage, passage],
  )

  if (file.isLoading) return <Loading />
  if (file.isError) return <ErrorState message={t('library.sourceGone')} />
  const f = file.data!
  const pages = text.data?.page_count ?? f.page_count ?? 1
  const isImage = IMAGE_TYPES.includes(f.file_type)

  return (
    <div className="flex flex-col gap-4">
      {f.flagged && (
        <p role="alert" className="rounded-md bg-warn-soft px-4 py-2 text-sm text-warn">
          {t('library.flagged')}
        </p>
      )}
      {f.ocr_confidence != null && (
        <p
          role={f.ocr_confidence < 0.6 ? 'alert' : undefined}
          className={`rounded-md px-4 py-2 text-sm ${
            f.ocr_confidence < 0.6 ? 'bg-warn-soft text-warn' : 'bg-surface-2 text-muted'
          }`}
        >
          {f.ocr_confidence < 0.6
            ? t('library.ocrLow', { pct: Math.round(f.ocr_confidence * 100) })
            : t('library.ocrInfo', { pct: Math.round(f.ocr_confidence * 100) })}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Segmented
          label={t('library.viewMode')}
          value={tab}
          onChange={setTab}
          options={[
            { value: 'text', label: t('library.pageText') },
            ...(f.file_type === 'pdf' || isImage
              ? [{ value: 'original' as const, label: t('library.original') }]
              : []),
            { value: 'summary', label: t('library.summary') },
            { value: 'cheat_sheet', label: t('library.cheatSheet') },
          ]}
        />
        <a
          href={downloadUrl(f.id)}
          className="pressable inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-sm text-muted hover:bg-surface-2"
        >
          <Download size={16} strokeWidth={1.5} aria-hidden />
          {t('library.download')}
        </a>
        <Link
          to={`/chat?file=${f.id}`}
          className="pressable inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-sm text-accent hover:bg-surface-2"
        >
          <MessageCircle size={16} strokeWidth={1.5} aria-hidden />
          {t('library.askFile')}
        </Link>
      </div>

      {tab !== 'summary' && tab !== 'cheat_sheet' && (
        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label={t('library.prevPage')}
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="pressable grid size-8 place-items-center rounded-md hover:bg-surface-2 disabled:opacity-40"
          >
            <ChevronLeft size={16} strokeWidth={1.5} aria-hidden />
          </button>
          <span className="text-sm tabular-nums" aria-live="polite">
            {t('library.pageOf', { page, pages })}
          </span>
          <button
            type="button"
            aria-label={t('library.nextPage')}
            disabled={page >= pages}
            onClick={() => setPage((p) => p + 1)}
            className="pressable grid size-8 place-items-center rounded-md hover:bg-surface-2 disabled:opacity-40"
          >
            <ChevronRight size={16} strokeWidth={1.5} aria-hidden />
          </button>
        </div>
      )}

      {tab === 'original' && isImage && (
        <img
          src={downloadUrl(f.id)}
          alt={f.name}
          className="max-h-[70vh] w-full rounded-md bg-surface-2 object-contain"
        />
      )}
      {tab === 'original' && !isImage && (
        <iframe
          title={f.name}
          src={`${downloadUrl(f.id)}#page=${page}`}
          className="h-[70vh] w-full rounded-md bg-surface-2"
        />
      )}
      {tab !== 'summary' && tab !== 'cheat_sheet' && (
        <PageNoteEditor key={`${fileId}:${page}`} fileId={fileId} page={page} />
      )}
      {tab === 'text' &&
        (text.isLoading ? (
          <Loading />
        ) : text.isError ? (
          <ErrorState message={text.error.message} />
        ) : (
          <article className="max-h-[65vh] overflow-y-auto whitespace-pre-wrap rounded-md bg-surface-2 p-5 leading-relaxed">
            {parts ? (
              <>
                {parts[0]}
                <mark className="rounded-sm bg-warn-soft px-0.5 text-ink">{parts[1]}</mark>
                {parts[2]}
              </>
            ) : (
              text.data?.text || <span className="text-muted">{t('library.emptyPage')}</span>
            )}
          </article>
        ))}
      {tab === 'summary' &&
        (summary.isLoading ? (
          <Loading />
        ) : summary.isError ? (
          <ErrorState message={summary.error.message} onRetry={() => void summary.refetch()} />
        ) : (
          summary.data && (
            <div className="flex flex-col gap-4">
              <ul className="flex flex-col gap-2">
                {summary.data.bullets.map((b, i) => (
                  <li key={i} className="flex gap-3">
                    <span className="flex-1">{b.text}</span>
                    <Button
                      variant="ghost"
                      className="h-7 px-2 text-xs"
                      onClick={() => {
                        setPage(b.page)
                        setTab('text')
                      }}
                    >
                      {t('chat.page', { page: b.page })}
                    </Button>
                  </li>
                ))}
              </ul>
              <div className="flex flex-wrap gap-2">
                {summary.data.key_terms.map((k, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => {
                      setPage(k.page)
                      setTab('text')
                    }}
                    className="pressable rounded-full bg-surface-2 px-3 py-1 text-sm hover:bg-surface-3"
                  >
                    {k.text} · {t('chat.page', { page: k.page })}
                  </button>
                ))}
              </div>
            </div>
          )
        ))}
      {tab === 'cheat_sheet' &&
        (cheatSheet.isLoading ? (
          <Loading />
        ) : cheatSheet.isError ? (
          <ErrorState message={cheatSheet.error.message} onRetry={() => void cheatSheet.refetch()} />
        ) : (
          cheatSheet.data && (
            <div className="flex flex-col gap-5">
              {(cheatSheet.data.formulas?.length ?? 0) === 0 &&
              (cheatSheet.data.terms?.length ?? 0) === 0 ? (
                <p className="rounded-md bg-surface-2 p-4 text-sm text-muted">
                  {t('library.cheatSheetEmpty')}
                </p>
              ) : (
                <>
                  {(cheatSheet.data.formulas?.length ?? 0) > 0 && (
                    <section className="flex flex-col gap-2">
                      <h3 className="text-sm font-semibold">{t('library.formulas')}</h3>
                      <div className="grid gap-3">
                        {cheatSheet.data.formulas!.map((item, i) => (
                          <div key={i} className="rounded-md bg-surface-2 p-4">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium">{item.name}</span>
                              <Button
                                variant="ghost"
                                className="h-7 px-2 text-xs"
                                onClick={() => {
                                  setPage(item.page)
                                  setTab('text')
                                }}
                              >
                                {t('chat.page', { page: item.page })}
                              </Button>
                            </div>
                            <MathFormula latex={item.latex} className="my-2" />
                            {item.description && (
                              <p className="text-sm text-muted">{item.description}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    </section>
                  )}
                  {(cheatSheet.data.terms?.length ?? 0) > 0 && (
                    <section className="flex flex-col gap-2">
                      <h3 className="text-sm font-semibold">{t('library.terms')}</h3>
                      <div className="grid gap-2">
                        {cheatSheet.data.terms!.map((item, i) => (
                          <div key={i} className="rounded-md bg-surface-2 p-3">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium">{item.term}</span>
                              <Button
                                variant="ghost"
                                className="h-7 px-2 text-xs"
                                onClick={() => {
                                  setPage(item.page)
                                  setTab('text')
                                }}
                              >
                                {t('chat.page', { page: item.page })}
                              </Button>
                            </div>
                            <p className="mt-1 text-sm text-muted">{item.definition}</p>
                          </div>
                        ))}
                      </div>
                    </section>
                  )}
                </>
              )}
            </div>
          )
        ))}
    </div>
  )
}

/** Private note for one page, saved on this device (LIB-12). */
function PageNoteEditor({ fileId, page }: { fileId: number; page: number }) {
  const { t } = useTranslation()
  const [text, setText] = useState(() => getNote(fileId, page))
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">{t('library.note')}</span>
      <textarea
        value={text}
        rows={2}
        maxLength={2000}
        placeholder={t('library.notePlaceholder')}
        onChange={(e) => {
          setText(e.target.value)
          saveNote(fileId, page, e.target.value)
        }}
        className="rounded-md border border-line bg-surface px-3 py-2 text-sm placeholder:text-muted"
      />
    </label>
  )
}
