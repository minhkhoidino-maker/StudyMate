import {
  ArrowLeft,
  ArrowRight,
  CalendarDays,
  Flag,
  GitBranch,
  LayoutGrid,
  Lock,
  Plus,
  Presentation,
  Share2,
  Sparkles,
  Trash2,
  Undo2,
  Wand2,
} from 'lucide-react'
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as RKeyboardEvent,
  type PointerEvent as RPointerEvent,
} from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams, Link } from 'react-router'

import { useMe } from '../../api/hooks/auth'
import {
  useAssets,
  useCreateAsset,
  useCreateLecture,
  useCreateLink,
  useGraph,
  useLinks,
  useOrganize,
  useTrashAsset,
  useUndoOrganize,
  type Asset,
  type AssetLink,
} from '../../api/hooks/assets'
import { useBook, useBookCard, useBookDone, useUpdateBook } from '../../api/hooks/books'
import { usePageSettings, useShell } from '../../app/shellContext'
import { ErrorState, Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import '../../styles/modules/whiteboard.css'
import { AssetStudio } from './AssetStudio'
import { BookSettings } from './BookSettings'
import { LinkEditor } from './LinkEditor'
import { ShareModal } from './ShareModal'
import { TrashDrawer } from './TrashDrawer'
import { emptyContent, FORMAT_ORDER, FORMATS, type Format } from './formats'
import { useLive } from './useLive'

const W = 224
const H = 114

type Pos = { x: number; y: number }

/** Where each asset sits: the saved board, else a tidy grid (A02 layouts save their own). */
function layout(
  assets: Asset[],
  saved: Record<string, { x: number; y: number }>,
): Record<number, Pos> {
  const out: Record<number, Pos> = {}
  let i = 0
  for (const a of assets) {
    const p = saved[String(a.id)]
    if (p) out[a.id] = { x: p.x, y: p.y }
    else {
      out[a.id] = { x: 40 + (i % 4) * (W + 70), y: 40 + Math.floor(i / 4) * (H + 80) }
      i++
    }
  }
  return out
}

/** Curved arrow from box A to box B, attached on the facing sides (prototype geometry). */
function arrow(a: Pos, b: Pos) {
  const x1 = a.x + W / 2
  const y1 = a.y + H / 2
  const x2 = b.x + W / 2
  const y2 = b.y + H / 2
  const dx = x2 - x1
  const dy = y2 - y1
  const horiz = Math.abs(dx) >= Math.abs(dy)
  const sx = horiz ? (dx >= 0 ? a.x + W : a.x) : x1
  const sy = horiz ? y1 : dy >= 0 ? a.y + H : a.y
  const tx = horiz ? (dx >= 0 ? b.x : b.x + W) : x2
  const ty = horiz ? y2 : dy >= 0 ? b.y : b.y + H
  const bend = Math.max(48, Math.abs(tx - sx) * 0.42)
  const c1x = horiz ? sx + (dx >= 0 ? bend : -bend) : sx
  const c1y = horiz ? sy : sy + (dy >= 0 ? bend : -bend)
  const c2x = horiz ? tx - (dx >= 0 ? bend : -bend) : tx
  const c2y = horiz ? ty : ty - (dy >= 0 ? bend : -bend)
  return {
    d: `M ${sx} ${sy} C ${c1x} ${c1y}, ${c2x} ${c2y}, ${tx} ${ty}`,
    mx: 0.125 * sx + 0.375 * c1x + 0.375 * c2x + 0.125 * tx,
    my: 0.125 * sy + 0.375 * c1y + 0.375 * c2y + 0.125 * ty,
  }
}

/**
 * Inside a Book (Q4): the full-screen whiteboard. Assets are boxes that can be dragged and joined
 * by labelled arrows; Organize lays them out with suggested arrows (A02, with Undo); Graph view
 * shows the same Book as a graph. Opening a box opens the asset studio.
 */
export default function BookPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast, askButler } = useShell()
  const params = useParams()
  const bookId = Number(params.bookId)
  const openAssetId = params.assetId ? Number(params.assetId) : null
  const me = useMe()
  const book = useBook(bookId)
  const card = useBookCard(bookId)
  const assets = useAssets(bookId)
  const links = useLinks(bookId)
  const update = useUpdateBook()
  const done = useBookDone()
  const create = useCreateAsset(bookId)
  const trash = useTrashAsset(bookId)
  const createLink = useCreateLink(bookId)
  const organize = useOrganize(bookId)
  const undoOrganize = useUndoOrganize(bookId)
  const createLecture = useCreateLecture()
  const live = useLive(bookId)
  const [view, setView] = useState<'board' | 'graph'>('board')
  const graph = useGraph(bookId, view === 'graph')
  const [menu, setMenu] = useState<'top' | 'fab' | null>(null)
  const [linkMode, setLinkMode] = useState(false)
  const [linkFrom, setLinkFrom] = useState<number | null>(null)
  const [editLink, setEditLink] = useState<AssetLink | null>(null)
  const [share, setShare] = useState(false)
  const [trashOpen, setTrashOpen] = useState(false)
  const [canUndo, setCanUndo] = useState(false)
  const [drag, setDrag] = useState<{ id: number; dx: number; dy: number; moved: boolean } | null>(
    null,
  )
  const [local, setLocal] = useState<Record<number, Pos>>({})
  const canvasRef = useRef<HTMLDivElement>(null)

  const list = useMemo(() => assets.data ?? [], [assets.data])
  const saved = (book.data?.board.positions ?? {}) as Record<string, { x: number; y: number }>
  const pos = useMemo(() => ({ ...layout(list, saved), ...local }), [list, saved, local])
  const role = live.me?.role ?? 'owner'
  const canEdit = role !== 'viewer'

  usePageSettings(t('nav.book'), book.data ? <BookSettings book={book.data} /> : null, [book.data])

  useEffect(() => setLocal({}), [book.data?.board])

  if (book.isPending || assets.isPending) return <Loading />
  if (book.isError) return <ErrorState error={book.error} onRetry={() => book.refetch()} />
  const b = book.data
  const lockedBy = (id: number) =>
    live.locks[id] && live.locks[id] !== me.data?.id ? live.locks[id] : null

  function savePositions(next: Record<number, Pos>) {
    const positions = Object.fromEntries(
      Object.entries({ ...pos, ...next }).map(([k, p]) => [
        k,
        { x: Math.round(p.x), y: Math.round(p.y), w: W, h: H },
      ]),
    )
    update.mutate({ id: bookId, board: { positions, clusters: b.board.clusters } })
  }

  function onPointerDown(e: RPointerEvent, id: number) {
    if (!canEdit || linkMode || (e.target as HTMLElement).closest('button')) return
    const p = pos[id]
    const rect = canvasRef.current!.getBoundingClientRect()
    setDrag({ id, dx: e.clientX - rect.left - p.x, dy: e.clientY - rect.top - p.y, moved: false })
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  }
  function onPointerMove(e: RPointerEvent) {
    if (!drag) return
    const rect = canvasRef.current!.getBoundingClientRect()
    const x = Math.max(0, e.clientX - rect.left - drag.dx)
    const y = Math.max(0, e.clientY - rect.top - drag.dy)
    setLocal((l) => ({ ...l, [drag.id]: { x, y } }))
    if (!drag.moved) setDrag({ ...drag, moved: true })
  }
  function onPointerUp() {
    if (drag?.moved) savePositions({ [drag.id]: local[drag.id] })
    setDrag(null)
  }

  function nodeKey(e: RKeyboardEvent<HTMLDivElement>, id: number) {
    if (e.target !== e.currentTarget) return
    if (linkMode && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault()
      clickNode(id)
      return
    }
    const step = e.shiftKey ? 64 : 16
    const d: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    }
    if (!canEdit || linkMode || !d[e.key]) return
    e.preventDefault()
    const p = pos[id]
    const next = { x: Math.max(0, p.x + d[e.key][0]), y: Math.max(0, p.y + d[e.key][1]) }
    setLocal((l) => ({ ...l, [id]: next }))
    savePositions({ [id]: next })
  }

  function clickNode(id: number) {
    if (!linkMode) return
    if (linkFrom === null) setLinkFrom(id)
    else if (linkFrom !== id) {
      createLink.mutate(
        { from_asset_id: linkFrom, to_asset_id: id, label: null, kind: 'related' },
        { onSuccess: () => toast(t('board.linked')), onError: (e) => toast(errorText(t, e)) },
      )
      setLinkFrom(null)
    }
  }

  function newAsset(format: Format) {
    setMenu(null)
    create.mutate(
      {
        title: t(`format.${format}`),
        content: emptyContent(format),
        schedule: b.schedule,
        protected: null,
      },
      {
        onSuccess: (a) => navigate(`/books/${bookId}/assets/${a.id}`),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function doOrganize() {
    organize.mutate(undefined, {
      onSuccess: (r) => {
        setCanUndo(r.can_undo)
        toast(t('board.organized', { count: r.added.length }))
      },
      onError: (e) => toast(errorText(t, e)),
    })
  }

  function makeLecture() {
    createLecture.mutate(
      { book_ids: [bookId], title: b.name, scope: 'personal' },
      {
        onSuccess: (l) => navigate(`/lecture/${l.lecture.id}`),
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  const maxX = Math.max(1200, ...Object.values(pos).map((p) => p.x + W + 120))
  const maxY = Math.max(700, ...Object.values(pos).map((p) => p.y + H + 120))
  const status = b.status === 'done' ? 'sage' : b.status === 'late' ? 'rust' : 'amber'

  const formatMenu = (
    <>
      {FORMAT_ORDER.map((f) => {
        const Icon = FORMATS[f].icon
        return (
          <button
            key={f}
            type="button"
            role="menuitem"
            className="sm-wb-dropdown-item"
            onClick={() => newAsset(f)}
          >
            <span className="sm-wb-icon" style={{ color: FORMATS[f].color }}>
              <Icon size={14} aria-hidden />
            </span>
            <span>{t(`format.${f}`)}</span>
          </button>
        )
      })}
    </>
  )

  return (
    <div className="sm-wb-root">
      <div className="sm-wb-topbar">
        <div className="sm-wb-top-left">
          <Link className="sm-wb-btn" to="/">
            <ArrowLeft size={14} aria-hidden /> {t('board.back')}
          </Link>
          <h1 className="sm-wb-title">{b.name}</h1>
          <span className="sm-wb-pill">{card.data?.course_code ?? '—'}</span>
          <span className={`sm-wb-pill ${status}`}>{t(`book.status.${b.status}`)}</span>
          {role !== 'owner' && <span className="sm-wb-pill">{t(`roles.${role}`)}</span>}
        </div>
        <div className="sm-wb-top-right">
          <button
            type="button"
            role="switch"
            aria-checked={b.schedule}
            className="sm-wb-switch"
            disabled={!canEdit}
            onClick={() => update.mutate({ id: bookId, schedule: !b.schedule })}
          >
            <span>{t('board.addToSchedule')}</span>
            <span className={`sm-wb-switch-track ${b.schedule ? 'on' : ''}`}>
              <span className="sm-wb-switch-thumb" />
            </span>
          </button>
          <button
            type="button"
            className={`sm-wb-btn ${b.status === 'done' ? 'sage' : ''}`}
            disabled={b.status === 'done' || done.isPending}
            onClick={() =>
              done.mutate(bookId, {
                onSuccess: (x) =>
                  toast(t('book.doneToast', { stars: Math.round(x.stars_total) }), { star: true }),
                onError: (e) => toast(errorText(t, e)),
              })
            }
          >
            <Flag size={14} aria-hidden />{' '}
            {b.status === 'done' ? t('book.doneLabel') : t('book.markDone')}
          </button>
          <button type="button" className="sm-wb-btn" onClick={() => setShare(true)}>
            <Share2 size={14} aria-hidden /> {t('board.share')}
            {(card.data?.members_count ?? 1) > 1 && (
              <span className="sm-wb-pill">{card.data?.members_count}</span>
            )}
          </button>
          <button type="button" className="sm-wb-btn" onClick={() => setTrashOpen(true)}>
            <Trash2 size={14} aria-hidden /> {t('board.trash')}
          </button>
        </div>
      </div>

      <div className="sm-wb-toolbar">
        <div className="sm-wb-toolbar-group">
          <div className="relative">
            <button
              type="button"
              className="sm-wb-btn primary"
              aria-haspopup="menu"
              aria-expanded={menu === 'top'}
              disabled={!canEdit}
              onClick={() => setMenu(menu === 'top' ? null : 'top')}
            >
              <Plus size={14} aria-hidden /> {t('board.createAsset')} ▾
            </button>
            {menu === 'top' && (
              <div className="sm-wb-dropdown" role="menu">
                {formatMenu}
              </div>
            )}
          </div>
          <button
            type="button"
            className={`sm-wb-btn ${linkMode ? 'active' : ''}`}
            aria-pressed={linkMode}
            disabled={!canEdit}
            onClick={() => {
              setLinkMode((m) => !m)
              setLinkFrom(null)
            }}
          >
            <ArrowRight size={14} aria-hidden /> {linkMode ? t('board.linking') : t('board.link')}
          </button>
          <button
            type="button"
            className="sm-wb-btn"
            disabled={!canEdit || organize.isPending}
            onClick={doOrganize}
          >
            <LayoutGrid size={14} aria-hidden />{' '}
            {organize.isPending ? t('board.organizing') : t('board.organize')}
          </button>
          {canUndo && (
            <button
              type="button"
              className="sm-wb-btn sage"
              onClick={() => undoOrganize.mutate(undefined, { onSuccess: () => setCanUndo(false) })}
            >
              <Undo2 size={14} aria-hidden /> {t('board.undoOrganize')}
            </button>
          )}
          <button
            type="button"
            className="sm-wb-btn"
            disabled={!canEdit || me.data?.ai_enabled === false}
            title={me.data?.ai_enabled === false ? t('board.refineNoAi') : t('board.refineHint')}
            onClick={() => askButler(t('board.refinePrompt', { name: b.name }))}
          >
            <Wand2 size={14} aria-hidden /> {t('board.refine')}
          </button>
          <button
            type="button"
            className="sm-wb-btn"
            disabled={createLecture.isPending}
            onClick={makeLecture}
          >
            <Presentation size={14} aria-hidden /> {t('book.createLecture')}
          </button>
        </div>
        <div className="sm-wb-toolbar-group">
          <button
            type="button"
            className={`sm-wb-btn ${view === 'graph' ? 'active' : ''}`}
            aria-pressed={view === 'graph'}
            onClick={() => setView(view === 'board' ? 'graph' : 'board')}
          >
            <GitBranch size={14} aria-hidden />{' '}
            {view === 'board' ? t('board.toGraph') : t('board.toBoard')}
          </button>
        </div>
      </div>

      <div className="sm-wb-viewport">
        {view === 'graph' ? (
          <GraphView
            data={graph.data}
            loading={graph.isPending}
            onOpen={(id) => navigate(`/books/${bookId}/assets/${id}`)}
          />
        ) : (
          <>
            {linkMode && (
              <div className="sm-wb-banner" role="status">
                <span>{linkFrom === null ? t('board.linkStart') : t('board.linkTarget')}</span>
                <button
                  type="button"
                  className="sm-wb-btn px-2 py-0.5 text-[11px]"
                  onClick={() => setLinkMode(false)}
                >
                  {t('board.done')}
                </button>
              </div>
            )}
            {list.length === 0 && (
              <div className="absolute inset-0 grid place-items-center">
                <div className="max-w-sm rounded-2xl border border-dashed border-line bg-surface p-6 text-center">
                  <p className="text-sm font-semibold text-ink">{t('board.emptyTitle')}</p>
                  <p className="mt-1 text-xs text-muted">{t('board.emptyHint')}</p>
                </div>
              </div>
            )}
            <div
              className="sm-wb-canvas"
              ref={canvasRef}
              style={{ width: maxX, height: maxY }}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
            >
              <svg
                className="sm-wb-svg-layer"
                width={maxX}
                height={maxY}
                aria-hidden={false}
                role="group"
                aria-label={t('board.arrows')}
              >
                <defs>
                  <marker
                    id="smArrow"
                    viewBox="0 0 10 10"
                    refX="8"
                    refY="5"
                    markerWidth="7"
                    markerHeight="7"
                    orient="auto-start-reverse"
                  >
                    <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="var(--sm-ink-3)" />
                  </marker>
                  <marker
                    id="smArrowAi"
                    viewBox="0 0 10 10"
                    refX="8"
                    refY="5"
                    markerWidth="7"
                    markerHeight="7"
                    orient="auto-start-reverse"
                  >
                    <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="var(--sm-accent)" />
                  </marker>
                </defs>
                {(links.data ?? []).map((l) => {
                  const a = pos[l.from_asset_id]
                  const c = pos[l.to_asset_id]
                  if (!a || !c) return null
                  const g = arrow(a, c)
                  const auto = l.by !== 'user'
                  const label = l.label
                    ? auto
                      ? `✦ ${l.label}`
                      : l.label
                    : auto
                      ? `✦ ${t('board.suggested')}`
                      : l.kind === 'prerequisite'
                        ? t('board.prereq')
                        : t('board.related')
                  const bw = Math.max(66, label.length * 6.8 + 18)
                  return (
                    <g key={l.id}>
                      <path
                        d={g.d}
                        fill="none"
                        stroke="var(--sm-ink-3)"
                        strokeOpacity={0}
                        strokeWidth={14}
                        className="sm-wb-arrow-hit"
                        onClick={() => canEdit && setEditLink(l)}
                      />
                      <path
                        d={g.d}
                        fill="none"
                        stroke={auto ? 'var(--sm-accent)' : 'var(--sm-ink-3)'}
                        strokeWidth={2}
                        strokeDasharray={auto ? '6 4' : undefined}
                        markerEnd={auto ? 'url(#smArrowAi)' : 'url(#smArrow)'}
                      />
                      <g
                        className="sm-wb-arrow-label-g"
                        transform={`translate(${g.mx}, ${g.my})`}
                        role="button"
                        tabIndex={canEdit ? 0 : -1}
                        aria-label={t('board.editArrow', { label })}
                        onClick={() => canEdit && setEditLink(l)}
                        onKeyDown={(e) => e.key === 'Enter' && canEdit && setEditLink(l)}
                      >
                        <rect
                          x={-bw / 2}
                          y={-11}
                          width={bw}
                          height={22}
                          rx={11}
                          fill="var(--sm-surface-2)"
                          stroke={auto ? 'var(--sm-accent-line)' : 'var(--sm-line)'}
                          strokeWidth={1.2}
                        />
                        <text
                          x={0}
                          y={3.5}
                          textAnchor="middle"
                          fontSize={10.5}
                          fontWeight={600}
                          fill={auto ? 'var(--sm-accent-strong)' : 'var(--sm-ink-2)'}
                        >
                          {label}
                        </text>
                      </g>
                    </g>
                  )
                })}
              </svg>
              {list.map((a) => {
                const meta = FORMATS[a.format]
                const Icon = meta.icon
                const p = pos[a.id]
                const holder = lockedBy(a.id)
                const level = a.measure?.blended_difficulty_level ?? a.measure?.difficulty_level
                return (
                  <div
                    key={a.id}
                    className={`sm-wb-node ${linkFrom === a.id ? 'link-source' : ''} ${drag?.id === a.id ? 'selected' : ''}`}
                    style={{ left: p.x, top: p.y, touchAction: 'none' }}
                    onPointerDown={(e) => onPointerDown(e, a.id)}
                    onClick={() => clickNode(a.id)}
                    // Keyboard: Enter picks the card while linking; arrow keys move it.
                    tabIndex={0}
                    role="group"
                    aria-label={t('board.cardKeys', { title: a.title })}
                    onKeyDown={(e) => nodeKey(e, a.id)}
                  >
                    <div className="sm-wb-node-head">
                      <span
                        className="sm-wb-fmt-badge"
                        style={{ color: meta.color, background: meta.bg, borderColor: meta.border }}
                      >
                        <Icon size={12} aria-hidden /> {t(`formatShort.${a.format}`)}
                      </span>
                      <div className="flex items-center gap-1">
                        {a.schedule && (
                          <CalendarDays
                            size={13}
                            className="text-ok"
                            aria-label={t('board.scheduledAlone')}
                          />
                        )}
                        {a.protected && (
                          <Lock
                            size={13}
                            className="text-warn"
                            aria-label={t('studio.protected')}
                          />
                        )}
                        {a.done && <span className="sm-wb-pill sage px-1.5 text-[10px]">✓</span>}
                      </div>
                    </div>
                    <div className="sm-wb-node-title">{a.title}</div>
                    <div className="sm-wb-node-meta">
                      <span>
                        ~{Math.round(a.measure?.completion_minutes ?? 0)}m
                        {level ? ` • L${Number(level).toFixed(1).replace('.0', '')}` : ''}
                      </span>
                      {a.ai_notes.filter((n) => !n.accepted).length > 0 && (
                        <span className="font-semibold text-accent-strong">
                          <Sparkles size={10} aria-hidden />{' '}
                          {a.ai_notes.filter((n) => !n.accepted).length} AI
                        </span>
                      )}
                    </div>
                    {holder && (
                      <div
                        className="sm-wb-cursor-badge"
                        style={{ position: 'absolute', right: -6, top: -14 }}
                      >
                        <span className="sm-wb-cursor-pill">
                          {t('board.lockedBy', { id: holder })}
                        </span>
                      </div>
                    )}
                    <div className="sm-wb-node-foot">
                      <Link
                        className="sm-wb-node-open inline-block"
                        to={`/books/${bookId}/assets/${a.id}`}
                      >
                        {t('board.openAsset')}
                      </Link>
                      {canEdit && (
                        <button
                          type="button"
                          className="sm-wb-node-del"
                          aria-label={t('board.trashAsset', { title: a.title })}
                          onClick={() =>
                            trash.mutate(a.id, {
                              onSuccess: () => toast(t('board.trashed', { title: a.title })),
                              onError: (e) => toast(errorText(t, e)),
                            })
                          }
                        >
                          <Trash2 size={13} aria-hidden />
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          </>
        )}
      </div>

      {view === 'board' && canEdit && (
        <div className="sm-wb-fab-wrap">
          {menu === 'fab' && (
            <div className="sm-wb-fab-menu" role="menu">
              {formatMenu}
            </div>
          )}
          <button
            type="button"
            className="sm-wb-fab"
            aria-label={t('board.quickCreate')}
            aria-expanded={menu === 'fab'}
            onClick={() => setMenu(menu === 'fab' ? null : 'fab')}
          >
            <Plus size={20} aria-hidden />
          </button>
        </div>
      )}

      {openAssetId && (
        <AssetStudio
          bookId={bookId}
          assetId={openAssetId}
          canEdit={canEdit}
          shared={(card.data?.members_count ?? 1) > 1}
          live={live}
          onClose={() => navigate(`/books/${bookId}`)}
        />
      )}
      {editLink && <LinkEditor bookId={bookId} link={editLink} onClose={() => setEditLink(null)} />}
      {share && <ShareModal book={b} myRole={role} onClose={() => setShare(false)} />}
      {trashOpen && <TrashDrawer bookId={bookId} onClose={() => setTrashOpen(false)} />}
    </div>
  )
}

/** Graph view (A02 data): circles sized by connections; hover isolates a node's links. */
function GraphView({
  data,
  loading,
  onOpen,
}: {
  data: ReturnType<typeof useGraph>['data']
  loading: boolean
  onOpen: (id: number) => void
}) {
  const { t } = useTranslation()
  const [hover, setHover] = useState<number | null>(null)
  if (loading || !data) return <Loading />
  const nodes = data.nodes
  const deg: Record<number, number> = {}
  for (const n of nodes) deg[n.asset_id] = 0
  for (const l of data.links) {
    deg[l.from_asset_id] = (deg[l.from_asset_id] ?? 0) + 1
    deg[l.to_asset_id] = (deg[l.to_asset_id] ?? 0) + 1
  }
  const radius = Math.min(200, Math.max(120, nodes.length * 26))
  const at: Record<number, Pos> = {}
  nodes.forEach((n, i) => {
    const angle = (i / Math.max(nodes.length, 1)) * Math.PI * 2 - Math.PI / 2
    at[n.asset_id] = {
      x: 480 + Math.cos(angle) * radius * (1 + (i % 2) * 0.14),
      y: 270 + Math.sin(angle) * radius * 0.82,
    }
  })
  const near = new Set<number>()
  if (hover !== null) {
    near.add(hover)
    for (const l of data.links) {
      if (l.from_asset_id === hover) near.add(l.to_asset_id)
      if (l.to_asset_id === hover) near.add(l.from_asset_id)
    }
  }
  return (
    <div className="sm-wb-graph-wrap">
      <svg
        viewBox="0 0 960 540"
        className="block h-full w-full"
        role="group"
        aria-label={t('board.graph')}
      >
        {data.links.map((l) => {
          const a = at[l.from_asset_id]
          const b = at[l.to_asset_id]
          if (!a || !b) return null
          const dim = hover !== null && l.from_asset_id !== hover && l.to_asset_id !== hover
          const auto = l.by !== 'user'
          return (
            <g key={l.id} opacity={dim ? 0.18 : 0.92}>
              <line
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={auto ? 'var(--sm-accent)' : 'var(--sm-ink-3)'}
                strokeWidth={2}
                strokeDasharray={auto ? '5 4' : undefined}
              />
              {l.label && (
                <text
                  x={(a.x + b.x) / 2}
                  y={(a.y + b.y) / 2 + 3}
                  textAnchor="middle"
                  fontSize={9.5}
                  fontWeight={600}
                  fill="var(--sm-ink-2)"
                >
                  {l.label}
                </text>
              )}
            </g>
          )
        })}
        {nodes.map((n) => {
          const p = at[n.asset_id]
          const meta = FORMATS[n.format]
          const r = 16 + Math.min(18, (deg[n.asset_id] ?? 0) * 5)
          const dim = hover !== null && !near.has(n.asset_id)
          return (
            <g
              key={n.asset_id}
              className="sm-wb-graph-node"
              opacity={dim ? 0.25 : 1}
              transform={`translate(${p.x}, ${p.y})`}
              role="button"
              tabIndex={0}
              aria-label={n.title}
              onMouseEnter={() => setHover(n.asset_id)}
              onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(n.asset_id)}
              onBlur={() => setHover(null)}
              onClick={() => onOpen(n.asset_id)}
              onKeyDown={(e) => e.key === 'Enter' && onOpen(n.asset_id)}
            >
              <circle r={r + 5} fill={meta.bg} opacity={0.65} />
              <circle r={r} fill={meta.color} stroke="var(--sm-surface-2)" strokeWidth={2.5} />
              <text
                y={3.5}
                textAnchor="middle"
                fontSize={10}
                fontWeight={700}
                fill="var(--sm-surface)"
              >
                {deg[n.asset_id] ?? 0}
              </text>
              <text
                y={r + 16}
                textAnchor="middle"
                fontSize={11.5}
                fontWeight={700}
                fill="var(--sm-ink)"
              >
                {n.title.length > 24 ? `${n.title.slice(0, 22)}…` : n.title}
              </text>
              {n.key_terms.length > 0 && (
                <text y={r + 29} textAnchor="middle" fontSize={10} fill="var(--sm-ink-3)">
                  {n.key_terms.slice(0, 3).join(' · ')}
                </text>
              )}
            </g>
          )
        })}
      </svg>
      <div className="sm-wb-graph-legend">
        <strong>{t('board.graph')}</strong> • {t('board.graphHint')}
      </div>
    </div>
  )
}
