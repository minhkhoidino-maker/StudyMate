import {
  CalendarDays,
  Check,
  Copy,
  Eye,
  EyeOff,
  History,
  Lock,
  Plus,
  RotateCcw,
  ScanText,
  Sparkles,
  Trash2,
  Unlock,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'

import type { Model } from '../../api/client'
import {
  useAcceptNote,
  useAsset,
  useCopyAsset,
  useGradeComparison,
  useReadImage,
  useRestoreVersion,
  useUpdateAsset,
  useVersions,
  type Asset,
} from '../../api/hooks/assets'
import { useMe } from '../../api/hooks/auth'
import { useBookCards } from '../../api/hooks/books'
import { useShell } from '../../app/shellContext'
import { Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { FORMATS } from './formats'
import type { Live } from './useLive'
import { useTextMerge } from './useTextMerge'

type Content = Asset['content']

/**
 * The asset studio (Q4 "inside an asset"): the format's own editor on the left, the column where
 * AI writes on the right edge. Hard/Long ratings feed the rating blend (A10); saving re-measures
 * the asset (A01, A21) and keeps a version (30 days). A soft lock keeps co-editors apart (WP18).
 */
export function AssetStudio({
  bookId,
  assetId,
  canEdit,
  shared,
  live,
  onClose,
}: {
  bookId: number
  assetId: number
  canEdit: boolean
  shared: boolean
  live: Live
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const me = useMe()
  const asset = useAsset(assetId)
  const update = useUpdateAsset(bookId)
  const accept = useAcceptNote(bookId)
  const [title, setTitle] = useState('')
  const [content, setContent] = useState<Content | null>(null)
  const [dirty, setDirty] = useState(false)
  const [versions, setVersions] = useState(false)
  const [copyOpen, setCopyOpen] = useState(false)
  const opened = useRef(Date.now())
  const ref = useRef<HTMLDivElement>(null)
  const a = asset.data
  // Text boxes of a shared Book merge live (WP18 step 2); every other asset is soft-locked.
  const merging = shared && canEdit && a?.format === 'text'
  const merge = useTextMerge(live, assetId, merging, (markdown) =>
    setContent({ format: 'text', markdown }),
  )
  const holder =
    !merging && live.locks[assetId] && live.locks[assetId] !== me.data?.id
      ? live.locks[assetId]
      : null
  const editable = canEdit && !holder

  useEffect(() => {
    if (a && !dirty) {
      setTitle(a.title)
      setContent(a.content)
    }
  }, [a, dirty])

  // Soft lock while the studio is open; renewed by heartbeats (WP18 step 1).
  useEffect(() => {
    if (!canEdit || merging) return
    live.send({ type: 'lock', asset_id: assetId })
    const beat = window.setInterval(
      () => live.send({ type: 'heartbeat', asset_id: assetId }),
      12_000,
    )
    return () => {
      window.clearInterval(beat)
      live.send({ type: 'unlock', asset_id: assetId })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assetId, canEdit, merging])

  useEffect(() => {
    ref.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  if (asset.isPending || !a || !content) {
    return (
      <div className="sm-wb-studio-backdrop">
        <div className="sm-wb-studio">
          <Loading />
        </div>
      </div>
    )
  }
  const meta = FORMATS[a.format]
  const Icon = meta.icon
  const m = a.measure
  const level = m?.blended_difficulty_level ?? m?.difficulty_level

  function change(next: Content) {
    setContent(next)
    setDirty(true)
  }

  function save(extra: Model<'AssetUpdate'> = {}) {
    const seconds = (Date.now() - opened.current) / 1000
    update.mutate(
      {
        id: assetId,
        title: title.trim() || a!.title,
        content: dirty ? content : undefined,
        editing_seconds: dirty ? seconds : undefined,
        ...extra,
      },
      {
        onSuccess: () => {
          setDirty(false)
          opened.current = Date.now()
          if (dirty) toast(t('studio.saved'))
        },
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  const rate = (field: 'hard' | 'long', n: number) =>
    save({
      user_rating: {
        hard: a.user_rating?.hard ?? null,
        long: a.user_rating?.long ?? null,
        [field]: n,
      },
    })

  return (
    <div
      className="sm-wb-studio-backdrop"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        className="sm-wb-studio"
        role="dialog"
        aria-modal="true"
        aria-label={a.title}
        ref={ref}
        tabIndex={-1}
      >
        <div className="sm-wb-studio-top">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="sm-wb-fmt-badge px-2 py-1"
              style={{ color: meta.color, background: meta.bg, borderColor: meta.border }}
            >
              <Icon size={13} aria-hidden /> {t(`format.${a.format}`)}
            </span>
            <label className="sm-visually-hidden" htmlFor="asset-title">
              {t('studio.title')}
            </label>
            <input
              id="asset-title"
              className="sm-wb-studio-title-input"
              value={title}
              disabled={!editable}
              onChange={(e) => {
                setTitle(e.target.value)
                setDirty(true)
              }}
            />
            <span className="sm-wb-pill neutral" title={t('studio.measuredHint')}>
              ~{Math.round(m?.completion_minutes ?? 0)} {t('studio.min')}
              {level
                ? ` • ${t('studio.level', { n: Number(level).toFixed(1).replace('.0', '') })}`
                : ''}
            </span>
          </div>
          <div className="relative flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              className={`sm-wb-btn ${a.protected ? 'amber' : ''}`}
              aria-pressed={a.protected}
              disabled={!editable}
              title={t('studio.protectedHint')}
              onClick={() => save({ protected: !a.protected })}
            >
              {a.protected ? <Lock size={14} aria-hidden /> : <Unlock size={14} aria-hidden />}
              {a.protected ? t('studio.protected') : t('studio.protect')}
            </button>
            <button
              type="button"
              className={`sm-wb-btn ${a.schedule ? 'sage' : ''}`}
              aria-pressed={a.schedule}
              disabled={!editable}
              onClick={() => save({ schedule: !a.schedule })}
            >
              <CalendarDays size={14} aria-hidden />{' '}
              {a.schedule ? t('studio.scheduled') : t('studio.schedule')}
            </button>
            <button
              type="button"
              className={`sm-wb-btn ${a.done ? 'sage' : ''}`}
              aria-pressed={a.done}
              disabled={!editable}
              onClick={() => save({ done: !a.done })}
            >
              <Check size={14} aria-hidden />{' '}
              {a.done ? t('studio.studied') : t('studio.markStudied')}
            </button>
            <button
              type="button"
              className="sm-wb-btn"
              aria-expanded={versions}
              onClick={() => setVersions((v) => !v)}
            >
              <History size={14} aria-hidden /> {t('studio.versions', { n: a.version })}
            </button>
            <button
              type="button"
              className="sm-wb-btn"
              aria-expanded={copyOpen}
              onClick={() => setCopyOpen((c) => !c)}
            >
              <Copy size={14} aria-hidden /> {t('studio.copy')}
            </button>
            <button
              type="button"
              className="sm-wb-btn rust"
              aria-label={t('common.close')}
              onClick={onClose}
            >
              <X size={14} aria-hidden />
            </button>
            {copyOpen && (
              <CopyPopover assetId={assetId} bookId={bookId} onDone={() => setCopyOpen(false)} />
            )}
          </div>
        </div>

        {holder && (
          <div className="sm-wb-banner static mx-4 mt-2">
            {t('studio.lockedBy', { id: holder })}
          </div>
        )}

        <div className="sm-wb-studio-ratings">
          <RateGroup
            label={t('studio.hard')}
            value={a.user_rating?.hard ?? null}
            disabled={!editable}
            onPick={(n) => rate('hard', n)}
          />
          <RateGroup
            label={t('studio.long')}
            value={a.user_rating?.long ?? null}
            disabled={!editable}
            onPick={(n) => rate('long', n)}
          />
          {m?.blended_difficulty_level != null && (
            <span className="sm-wb-pill border-accent bg-accent-soft text-accent-strong">
              {t('studio.blended')}: <strong>L{m.blended_difficulty_level.toFixed(1)}</strong>
            </span>
          )}
          <span className="flex-1" />
          <button
            type="button"
            className="sm-wb-btn primary"
            disabled={!editable || !dirty || update.isPending}
            onClick={() => save()}
          >
            <Check size={14} aria-hidden />{' '}
            {update.isPending ? t('studio.saving') : t('studio.save')}
          </button>
        </div>

        <div className="sm-wb-studio-body">
          <div className="sm-wb-editor-main">
            <FormatEditor
              asset={a}
              content={content}
              editable={editable}
              onChange={(c) => {
                change(c)
                if (merging && c.format === 'text') merge.edit(c.markdown)
              }}
              bookId={bookId}
            />
          </div>
          <aside className="sm-wb-ai-col" aria-label={t('studio.aiColumn')}>
            <div className="sm-wb-ai-col-head">
              <div>
                <div className="text-[13px] font-bold text-ink">
                  <Sparkles size={12} aria-hidden /> {t('studio.aiColumn')}
                </div>
                <div className="text-[10.5px] text-muted">{t('studio.aiColumnHint')}</div>
              </div>
            </div>
            <div className="sm-wb-ai-col-body">
              {me.data?.ai_enabled === false && (
                <div className="sm-wb-pill neutral whitespace-normal">{t('studio.noAi')}</div>
              )}
              {a.ai_notes.length === 0 ? (
                <div className="px-2.5 py-6 text-center text-xs text-muted">
                  {t('studio.noNotes')}
                </div>
              ) : (
                a.ai_notes.map((n) => (
                  <div key={n.id} className="sm-wb-ai-note">
                    {n.highlight && (
                      <div className="mb-1 text-[11px] text-muted italic">“{n.highlight}”</div>
                    )}
                    <div className="mb-2 text-ink">{n.text}</div>
                    {n.accepted ? (
                      <span className="sm-wb-pill sage">{t('studio.accepted')}</span>
                    ) : (
                      <button
                        type="button"
                        className="sm-wb-btn sage w-full justify-center px-2 py-1 text-[11px]"
                        disabled={!editable}
                        onClick={() =>
                          accept.mutate(
                            { id: assetId, noteId: n.id },
                            { onSuccess: () => setDirty(false) },
                          )
                        }
                      >
                        <Check size={12} aria-hidden /> {t('studio.accept')}
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>
          </aside>
        </div>

        {versions && (
          <VersionDrawer
            asset={a}
            bookId={bookId}
            onClose={() => setVersions(false)}
            onRestored={() => setDirty(false)}
          />
        )}
      </div>
    </div>
  )
}

function RateGroup({
  label,
  value,
  disabled,
  onPick,
}: {
  label: string
  value: number | null
  disabled: boolean
  onPick: (n: number) => void
}) {
  return (
    <div className="sm-wb-rate-group" role="radiogroup" aria-label={label}>
      <span>{label}:</span>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          className={`sm-wb-rate-btn ${value === n ? 'on' : ''}`}
          disabled={disabled}
          onClick={() => onPick(n)}
        >
          {n}
        </button>
      ))}
    </div>
  )
}

/** Markdown with KaTeX maths and code blocks, built as React elements (no HTML strings). */
export function MarkdownView({ text }: { text: string }) {
  return (
    <div className="sm-md text-[13px] leading-relaxed text-ink">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]}>
        {text}
      </ReactMarkdown>
    </div>
  )
}

function FormatEditor({
  asset,
  content,
  editable,
  onChange,
  bookId,
}: {
  asset: Asset
  content: Content
  editable: boolean
  onChange: (c: Content) => void
  bookId: number
}) {
  const { t } = useTranslation()
  const [reveal, setReveal] = useState(false)
  const grade = useGradeComparison()
  const read = useReadImage(bookId)

  switch (content.format) {
    case 'text':
      return (
        <>
          <div className="mb-2.5 text-xs text-ink-2">{t('studio.textHint')}</div>
          <div className="sm-wb-split-2">
            <div className="sm-wb-panel">
              <div className="sm-wb-panel-label">
                <span>{t('studio.source')}</span>
                <span>{t('studio.chars', { count: content.markdown.length })}</span>
              </div>
              <label className="sm-visually-hidden" htmlFor="md-src">
                {t('studio.source')}
              </label>
              <textarea
                id="md-src"
                className="sm-wb-textarea min-h-[250px] flex-1 font-mono text-xs leading-normal"
                value={content.markdown}
                readOnly={!editable}
                onChange={(e) => onChange({ ...content, markdown: e.target.value })}
              />
            </div>
            <div className="sm-wb-panel bg-surface">
              <div className="sm-wb-panel-label">
                <span>{t('studio.preview')}</span>
                <span>KaTeX + code</span>
              </div>
              <div className="overflow-y-auto">
                <MarkdownView text={content.markdown} />
              </div>
            </div>
          </div>
        </>
      )
    case 'quiz':
      return (
        <>
          <div className="mb-2.5 flex items-center justify-between">
            <span className="sm-wb-pill amber">{t('studio.quizHint')}</span>
            <button
              type="button"
              className={`sm-wb-btn ${reveal ? '' : 'primary'}`}
              aria-pressed={reveal}
              onClick={() => setReveal((r) => !r)}
            >
              {reveal ? <EyeOff size={14} aria-hidden /> : <Eye size={14} aria-hidden />}{' '}
              {reveal ? t('studio.hideAnswers') : t('studio.showAnswers')}
            </button>
          </div>
          {(content.items ?? []).map((it, i) => (
            <div key={i} className="sm-wb-split-2 mb-2.5">
              <div className="sm-wb-panel">
                <div className="sm-wb-panel-label">
                  <span>{t('studio.question', { n: i + 1 })}</span>
                  {editable && (content.items ?? []).length > 1 && (
                    <button
                      type="button"
                      className="sm-wb-node-del"
                      aria-label={t('common.delete')}
                      onClick={() =>
                        onChange({
                          ...content,
                          items: (content.items ?? []).filter((_, j) => j !== i),
                        })
                      }
                    >
                      <Trash2 size={12} aria-hidden />
                    </button>
                  )}
                </div>
                <textarea
                  className="sm-wb-textarea min-h-[90px]"
                  aria-label={t('studio.question', { n: i + 1 })}
                  value={it.question}
                  readOnly={!editable}
                  onChange={(e) =>
                    onChange({
                      ...content,
                      items: (content.items ?? []).map((x, j) =>
                        j === i ? { ...x, question: e.target.value } : x,
                      ),
                    })
                  }
                />
              </div>
              <div className={`sm-wb-panel ${reveal ? '' : 'bg-surface-3'}`}>
                <div className="sm-wb-panel-label">
                  <span>{t('studio.answer')}</span>
                </div>
                {reveal ? (
                  <textarea
                    className="sm-wb-textarea min-h-[90px]"
                    aria-label={t('studio.answer')}
                    value={it.answer}
                    readOnly={!editable}
                    onChange={(e) =>
                      onChange({
                        ...content,
                        items: (content.items ?? []).map((x, j) =>
                          j === i ? { ...x, answer: e.target.value } : x,
                        ),
                      })
                    }
                  />
                ) : (
                  <div className="flex min-h-[90px] items-center justify-center text-xs text-muted">
                    {t('studio.answerHidden')}
                  </div>
                )}
              </div>
            </div>
          ))}
          {editable && (
            <button
              type="button"
              className="sm-wb-btn"
              onClick={() =>
                onChange({
                  ...content,
                  items: [
                    ...(content.items ?? []),
                    { question: '', answer: '', answer_hidden: true },
                  ],
                })
              }
            >
              <Plus size={14} aria-hidden /> {t('studio.addQuestion')}
            </button>
          )}
        </>
      )
    case 'comparison': {
      const ref = content.reference_panel ?? 0
      return (
        <>
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="sm-wb-pill sage">
                {t('studio.panels', { n: content.panels.length })}
              </span>
              {editable && content.panels.length < 4 && (
                <button
                  type="button"
                  className="sm-wb-btn"
                  onClick={() =>
                    onChange({
                      ...content,
                      panels: [
                        ...content.panels,
                        {
                          title: String.fromCharCode(65 + content.panels.length),
                          image_file_id: null,
                          details: [],
                        },
                      ],
                    })
                  }
                >
                  <Plus size={14} aria-hidden /> {t('studio.addPanel')}
                </button>
              )}
            </div>
            <button
              type="button"
              className="sm-wb-btn primary"
              disabled={grade.isPending}
              onClick={() => grade.mutate(asset.id)}
            >
              <Sparkles size={14} aria-hidden /> {t('studio.grade')}
            </button>
          </div>
          <div
            className="sm-wb-compare-grid"
            style={{ gridTemplateColumns: `repeat(${content.panels.length}, minmax(0, 1fr))` }}
          >
            {content.panels.map((p, i) => {
              const g = grade.data?.panels.find((x) => x.panel === i)
              return (
                <div
                  key={i}
                  className="sm-wb-panel"
                  style={i === ref ? { borderColor: 'var(--sm-ok)' } : undefined}
                >
                  <div className="flex items-center justify-between gap-1">
                    <label
                      className={`inline-flex items-center gap-1 text-[11px] font-bold ${i === ref ? 'text-ok' : 'text-muted'}`}
                    >
                      <input
                        type="radio"
                        name="cmp-ref"
                        checked={i === ref}
                        disabled={!editable}
                        onChange={() => onChange({ ...content, reference_panel: i })}
                      />
                      {i === ref ? t('studio.reference') : t('studio.markReference')}
                    </label>
                    {editable && content.panels.length > 2 && (
                      <button
                        type="button"
                        className="sm-wb-node-del"
                        aria-label={t('common.delete')}
                        onClick={() =>
                          onChange({
                            ...content,
                            panels: content.panels.filter((_, j) => j !== i),
                            reference_panel: 0,
                          })
                        }
                      >
                        ✕
                      </button>
                    )}
                  </div>
                  <input
                    className="sm-wb-input font-bold"
                    aria-label={t('studio.panelTitle')}
                    value={p.title}
                    readOnly={!editable}
                    onChange={(e) =>
                      onChange({
                        ...content,
                        panels: content.panels.map((x, j) =>
                          j === i ? { ...x, title: e.target.value } : x,
                        ),
                      })
                    }
                  />
                  <textarea
                    className="sm-wb-textarea min-h-[130px] text-xs"
                    aria-label={t('studio.details')}
                    placeholder={t('studio.detailsHint')}
                    value={(p.details ?? []).join('\n')}
                    readOnly={!editable}
                    onChange={(e) =>
                      onChange({
                        ...content,
                        panels: content.panels.map((x, j) =>
                          j === i ? { ...x, details: e.target.value.split('\n') } : x,
                        ),
                      })
                    }
                  />
                  {g && (
                    <div
                      className={`rounded-lg border p-2 text-[11px] ${g.credit >= 0.7 ? 'border-ok bg-ok-soft' : 'border-warn bg-warn-soft'}`}
                    >
                      <div className="font-bold text-ink">
                        {t('studio.credit', { pct: Math.round(g.credit * 100) })}
                      </div>
                      {g.missing.length > 0 && (
                        <div className="text-ink-2">
                          {t('studio.missing')}: {g.missing.join(', ')}
                        </div>
                      )}
                      {g.reason && <div className="text-ink-2">{g.reason}</div>}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </>
      )
    }
    case 'flashcard':
      return (
        <div className="sm-wb-flashcard-box">
          <div className="flex justify-center">
            <span className="sm-wb-pill border-accent bg-accent-soft text-accent-strong">
              {t('studio.flashHint')}
            </span>
          </div>
          {(content.cards ?? []).map((c, i) => (
            <div key={i} className="mb-3">
              <div className="sm-wb-flash-top">
                <div className="sm-wb-panel-label mb-1.5">
                  <span>{t('studio.front', { n: i + 1 })}</span>
                  {editable && (content.cards ?? []).length > 1 && (
                    <button
                      type="button"
                      className="sm-wb-node-del"
                      aria-label={t('common.delete')}
                      onClick={() =>
                        onChange({
                          ...content,
                          cards: (content.cards ?? []).filter((_, j) => j !== i),
                        })
                      }
                    >
                      <Trash2 size={12} aria-hidden />
                    </button>
                  )}
                </div>
                <input
                  className="sm-wb-input text-base font-bold"
                  aria-label={t('studio.front', { n: i + 1 })}
                  value={c.front}
                  readOnly={!editable}
                  onChange={(e) =>
                    onChange({
                      ...content,
                      cards: (content.cards ?? []).map((x, j) =>
                        j === i ? { ...x, front: e.target.value } : x,
                      ),
                    })
                  }
                />
              </div>
              <div className="sm-wb-flash-bottom">
                <div className="sm-wb-panel-label mb-1.5">
                  <span>{t('studio.back')}</span>
                </div>
                <textarea
                  className="sm-wb-textarea min-h-[100px]"
                  aria-label={t('studio.back')}
                  value={c.back}
                  readOnly={!editable}
                  onChange={(e) =>
                    onChange({
                      ...content,
                      cards: (content.cards ?? []).map((x, j) =>
                        j === i ? { ...x, back: e.target.value } : x,
                      ),
                    })
                  }
                />
              </div>
            </div>
          ))}
          {editable && (
            <button
              type="button"
              className="sm-wb-btn"
              onClick={() =>
                onChange({ ...content, cards: [...(content.cards ?? []), { front: '', back: '' }] })
              }
            >
              <Plus size={14} aria-hidden /> {t('studio.addCard')}
            </button>
          )}
        </div>
      )
    case 'image':
      return (
        <>
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <span className="sm-wb-pill neutral">
              {content.read_by
                ? t('studio.readBy', {
                    by: content.read_by.toUpperCase(),
                    pct: Math.round((content.read_confidence ?? 0) * 100),
                  })
                : t('studio.notRead')}
            </span>
            <button
              type="button"
              className="sm-wb-btn primary"
              disabled={!editable || read.isPending || !content.file_id}
              onClick={() => read.mutate(asset.id)}
            >
              <ScanText size={14} aria-hidden />{' '}
              {read.isPending ? t('studio.reading') : t('studio.read')}
            </button>
          </div>
          {content.unreadable && (
            <div className="sm-wb-banner static mb-2">{t('studio.unreadable')}</div>
          )}
          <div className="sm-wb-split-2">
            <div className="sm-wb-panel items-center justify-center">
              {content.file_id ? (
                <img
                  src={`/api/v1/files/${content.file_id}/download?inline=true`}
                  alt={asset.title}
                  className="max-h-[320px] max-w-full rounded-lg object-contain"
                />
              ) : (
                <span className="text-xs text-muted">{t('studio.noImage')}</span>
              )}
            </div>
            <div className="sm-wb-panel">
              <div className="sm-wb-panel-label">
                <span>{t('studio.ocrText')}</span>
              </div>
              <textarea
                className="sm-wb-textarea min-h-[180px] flex-1"
                aria-label={t('studio.ocrText')}
                value={content.ocr_text}
                readOnly={!editable}
                onChange={(e) => onChange({ ...content, ocr_text: e.target.value })}
              />
              {(content.diagram_lines ?? []).length > 0 && (
                <ul className="mt-2 list-disc pl-5 text-xs text-ink-2">
                  {(content.diagram_lines ?? []).map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )
    case 'video':
      return (
        <div className="flex flex-col gap-3">
          <label className="sm-wb-panel-label" htmlFor="video-url">
            {t('ingest.videoUrl')}
          </label>
          <input
            id="video-url"
            className="sm-wb-input"
            value={content.url ?? ''}
            readOnly={!editable}
            onChange={(e) => onChange({ ...content, url: e.target.value })}
            placeholder="https://…"
          />
          {content.file_id ? (
            <video
              controls
              className="max-h-[360px] w-full rounded-lg"
              src={`/api/v1/files/${content.file_id}/download?inline=true`}
            />
          ) : content.url ? (
            <a
              className="sm-wb-btn w-fit"
              href={content.url}
              target="_blank"
              rel="noreferrer noopener"
            >
              {t('studio.openVideo')} ↗
            </a>
          ) : null}
        </div>
      )
    case 'links':
      return (
        <div className="flex flex-col gap-2">
          {(content.links ?? []).map((l, i) => (
            <div key={i} className="sm-wb-list-card flex flex-wrap items-center gap-2">
              <input
                className="sm-wb-input min-w-40 flex-1"
                aria-label={t('studio.linkTitle')}
                placeholder={t('studio.linkTitle')}
                value={l.title}
                readOnly={!editable}
                onChange={(e) =>
                  onChange({
                    ...content,
                    links: (content.links ?? []).map((x, j) =>
                      j === i ? { ...x, title: e.target.value } : x,
                    ),
                  })
                }
              />
              <input
                className="sm-wb-input min-w-52 flex-[2]"
                aria-label="URL"
                placeholder="https://…"
                value={l.url}
                readOnly={!editable}
                onChange={(e) =>
                  onChange({
                    ...content,
                    links: (content.links ?? []).map((x, j) =>
                      j === i ? { ...x, url: e.target.value } : x,
                    ),
                  })
                }
              />
              {/^https?:\/\//.test(l.url) && (
                <a
                  className="sm-wb-btn"
                  href={l.url}
                  target="_blank"
                  rel="noreferrer noopener"
                  aria-label={t('common.open')}
                >
                  ↗
                </a>
              )}
              {editable && (
                <button
                  type="button"
                  className="sm-wb-node-del"
                  aria-label={t('common.delete')}
                  onClick={() =>
                    onChange({ ...content, links: (content.links ?? []).filter((_, j) => j !== i) })
                  }
                >
                  <Trash2 size={12} aria-hidden />
                </button>
              )}
            </div>
          ))}
          {editable && (
            <button
              type="button"
              className="sm-wb-btn w-fit"
              onClick={() =>
                onChange({ ...content, links: [...(content.links ?? []), { url: '', title: '' }] })
              }
            >
              <Plus size={14} aria-hidden /> {t('studio.addLink')}
            </button>
          )}
        </div>
      )
  }
}

function VersionDrawer({
  asset,
  bookId,
  onClose,
  onRestored,
}: {
  asset: Asset
  bookId: number
  onClose: () => void
  onRestored: () => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const versions = useVersions(asset.id, true)
  const restore = useRestoreVersion(bookId)
  return (
    <div className="sm-wb-drawer" role="region" aria-label={t('studio.history')}>
      <div className="sm-wb-drawer-head">
        <div className="text-sm font-bold">{t('studio.history')}</div>
        <button
          type="button"
          className="sm-wb-btn ghost"
          aria-label={t('common.close')}
          onClick={onClose}
        >
          ✕
        </button>
      </div>
      <div className="sm-wb-drawer-body">
        {versions.isPending ? (
          <Loading />
        ) : (
          [...(versions.data ?? [])]
            .sort((x, y) => y.version - x.version)
            .map((v) => (
              <div key={v.id} className="sm-wb-list-card">
                <div className="mb-1 flex items-center justify-between">
                  <span className="sm-wb-pill neutral text-[10.5px]">
                    v{v.version} · {t(`changedBy.${v.changed_by}`)}
                  </span>
                  <span className="text-[10.5px] text-muted">
                    {new Date(v.created_at).toLocaleString()}
                  </span>
                </div>
                <div className="mb-1.5 text-xs text-ink">{v.title}</div>
                {v.version !== asset.version && (
                  <button
                    type="button"
                    className="sm-wb-btn px-2 py-0.5 text-[11px]"
                    onClick={() =>
                      restore.mutate(
                        { id: asset.id, version: v.version },
                        {
                          onSuccess: () => {
                            onRestored()
                            toast(t('studio.restored', { n: v.version }))
                          },
                          onError: (e) => toast(errorText(t, e)),
                        },
                      )
                    }
                  >
                    <RotateCcw size={12} aria-hidden /> {t('studio.restore')}
                  </button>
                )}
              </div>
            ))
        )}
      </div>
    </div>
  )
}

function CopyPopover({
  assetId,
  bookId,
  onDone,
}: {
  assetId: number
  bookId: number
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const cards = useBookCards()
  const copy = useCopyAsset()
  const others = (cards.data ?? []).filter((c) => c.book.id !== bookId)
  return (
    <div className="sm-wb-copy-popover" role="menu">
      <div className="mb-1.5 text-[11.5px] font-bold text-ink">{t('studio.copyTitle')}</div>
      {others.length === 0 ? (
        <div className="p-1 text-[11.5px] text-muted">{t('studio.noOtherBooks')}</div>
      ) : (
        others.map((c) => (
          <button
            key={c.book.id}
            type="button"
            role="menuitem"
            className="sm-wb-dropdown-item"
            onClick={() =>
              copy.mutate(
                { id: assetId, bookId: c.book.id },
                {
                  onSuccess: () => {
                    toast(t('studio.copied', { name: c.book.name }))
                    onDone()
                  },
                  onError: (e) => toast(errorText(t, e)),
                },
              )
            }
          >
            {c.book.name} <span className="text-muted">({c.course_code})</span>
          </button>
        ))
      )}
    </div>
  )
}
