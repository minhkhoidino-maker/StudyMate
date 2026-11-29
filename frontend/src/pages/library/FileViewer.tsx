import { ChevronLeft, ChevronRight, Download, MessageCircle, Plus, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import {
  downloadUrl,
  useCheatSheet,
  useFile,
  useMarkFileOpened,
  usePageText,
  useSummary,
  useUpdateCheatSheet,
  type FileCheatSheet,
} from '../../api/hooks/library'
import { MathFormula } from '../../components/MathFormula'
import { Button } from '../../components/ui/Button'
import { Field } from '../../components/ui/Field'
import { Segmented, TextArea } from '../../components/ui/Form'
import { ErrorState, Loading } from '../../components/ui/States'
import { getNote, saveNote } from '../../lib/notes'
import { errorText } from '../../lib/apiError'

const IMAGE_TYPES = ['png', 'jpg', 'jpeg', 'webp']

/** Split text around the highlighted passage, ignoring whitespace differences (CHT-03). */
function highlight(text: string, passage: string | null): [string, string, string] | null {
  if (!passage) return null
  const words = passage.trim().split(/\s+/).slice(0, 12)
  if (words.length < 2) return null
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
  const markOpened = useMarkFileOpened()
  const [page, setPage] = useState(initialPage)
  const [tab, setTab] = useState<'text' | 'original' | 'summary' | 'cheat_sheet'>('text')
  useEffect(() => {
    setPage(initialPage)
  }, [fileId, initialPage])
  const ready = file.data?.status === 'ready'
  useEffect(() => {
    // Every open resets the review reminder, once per file (page turns do not write).
    if (ready) markOpened.mutate(fileId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileId, ready])
  const text = usePageText(file.data?.status === 'ready' ? fileId : null, page)
  const summary = useSummary(fileId, tab === 'summary')
  const cheatSheet = useCheatSheet(fileId, tab === 'cheat_sheet')
  const parts = useMemo(
    () => (text.data && page === initialPage ? highlight(text.data.text, passage) : null),
    [text.data, page, initialPage, passage],
  )
  const markRef = useRef<HTMLElement>(null)
  useEffect(() => {
    if (parts && tab === 'text') {
      markRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [parts, tab])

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
          src={downloadUrl(f.id, true)}
          alt={f.name}
          className="max-h-[70vh] w-full rounded-md bg-surface-2 object-contain"
        />
      )}
      {tab === 'original' && !isImage && (
        <iframe
          key={`${f.id}:${page}`}
          title={f.name}
          src={`${downloadUrl(f.id, true)}#page=${page}`}
          className="h-[70vh] w-full rounded-md bg-surface-2"
        />
      )}
      {tab !== 'summary' && tab !== 'cheat_sheet' && (
        <PageNoteEditor key={`${fileId}:${page}`} fileId={fileId} page={page} />
      )}
      {tab === 'text' &&
        (f.status !== 'ready' ? (
          // the text is read in the background; until then there is nothing to show here
          <p className="rounded-md bg-surface-2 p-5 text-muted" aria-live="polite">
            {f.status === 'failed'
              ? `${t('library.failed')}${f.error ? `: ${f.error}` : ''}`
              : t('library.textNotReady')}
          </p>
        ) : text.isLoading ? (
          <Loading />
        ) : text.isError ? (
          <ErrorState message={errorText(t, text.error)} />
        ) : (
          <article className="max-h-[65vh] overflow-y-auto whitespace-pre-wrap rounded-md bg-surface-2 p-5 leading-relaxed">
            {parts ? (
              <>
                {parts[0]}
                <mark ref={markRef} className="rounded-sm bg-warn-soft px-0.5 text-ink">
                  {parts[1]}
                </mark>
                {parts[2]}
              </>
            ) : (
              text.data?.text ||
              (f.file_type === 'pdf' || isImage ? (
                // slide decks and scans often have pages with no text layer (LIB-07)
                <span className="flex flex-wrap items-center gap-2 text-muted">
                  {t('library.emptyPageOriginal')}
                  <button
                    type="button"
                    onClick={() => setTab('original')}
                    className="pressable rounded-full bg-surface-3 px-3 py-1 text-sm text-ink hover:bg-surface"
                  >
                    {t('library.original')}
                  </button>
                </span>
              ) : (
                <span className="text-muted">{t('library.emptyPage')}</span>
              ))
            )}
          </article>
        ))}
      {tab === 'summary' &&
        (summary.isLoading ? (
          <Loading />
        ) : summary.isError ? (
          <ErrorState
            message={errorText(t, summary.error)}
            onRetry={() => void summary.refetch()}
          />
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
          <ErrorState
            message={errorText(t, cheatSheet.error)}
            onRetry={() => void cheatSheet.refetch()}
          />
        ) : (
          cheatSheet.data && (
            <CheatSheetPanel
              fileId={fileId}
              data={cheatSheet.data}
              currentPage={page}
              pageCount={pages}
              onJumpToPage={(targetPage) => {
                setPage(targetPage)
                setTab('text')
              }}
            />
          )
        ))}
    </div>
  )
}

/** View, manually add, and remove formulas and definitions in the file's cheat sheet. */
function CheatSheetPanel({
  fileId,
  data,
  currentPage,
  pageCount,
  onJumpToPage,
}: {
  fileId: number
  data: FileCheatSheet
  currentPage: number
  pageCount: number
  onJumpToPage: (page: number) => void
}) {
  const { t } = useTranslation()
  const update = useUpdateCheatSheet()
  const [adding, setAdding] = useState<'formula' | 'term' | null>(null)
  const [formulaName, setFormulaName] = useState('')
  const [formulaLatex, setFormulaLatex] = useState('')
  const [formulaDesc, setFormulaDesc] = useState('')
  const [formulaPage, setFormulaPage] = useState(currentPage)
  const [termName, setTermName] = useState('')
  const [termDef, setTermDef] = useState('')
  const [termPage, setTermPage] = useState(currentPage)

  const formulas = data.formulas ?? []
  const terms = data.terms ?? []

  function openFormulaForm() {
    setFormulaName('')
    setFormulaLatex('')
    setFormulaDesc('')
    setFormulaPage(currentPage)
    setAdding('formula')
  }

  function openTermForm() {
    setTermName('')
    setTermDef('')
    setTermPage(currentPage)
    setAdding('term')
  }

  async function submitFormula(e: FormEvent) {
    e.preventDefault()
    const name = formulaName.trim()
    const latex = formulaLatex.trim()
    if (!name || !latex) return
    const safePage = Math.max(1, Math.min(pageCount, Number(formulaPage) || 1))
    await update.mutateAsync({
      fileId,
      body: {
        formulas: [...formulas, { name, latex, description: formulaDesc.trim(), page: safePage }],
      },
    })
    setAdding(null)
  }

  async function submitTerm(e: FormEvent) {
    e.preventDefault()
    const term = termName.trim()
    const definition = termDef.trim()
    if (!term || !definition) return
    const safePage = Math.max(1, Math.min(pageCount, Number(termPage) || 1))
    await update.mutateAsync({
      fileId,
      body: {
        terms: [...terms, { term, definition, page: safePage }],
      },
    })
    setAdding(null)
  }

  function deleteFormula(index: number) {
    update.mutate({
      fileId,
      body: { formulas: formulas.filter((_, idx) => idx !== index) },
    })
  }

  function deleteTerm(index: number) {
    update.mutate({
      fileId,
      body: { terms: terms.filter((_, idx) => idx !== index) },
    })
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="secondary"
          className="h-8 px-3 text-xs"
          onClick={openFormulaForm}
        >
          <Plus size={14} strokeWidth={1.5} aria-hidden />
          {t('library.addFormula')}
        </Button>
        <Button
          type="button"
          variant="secondary"
          className="h-8 px-3 text-xs"
          onClick={openTermForm}
        >
          <Plus size={14} strokeWidth={1.5} aria-hidden />
          {t('library.addTerm')}
        </Button>
      </div>

      {update.isError && (
        <p role="alert" className="rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">
          {update.error instanceof Error ? errorText(t, update.error) : t('common.error')}
        </p>
      )}

      {adding === 'formula' && (
        <form
          onSubmit={(e) => void submitFormula(e)}
          className="flex flex-col gap-3 rounded-md bg-surface-2 p-4"
        >
          <Field
            label={t('library.formulaName')}
            placeholder={t('library.formulaNamePlaceholder')}
            value={formulaName}
            maxLength={120}
            required
            onChange={(e) => setFormulaName(e.target.value)}
          />
          <Field
            label={t('library.formulaLatex')}
            placeholder={t('library.formulaLatexPlaceholder')}
            value={formulaLatex}
            maxLength={500}
            required
            onChange={(e) => setFormulaLatex(e.target.value)}
          />
          {formulaLatex.trim() && (
            <div className="rounded-md bg-surface p-3">
              <span className="block text-xs text-muted">{t('library.formulaPreview')}</span>
              <MathFormula latex={formulaLatex} className="mt-1" />
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_7rem]">
            <Field
              label={t('library.formulaDescription')}
              placeholder={t('library.formulaDescriptionPlaceholder')}
              value={formulaDesc}
              maxLength={300}
              onChange={(e) => setFormulaDesc(e.target.value)}
            />
            <Field
              label={t('library.pageNumber')}
              type="number"
              min={1}
              max={pageCount}
              value={formulaPage}
              onChange={(e) => setFormulaPage(Number(e.target.value))}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setAdding(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              type="submit"
              disabled={!formulaName.trim() || !formulaLatex.trim() || update.isPending}
            >
              {t('common.save')}
            </Button>
          </div>
        </form>
      )}

      {adding === 'term' && (
        <form
          onSubmit={(e) => void submitTerm(e)}
          className="flex flex-col gap-3 rounded-md bg-surface-2 p-4"
        >
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_7rem]">
            <Field
              label={t('library.termName')}
              placeholder={t('library.termNamePlaceholder')}
              value={termName}
              maxLength={120}
              required
              onChange={(e) => setTermName(e.target.value)}
            />
            <Field
              label={t('library.pageNumber')}
              type="number"
              min={1}
              max={pageCount}
              value={termPage}
              onChange={(e) => setTermPage(Number(e.target.value))}
            />
          </div>
          <TextArea
            label={t('library.termDefinition')}
            placeholder={t('library.termDefinitionPlaceholder')}
            value={termDef}
            maxLength={1000}
            required
            onChange={(e) => setTermDef(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setAdding(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              type="submit"
              disabled={!termName.trim() || !termDef.trim() || update.isPending}
            >
              {t('common.save')}
            </Button>
          </div>
        </form>
      )}

      {formulas.length === 0 && terms.length === 0 && adding === null ? (
        <p className="rounded-md bg-surface-2 p-4 text-sm text-muted">
          {t('library.cheatSheetEmpty')}
        </p>
      ) : (
        <>
          {formulas.length > 0 && (
            <section className="flex flex-col gap-2">
              <h3 className="text-sm font-semibold">{t('library.formulas')}</h3>
              <div className="grid gap-3">
                {formulas.map((item, i) => (
                  <div key={i} className="rounded-md bg-surface-2 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{item.name}</span>
                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          variant="ghost"
                          className="h-7 px-2 text-xs"
                          onClick={() => onJumpToPage(item.page)}
                        >
                          {t('chat.page', { page: item.page })}
                        </Button>
                        <button
                          type="button"
                          aria-label={t('library.deleteFormula')}
                          disabled={update.isPending}
                          onClick={() => deleteFormula(i)}
                          className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40"
                        >
                          <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                        </button>
                      </div>
                    </div>
                    <MathFormula latex={item.latex} className="my-2" />
                    {item.description && <p className="text-sm text-muted">{item.description}</p>}
                  </div>
                ))}
              </div>
            </section>
          )}
          {terms.length > 0 && (
            <section className="flex flex-col gap-2">
              <h3 className="text-sm font-semibold">{t('library.terms')}</h3>
              <div className="grid gap-2">
                {terms.map((item, i) => (
                  <div key={i} className="rounded-md bg-surface-2 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{item.term}</span>
                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          variant="ghost"
                          className="h-7 px-2 text-xs"
                          onClick={() => onJumpToPage(item.page)}
                        >
                          {t('chat.page', { page: item.page })}
                        </Button>
                        <button
                          type="button"
                          aria-label={t('library.deleteTerm')}
                          disabled={update.isPending}
                          onClick={() => deleteTerm(i)}
                          className="pressable grid size-7 place-items-center rounded-md text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-40"
                        >
                          <Trash2 size={14} strokeWidth={1.5} aria-hidden />
                        </button>
                      </div>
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
