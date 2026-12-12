import { useQueries, useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  HelpCircle,
  Lightbulb,
  Plus,
  RefreshCw,
  Sparkles,
  X,
  Zap,
} from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { api, type Model } from '../../api/client'
import { useCreateLecture, type Asset } from '../../api/hooks/assets'
import { useMe } from '../../api/hooks/auth'
import { useBookCards } from '../../api/hooks/books'
import {
  useCram,
  useExplainSpot,
  useGuidedHint,
  useLecture,
  useLectures,
  useLessonStatus,
  useRebuildLecture,
  useStartAttempt,
  useUnitQuiz,
  useUpdateLecture,
} from '../../api/hooks/lecture'
import { usePageSettings, useShell } from '../../app/shellContext'
import { Empty, Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import '../../styles/modules/lecture.css'
import { MarkdownView } from '../books/AssetStudio'
import { QuizPanel, quizDefaults, setQuizDefaults } from './QuizPanel'

type Mode = 'lesson' | 'guided' | 'cram'

/**
 * The Lecture module (A12): lectures built from Books into units and lessons, read lesson by
 * lesson with "Explain this spot", guided solving with step hints, cram drills and unit quizzes
 * (taken as exams), and the Quiz game in the side panel.
 */
export default function LecturePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const params = useParams()
  const [search] = useSearchParams()
  const lectures = useLectures()
  const [creating, setCreating] = useState(search.get('book') !== null)
  const lectureId = params.lectureId ? Number(params.lectureId) : (lectures.data?.[0]?.id ?? null)
  const view = useLecture(lectureId)
  const [mode, setMode] = useState<Mode>('lesson')
  const [lessonId, setLessonId] = useState<number | null>(null)
  const [collapsed, setCollapsed] = useState<Record<number, boolean>>({})
  const [side, setSide] = useState(true)
  const [ackChanges, setAckChanges] = useState(false)
  const lessonStatus = useLessonStatus(lectureId)
  const rebuild = useRebuildLecture()
  const update = useUpdateLecture()
  const unitQuiz = useUnitQuiz()
  const cram = useCram()
  const attempt = useStartAttempt()
  const [quizMode, setQuizModeState] = useState(quizDefaults())

  usePageSettings(
    t('nav.lecture'),
    <div className="sm-set-group">
      {view.data && (
        <div className="sm-set-card">
          <div className="sm-set-row">
            <div>
              <div className="sm-set-title" id="lec-sched">
                {t('lecture.schedule')}
              </div>
              <div className="sm-set-sub">{t('lecture.scheduleHint')}</div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={view.data.lecture.schedule}
              aria-labelledby="lec-sched"
              className={`sm-switch ${view.data.lecture.schedule ? 'is-on' : ''}`}
              onClick={() =>
                update.mutate({ id: view.data!.lecture.id, schedule: !view.data!.lecture.schedule })
              }
            />
          </div>
        </div>
      )}
      <div className="sm-set-card">
        <div className="sm-set-title">{t('lecture.quizDefaults')}</div>
        <div className="sm-set-seg">
          {(['all_books', 'one_book'] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={quizMode.mode === m ? 'is-active' : ''}
              aria-pressed={quizMode.mode === m}
              onClick={() => {
                setQuizDefaults(m, quizMode.timer)
                setQuizModeState({ ...quizMode, mode: m })
              }}
            >
              {t(`quiz.mode.${m}`)}
            </button>
          ))}
        </div>
        <label className="sm-toggle-row mt-2">
          <span>{t('lecture.quizTimer')}</span>
          <input
            type="checkbox"
            className="sm-switch"
            checked={quizMode.timer}
            onChange={(e) => {
              setQuizDefaults(quizMode.mode, e.target.checked)
              setQuizModeState({ ...quizMode, timer: e.target.checked })
            }}
          />
        </label>
      </div>
    </div>,
    [view.data, quizMode],
  )

  const units = view.data?.units ?? []
  const allLessons = units.flatMap((u) => u.lessons.map((l) => ({ ...l, unit: u.unit })))
  const lesson =
    allLessons.find((l) => l.id === lessonId) ??
    allLessons.find((l) => l.status === 'todo') ??
    allLessons[0]

  useEffect(() => {
    setLessonId(null)
    setAckChanges(false)
  }, [lectureId])

  if (lectures.isPending) return <Loading />

  if (!lectureId) {
    return (
      <div className="lm-root items-center justify-center p-6">
        <div className="lm-q-card max-w-[420px] text-center">
          <h3 className="lm-serif m-0">{t('lecture.noneTitle')}</h3>
          <p className="lm-panel-sub">{t('lecture.noneHint')}</p>
          <button
            type="button"
            className="lm-btn-primary self-center"
            onClick={() => setCreating(true)}
          >
            <Plus size={13} aria-hidden /> {t('lecture.createFirst')}
          </button>
        </div>
        {creating && (
          <CreateLecture initialBook={search.get('book')} onClose={() => setCreating(false)} />
        )}
      </div>
    )
  }

  const done = allLessons.filter((l) => l.status === 'done').length
  const pct = allLessons.length ? Math.round((done / allLessons.length) * 100) : 0
  const lecture = view.data?.lecture
  const changes = !ackChanges && lecture ? lecture.changes : []

  async function startExam(examPromise: Promise<Model<'Exam'>>) {
    try {
      const exam = await examPromise
      const a = await attempt.mutateAsync(exam.id)
      navigate(`/exams/active?attempt=${a.id}`)
    } catch (e) {
      toast(errorText(t, e))
    }
  }

  return (
    <div className="lm-root">
      <aside className="lm-sidebar">
        <div className="lm-side-head">
          <h3 className="lm-side-title">{t('lecture.lectures')}</h3>
          <button
            type="button"
            className="lm-btn-primary px-2 py-1"
            onClick={() => setCreating(true)}
          >
            <Plus size={13} aria-hidden /> {t('lecture.new')}
          </button>
        </div>
        <label className="sm-visually-hidden" htmlFor="lec-pick">
          {t('lecture.lectures')}
        </label>
        <select
          id="lec-pick"
          className="lm-select"
          value={lectureId}
          onChange={(e) => navigate(`/lecture/${e.target.value}`)}
        >
          {(lectures.data ?? []).map((l) => (
            <option key={l.id} value={l.id}>
              {l.title}
            </option>
          ))}
        </select>
        <div className="lm-progress-wrap">
          <div className="lm-progress-meta">
            <span>{t('lecture.progress')}</span>
            <span>
              {done}/{allLessons.length} · {pct}%
            </span>
          </div>
          <div className="lm-progress-track">
            <div className="lm-progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>
        {view.data && view.data.gaps.length > 0 && (
          <div className="lm-hint-strip">
            <AlertTriangle size={12} aria-hidden />{' '}
            {t('lecture.gaps', { count: view.data.gaps.length })}
          </div>
        )}
        <div className="lm-tree">
          {view.isPending ? (
            <Loading />
          ) : (
            units.map((u, i) => {
              const closed = collapsed[u.unit.id]
              const uDone = u.lessons.filter((l) => l.status === 'done').length
              return (
                <div key={u.unit.id} className="lm-unit-box">
                  <button
                    type="button"
                    className="lm-unit-head w-full"
                    aria-expanded={!closed}
                    onClick={() => setCollapsed({ ...collapsed, [u.unit.id]: !closed })}
                  >
                    <span className="lm-unit-title">
                      {closed ? (
                        <ChevronRight size={13} aria-hidden />
                      ) : (
                        <ChevronDown size={13} aria-hidden />
                      )}
                      <span>{u.unit.title || t('lecture.unit', { n: i + 1 })}</span>
                    </span>
                    {u.done ? (
                      <span className="lm-badge-sage">{t('lecture.unitDone')}</span>
                    ) : (
                      <span className="text-[10.5px] font-semibold text-muted">
                        {uDone}/{u.lessons.length}
                      </span>
                    )}
                  </button>
                  {!closed && (
                    <>
                      <div className="lm-lesson-list">
                        {u.lessons.map((l) => (
                          <button
                            key={l.id}
                            type="button"
                            aria-current={mode === 'lesson' && lesson?.id === l.id}
                            className={`lm-lesson-item ${mode === 'lesson' && lesson?.id === l.id ? 'active' : ''}`}
                            onClick={() => {
                              setMode('lesson')
                              setLessonId(l.id)
                            }}
                          >
                            <span
                              className={`lm-lesson-check ${l.status === 'done' ? 'done' : ''}`}
                            >
                              {l.status === 'done' && <Check size={10} aria-hidden />}
                            </span>
                            <span className="lm-lesson-info">
                              <span className="lm-lesson-name">{l.title}</span>
                              <span className="lm-lesson-sub">
                                {l.changed && (
                                  <span className="lm-badge-amber">{t('lecture.updated')}</span>
                                )}
                                <span>{t('lecture.assets', { count: l.asset_ids.length })}</span>
                              </span>
                            </span>
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        className="lm-unit-quiz-btn"
                        disabled={unitQuiz.isPending || attempt.isPending}
                        onClick={() => void startExam(unitQuiz.mutateAsync(u.unit.id))}
                      >
                        <span className="inline-flex items-center gap-1.5">
                          <HelpCircle size={13} aria-hidden /> {t('lecture.unitQuiz')}
                        </span>
                        <span className={u.needs_practice ? 'lm-badge-rust' : 'lm-badge-terra'}>
                          {u.needs_practice ? t('lecture.needsPractice') : t('lecture.practice')}
                        </span>
                      </button>
                    </>
                  )}
                </div>
              )
            })
          )}
        </div>
      </aside>

      <section className="lm-stage">
        <div className="lm-stage-topbar">
          <div className="lm-seg" role="tablist">
            {(['lesson', 'guided', 'cram'] as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                className={`lm-seg-btn ${mode === m ? 'active' : ''}`}
                onClick={() => setMode(m)}
              >
                {t(`lecture.mode.${m}`)}
              </button>
            ))}
          </div>
          <div className="lm-mode-pills">
            {lecture && (
              <span className={lecture.scope === 'shared' ? 'lm-badge-terra' : 'lm-badge-sage'}>
                {t(`lecture.scope.${lecture.scope}`)}
              </span>
            )}
            <button
              type="button"
              className="lm-btn-ghost px-2 py-1 text-[11px]"
              disabled={rebuild.isPending}
              onClick={() =>
                lecture &&
                rebuild.mutate(lecture.id, { onSuccess: () => toast(t('lecture.rebuilt')) })
              }
            >
              <RefreshCw size={12} aria-hidden /> {t('lecture.rebuild')}
            </button>
            <button
              type="button"
              className="lm-btn-ghost px-2 py-1 text-[11px]"
              aria-expanded={side}
              onClick={() => setSide((s) => !s)}
            >
              {side ? t('lecture.hideQuiz') : t('lecture.showQuiz')}
            </button>
          </div>
        </div>
        {changes.length > 0 && (
          <div className="lm-diff-slim" role="status">
            <span className="truncate">{changes.join(' · ')}</span>
            <button type="button" className="lm-diff-ack" onClick={() => setAckChanges(true)}>
              {t('schedule.dismiss')}
            </button>
          </div>
        )}
        <div className="lm-stage-body">
          <div className="lm-stage-main">
            {mode === 'lesson' &&
              (lesson ? (
                <LessonReader
                  key={lesson.id}
                  lesson={lesson}
                  lectureBooks={lecture?.book_ids ?? []}
                  allLessons={allLessons}
                  onNext={(id) => setLessonId(id)}
                  onStatus={(id, status) => lessonStatus.mutate({ id, status })}
                />
              ) : (
                <Empty title={t('lecture.noLessons')} />
              ))}
            {mode === 'guided' && <Guided units={units.map((u) => u.unit)} />}
            {mode === 'cram' && lecture && (
              <Cram
                onStart={() => void startExam(cram.mutateAsync(lecture.id))}
                busy={attempt.isPending}
              />
            )}
          </div>
          {side && (
            <aside className="lm-ai-col" aria-label={t('lecture.quizGame')}>
              <div className="lm-ai-col-head">
                <div className="lm-panel-title">
                  <Zap size={13} aria-hidden /> {t('lecture.quizGame')}
                </div>
              </div>
              <div className="lm-ai-col-body">
                <QuizPanel
                  bookId={lecture?.book_ids.length === 1 ? lecture.book_ids[0] : undefined}
                />
              </div>
            </aside>
          )}
        </div>
      </section>
      {creating && (
        <CreateLecture initialBook={search.get('book')} onClose={() => setCreating(false)} />
      )}
    </div>
  )
}

function LessonReader({
  lesson,
  allLessons,
  onNext,
  onStatus,
}: {
  lesson: Model<'LectureLesson'> & { unit: Model<'LectureUnit'> }
  lectureBooks: number[]
  allLessons: { id: number }[]
  onNext: (id: number) => void
  onStatus: (id: number, status: 'todo' | 'done') => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const me = useMe()
  const explain = useExplainSpot()
  const assets = useQueries({
    queries: lesson.asset_ids.map((id) => ({
      queryKey: ['asset', id],
      queryFn: () => api<Asset>(`/assets/${id}`),
    })),
  })
  const [spot, setSpot] = useState<{ assetId: number; text: string } | null>(null)
  const [question, setQuestion] = useState('')
  const idx = allLessons.findIndex((l) => l.id === lesson.id)
  const next = allLessons[idx + 1]

  function onMouseUp(assetId: number) {
    const sel = window.getSelection()?.toString().trim()
    if (sel && sel.length > 2) setSpot({ assetId, text: sel.slice(0, 500) })
  }

  function ask(e: FormEvent) {
    e.preventDefault()
    if (!spot) return
    explain.mutate(
      {
        asset_id: spot.assetId,
        selection: spot.text,
        question: question.trim() || t('lecture.explainDefault'),
      },
      {
        onSuccess: () => {
          setSpot(null)
          setQuestion('')
          toast(t('lecture.explained'))
        },
        onError: (err) => toast(errorText(t, err)),
      },
    )
  }

  return (
    <div className="lm-reader-main">
      <div className="lm-lesson-header">
        <h2 className="lm-lesson-title">{lesson.title}</h2>
        <div className="lm-lesson-meta-bar">
          <span className="lm-meta-pill">{lesson.unit.title}</span>
          {lesson.changed && <span className="lm-badge-amber">{t('lecture.updated')}</span>}
        </div>
      </div>
      <p className="lm-panel-sub">{t('lecture.selectHint')}</p>
      <div className="lm-para-list">
        {assets.map((q, i) => {
          const a = q.data
          if (!a) return <Loading key={lesson.asset_ids[i]} />
          return (
            <div key={a.id} className="lm-para" onMouseUp={() => onMouseUp(a.id)}>
              <div className="lm-para-top">
                <span className="lm-meta-pill">
                  <BookOpen size={11} aria-hidden /> {a.title}
                </span>
                <button
                  type="button"
                  className="lm-explain-chip"
                  disabled={me.data?.ai_enabled === false}
                  onClick={() => setSpot({ assetId: a.id, text: a.title })}
                >
                  <Lightbulb size={11} aria-hidden /> {t('lecture.explainSpot')}
                </button>
              </div>
              <AssetBody asset={a} />
              {a.ai_notes.length > 0 && (
                <div className="mt-2 flex flex-col gap-1.5">
                  {a.ai_notes.map((n) => (
                    <div key={n.id} className="lm-ai-note">
                      {n.highlight && <div className="lm-ai-note-quote">“{n.highlight}”</div>}
                      <div className="lm-ai-note-text">
                        <Sparkles size={11} aria-hidden /> {n.text}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>
      {spot && (
        <form className="lm-q-card mt-3" onSubmit={ask}>
          <div className="flex items-center justify-between">
            <strong className="text-xs">{t('lecture.explainTitle')}</strong>
            <button
              type="button"
              className="lm-btn-ghost px-1.5 py-0.5"
              aria-label={t('common.close')}
              onClick={() => setSpot(null)}
            >
              <X size={12} aria-hidden />
            </button>
          </div>
          <div className="lm-ai-note-quote">“{spot.text}”</div>
          <label className="sm-visually-hidden" htmlFor="explain-q">
            {t('lecture.explainQuestion')}
          </label>
          <input
            id="explain-q"
            className="lm-input"
            placeholder={t('lecture.explainQuestion')}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button type="submit" className="lm-btn-primary self-end" disabled={explain.isPending}>
            {explain.isPending ? t('butler.thinking') : t('lecture.explainAsk')}
          </button>
        </form>
      )}
      <div className="lm-lesson-footer">
        {next ? (
          <button type="button" className="lm-btn-ghost" onClick={() => onNext(next.id)}>
            {t('lecture.next')} →
          </button>
        ) : (
          <span />
        )}
        {lesson.status === 'done' ? (
          <button type="button" className="lm-link-btn" onClick={() => onStatus(lesson.id, 'todo')}>
            {t('common.undo')}
          </button>
        ) : (
          <button type="button" className="lm-btn-sage" onClick={() => onStatus(lesson.id, 'done')}>
            <Check size={12} aria-hidden /> {t('lecture.done')}
          </button>
        )}
      </div>
    </div>
  )
}

/** Read-only view of an asset inside a lesson. */
function AssetBody({ asset }: { asset: Asset }) {
  const { t } = useTranslation()
  const c = asset.content
  switch (c.format) {
    case 'text':
      return <MarkdownView text={c.markdown} />
    case 'quiz':
      return (
        <ol className="list-decimal pl-5 text-[13px]">
          {(c.items ?? []).map((it, i) => (
            <li key={i}>
              {it.question}
              <details className="text-xs text-ink-2">
                <summary className="cursor-pointer">{t('studio.answer')}</summary>
                {it.answer}
              </details>
            </li>
          ))}
        </ol>
      )
    case 'flashcard':
      return (
        <div className="grid gap-2 sm:grid-cols-2">
          {(c.cards ?? []).map((card, i) => (
            <details key={i} className="lm-q-card">
              <summary className="cursor-pointer font-bold">{card.front}</summary>
              <div className="text-xs">{card.back}</div>
            </details>
          ))}
        </div>
      )
    case 'comparison':
      return (
        <div
          className="grid gap-2"
          style={{ gridTemplateColumns: `repeat(${(c.panels ?? []).length || 1}, minmax(0,1fr))` }}
        >
          {(c.panels ?? []).map((p, i) => (
            <div key={i} className="lm-q-card">
              <strong>{p.title}</strong>
              <ul className="list-disc pl-4 text-xs">
                {(p.details ?? []).map((d, j) => (
                  <li key={j}>{d}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )
    case 'image':
      return (
        <div>
          {c.file_id && (
            <img
              src={`/api/v1/files/${c.file_id}/download?inline=true`}
              alt={asset.title}
              className="max-h-72 rounded-lg"
            />
          )}
          {c.ocr_text && (
            <p className="mt-1 text-xs whitespace-pre-wrap text-ink-2">{c.ocr_text}</p>
          )}
        </div>
      )
    case 'video':
      return c.url ? (
        <a className="lm-link-btn" href={c.url} target="_blank" rel="noreferrer noopener">
          {t('studio.openVideo')} ↗
        </a>
      ) : null
    case 'links':
      return (
        <ul className="list-disc pl-5 text-[13px]">
          {(c.links ?? []).map((l, i) => (
            <li key={i}>
              <a
                className="text-accent-strong underline"
                href={l.url}
                target="_blank"
                rel="noreferrer noopener"
              >
                {l.title || l.url}
              </a>
            </li>
          ))}
        </ul>
      )
  }
}

/** Guided solving (A12): one unit-quiz question at a time, with step hints that end in the
 *  answer. Hints come from rules first and AI only when needed (by_ai is shown). */
function Guided({ units }: { units: Model<'LectureUnit'>[] }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const unitQuiz = useUnitQuiz()
  const hint = useGuidedHint()
  const [unitId, setUnitId] = useState<number | null>(units[0]?.id ?? null)
  const [examId, setExamId] = useState<number | null>(null)
  const [qIndex, setQIndex] = useState(0)
  const [steps, setSteps] = useState<Model<'GuidedHint'>[]>([])
  const questions = useQuery({
    queryKey: ['exam', examId, 'questions'],
    queryFn: () => api<Model<'QuestionReview'>[]>(`/exams/${examId}/questions`),
    enabled: examId !== null,
  })
  const q = questions.data?.[qIndex]

  useEffect(() => setSteps([]), [q?.id])

  if (units.length === 0) return <Empty title={t('lecture.noLessons')} />

  return (
    <div className="lm-reader-main">
      <div className="lm-field">
        <label className="lm-field-label" htmlFor="guided-unit">
          {t('lecture.guidedUnit')}
        </label>
        <div className="flex gap-2">
          <select
            id="guided-unit"
            className="lm-select flex-1"
            value={unitId ?? ''}
            onChange={(e) => setUnitId(Number(e.target.value))}
          >
            {units.map((u) => (
              <option key={u.id} value={u.id}>
                {u.title}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="lm-btn-primary"
            disabled={!unitId || unitQuiz.isPending}
            onClick={() =>
              unitId &&
              unitQuiz.mutate(unitId, {
                onSuccess: (e) => {
                  setExamId(e.id)
                  setQIndex(0)
                },
                onError: (err) => toast(errorText(t, err)),
              })
            }
          >
            {t('lecture.guidedLoad')}
          </button>
        </div>
      </div>
      {questions.isFetching && <Loading />}
      {q && (
        <>
          <div className="lm-problem-box">
            <div className="lm-step-label">
              {t('lecture.guidedProblem', { n: qIndex + 1, total: questions.data!.length })}
            </div>
            <div className="lm-q-text">{q.text}</div>
            {q.options.length > 0 && (
              <ul className="mt-1 list-[upper-alpha] pl-5 text-xs">
                {q.options.map((o, i) => (
                  <li key={i}>{o}</li>
                ))}
              </ul>
            )}
          </div>
          {steps.map((s) => (
            <div key={s.step} className="lm-step-card">
              <div className="lm-step-label">
                {t('lecture.step', { n: s.step })}{' '}
                {s.by_ai && <span className="lm-badge-terra">AI</span>}
              </div>
              <div className="text-[13px]">{s.text}</div>
            </div>
          ))}
          <div className="lm-step-controls">
            {!steps.at(-1)?.final && (
              <button
                type="button"
                className="lm-btn-primary"
                disabled={hint.isPending}
                onClick={() =>
                  hint.mutate(
                    { question_id: q.id, step: steps.length + 1 },
                    {
                      onSuccess: (h) => setSteps([...steps, h]),
                      onError: (err) => toast(errorText(t, err)),
                    },
                  )
                }
              >
                <Lightbulb size={12} aria-hidden />{' '}
                {steps.length === 0 ? t('lecture.firstHint') : t('lecture.nextHint')}
              </button>
            )}
            {qIndex + 1 < (questions.data?.length ?? 0) && (
              <button type="button" className="lm-btn-ghost" onClick={() => setQIndex(qIndex + 1)}>
                {t('lecture.nextProblem')} →
              </button>
            )}
          </div>
        </>
      )}
    </div>
  )
}

function Cram({ onStart, busy }: { onStart: () => void; busy: boolean }) {
  const { t } = useTranslation()
  return (
    <div className="lm-reader-main">
      <div className="lm-q-card">
        <h3 className="lm-serif m-0">{t('lecture.cramTitle')}</h3>
        <p className="lm-panel-sub">{t('lecture.cramHint')}</p>
        <button
          type="button"
          className="lm-btn-primary self-start"
          disabled={busy}
          onClick={onStart}
        >
          <Zap size={13} aria-hidden /> {t('lecture.cramStart')}
        </button>
      </div>
    </div>
  )
}

function CreateLecture({
  initialBook,
  onClose,
}: {
  initialBook: string | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const cards = useBookCards()
  const create = useCreateLecture()
  const [picked, setPicked] = useState<number[]>(initialBook ? [Number(initialBook)] : [])
  const [title, setTitle] = useState('')
  const [scope, setScope] = useState<'personal' | 'shared'>('personal')
  const byCourse = useMemo(() => {
    const m = new Map<string, typeof cards.data>()
    for (const c of cards.data ?? []) m.set(c.course_name, [...(m.get(c.course_name) ?? []), c])
    return [...m.entries()]
  }, [cards.data])

  function submit(e: FormEvent) {
    e.preventDefault()
    create.mutate(
      { book_ids: picked, title: title.trim() || null, scope },
      {
        onSuccess: (l) => {
          onClose()
          navigate(`/lecture/${l.lecture.id}`)
          toast(t('lecture.created'))
        },
        onError: (err) => toast(errorText(t, err)),
      },
    )
  }

  return (
    <div className="lm-modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <form
        className="lm-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="lec-create-title"
        onSubmit={submit}
      >
        <h3 className="lm-serif m-0" id="lec-create-title">
          {t('lecture.createTitle')}
        </h3>
        <p className="lm-panel-sub">{t('lecture.createHint')}</p>
        <div className="lm-field">
          <label className="lm-field-label" htmlFor="lec-title">
            {t('lecture.title')}
          </label>
          <input
            id="lec-title"
            className="lm-input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t('lecture.titleHint')}
          />
        </div>
        <div className="lm-book-checklist" role="group" aria-label={t('lecture.books')}>
          {byCourse.map(([course, list]) => (
            <div key={course}>
              <div className="lm-field-label">{course}</div>
              {(list ?? []).map((c) => (
                <label key={c.book.id} className="lm-book-check-item">
                  <input
                    type="checkbox"
                    checked={picked.includes(c.book.id)}
                    onChange={(e) =>
                      setPicked(
                        e.target.checked
                          ? [...picked, c.book.id]
                          : picked.filter((x) => x !== c.book.id),
                      )
                    }
                  />
                  {c.book.name}
                </label>
              ))}
            </div>
          ))}
        </div>
        <div className="lm-field">
          <span className="lm-field-label">{t('lecture.scopeLabel')}</span>
          <div className="lm-seg">
            {(['personal', 'shared'] as const).map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={scope === s}
                className={`lm-seg-btn ${scope === s ? 'active' : ''}`}
                onClick={() => setScope(s)}
              >
                {t(`lecture.scope.${s}`)}
              </button>
            ))}
          </div>
        </div>
        <div className="flex justify-end gap-2">
          <button type="button" className="lm-btn-ghost" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button
            type="submit"
            className="lm-btn-primary"
            disabled={picked.length === 0 || create.isPending}
          >
            {create.isPending ? t('lecture.building') : t('lecture.create')}
          </button>
        </div>
      </form>
    </div>
  )
}
