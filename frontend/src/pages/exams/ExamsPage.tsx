import { Check, FileText, Flag, HelpCircle, Sparkles, Star } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import type { Model } from '../../api/client'
import { useAssets } from '../../api/hooks/assets'
import { useBookCards, useCourses } from '../../api/hooks/books'
import {
  useAttemptQuestions,
  useAttempts,
  useCreateExam,
  useExams,
  useFeltLevel,
  useReport,
  useResult,
  useSaveAnswer,
  useSource,
  useStartExam,
  useSubmitAttempt,
  useWeakExam,
  useWhy,
} from '../../api/hooks/exams'
import { usePageSettings, useShell } from '../../app/shellContext'
import { Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import '../../styles/modules/exam.css'

type Tab = 'build' | 'active' | 'history'
type QType = Model<'QuestionType'>
const TYPES: QType[] = ['multiple_choice', 'fill_blank', 'true_false', 'short_answer', 'essay']
const PREF_KEY = 'studymate.exam.defaults'

type Defaults = { count: number; types: QType[]; timeLimit: number | null }
function loadDefaults(): Defaults {
  try {
    return {
      count: 10,
      types: ['multiple_choice', 'true_false', 'short_answer'],
      timeLimit: null,
      ...JSON.parse(localStorage.getItem(PREF_KEY) ?? '{}'),
    }
  } catch {
    return { count: 10, types: ['multiple_choice', 'true_false', 'short_answer'], timeLimit: null }
  }
}

/** Exams (EXM): build a personalized exam from Books, take it with certainty marks, and read
 *  the rules-first grading with sources, "why", disputes and the felt-difficulty blend. */
export default function ExamsPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { tab: tabParam } = useParams()
  const [search] = useSearchParams()
  const tab: Tab = tabParam === 'active' || tabParam === 'history' ? tabParam : 'build'
  const [defaults, setDefaults] = useState(loadDefaults)
  const attemptId = search.get('attempt') ? Number(search.get('attempt')) : null

  usePageSettings(
    t('nav.exams'),
    <div className="sm-set-group">
      <div className="sm-set-card">
        <label className="sm-set-title" htmlFor="ex-def-count">
          {t('exams.defCount')}: {defaults.count}
        </label>
        <input
          id="ex-def-count"
          type="range"
          className="sm-exam-range w-full"
          min={5}
          max={50}
          step={5}
          value={defaults.count}
          onChange={(e) => save({ ...defaults, count: Number(e.target.value) })}
        />
      </div>
      <div className="sm-set-card">
        <div className="sm-set-title">{t('exams.defTypes')}</div>
        <div className="sm-exam-pills mt-1.5">
          {TYPES.map((ty) => {
            const on = defaults.types.includes(ty)
            return (
              <button
                key={ty}
                type="button"
                aria-pressed={on}
                className={`sm-exam-pill ${on ? 'active' : ''}`}
                onClick={() =>
                  save({
                    ...defaults,
                    types: on ? defaults.types.filter((x) => x !== ty) : [...defaults.types, ty],
                  })
                }
              >
                {t(`qtype.${ty}`)}
              </button>
            )
          })}
        </div>
      </div>
      <div className="sm-set-card">
        <label className="sm-set-title" htmlFor="ex-def-time">
          {t('exams.defTime')}
        </label>
        <select
          id="ex-def-time"
          className="sm-exam-select mt-1.5"
          value={defaults.timeLimit ?? ''}
          onChange={(e) =>
            save({ ...defaults, timeLimit: e.target.value ? Number(e.target.value) : null })
          }
        >
          <option value="">{t('exams.noLimit')}</option>
          {[10, 15, 20, 30, 45, 60, 90].map((m) => (
            <option key={m} value={m}>
              {t('common.minutes', { count: m })}
            </option>
          ))}
        </select>
      </div>
    </div>,
    [defaults],
  )

  function save(d: Defaults) {
    setDefaults(d)
    localStorage.setItem(PREF_KEY, JSON.stringify(d))
  }

  return (
    <div className="sm-exam-wrap">
      <div className="sm-exam-tabs" role="tablist">
        {(['build', 'active', 'history'] as Tab[]).map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            className={`sm-exam-tab ${tab === k ? 'active' : ''}`}
            onClick={() => navigate(k === 'build' ? '/exams' : `/exams/${k}`)}
          >
            {k === 'build' ? (
              <Sparkles size={13} aria-hidden />
            ) : k === 'active' ? (
              <HelpCircle size={13} aria-hidden />
            ) : (
              <Check size={13} aria-hidden />
            )}{' '}
            {t(`exams.tab.${k}`)}
          </button>
        ))}
      </div>
      {tab === 'build' && (
        <BuildTab
          defaults={defaults}
          courseParam={search.get('course')}
          weak={search.get('weak') === '1'}
        />
      )}
      {tab === 'active' && <ActiveTab attemptId={attemptId} />}
      {tab === 'history' && <HistoryTab attemptId={attemptId} />}
    </div>
  )
}

function BuildTab({
  defaults,
  courseParam,
  weak,
}: {
  defaults: Defaults
  courseParam: string | null
  weak: boolean
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const cards = useBookCards()
  const courses = useCourses()
  const create = useCreateExam()
  const weakExam = useWeakExam()
  const start = useStartExam()
  const [scope, setScope] = useState<'one' | 'many' | 'course' | 'assets'>(
    courseParam ? 'course' : 'one',
  )
  const [book, setBook] = useState<number | ''>('')
  const [books, setBooks] = useState<number[]>([])
  const [course, setCourse] = useState<number | ''>(courseParam ? Number(courseParam) : '')
  const [assetIds, setAssetIds] = useState<number[]>([])
  const [count, setCount] = useState(defaults.count)
  const [types, setTypes] = useState<QType[]>(defaults.types)
  const [difficulty, setDifficulty] = useState<Model<'Difficulty'>>('medium')
  const [level, setLevel] = useState(3)
  const [focusWeak, setFocusWeak] = useState(weak)
  const assets = useAssets(Number(book) || 0)

  useEffect(() => {
    if (book === '' && cards.data?.[0]) setBook(cards.data[0].book.id)
  }, [cards.data, book])

  const sources = useMemo(() => {
    if (scope === 'one')
      return {
        source_book_ids: book === '' ? [] : [Number(book)],
        source_asset_ids: [],
        whole_course: false,
        course_id: null,
      }
    if (scope === 'many')
      return { source_book_ids: books, source_asset_ids: [], whole_course: false, course_id: null }
    if (scope === 'course')
      return {
        source_book_ids: [],
        source_asset_ids: [],
        whole_course: true,
        course_id: course === '' ? null : Number(course),
      }
    return { source_book_ids: [], source_asset_ids: assetIds, whole_course: false, course_id: null }
  }, [scope, book, books, course, assetIds])

  const ready =
    (sources.source_book_ids.length > 0 ||
      sources.source_asset_ids.length > 0 ||
      (sources.whole_course && sources.course_id !== null)) &&
    types.length > 0
  const starValue = Math.round(count * (0.6 + level * 0.28))

  async function go() {
    try {
      const title =
        scope === 'course'
          ? t('exams.titleCourse', { name: courses.data?.find((c) => c.id === course)?.name ?? '' })
          : t('exams.titleBooks', {
              name:
                cards.data?.find((c) => c.book.id === (sources.source_book_ids[0] ?? -1))?.book
                  .name ?? t('exams.selected'),
            })
      const exam = await create.mutateAsync({
        title,
        topic: null,
        source_file_ids: [],
        ...sources,
        settings: {
          num_questions: count,
          types,
          difficulty,
          time_limit_min: defaults.timeLimit,
          target_level: level,
          personalized: focusWeak,
        },
      })
      const a = await start.mutateAsync({ examId: exam.id, mode: 'practice' })
      navigate(`/exams/active?attempt=${a.id}`)
    } catch (e) {
      toast(errorText(t, e))
    }
  }

  async function goWeak() {
    try {
      const exam = await weakExam.mutateAsync({
        title: t('exams.weakTitle'),
        course_id: course === '' ? null : Number(course),
        num_questions: count,
      })
      const a = await start.mutateAsync({ examId: exam.id, mode: 'practice' })
      navigate(`/exams/active?attempt=${a.id}`)
    } catch (e) {
      toast(errorText(t, e))
    }
  }

  const busy = create.isPending || start.isPending || weakExam.isPending

  return (
    <div className="sm-exam-grid">
      <div className="sm-exam-card">
        <h2 className="sm-exam-h2 serif-display">{t('exams.buildTitle')}</h2>
        <div className="sm-exam-label">{t('exams.scope')}</div>
        <div className="sm-exam-pills" role="radiogroup">
          {(['one', 'many', 'course', 'assets'] as const).map((s) => (
            <button
              key={s}
              type="button"
              role="radio"
              aria-checked={scope === s}
              className={`sm-exam-pill ${scope === s ? 'active' : ''}`}
              onClick={() => setScope(s)}
            >
              {t(`exams.scopes.${s}`)}
            </button>
          ))}
        </div>
        {(scope === 'one' || scope === 'assets') && (
          <select
            className="sm-exam-select"
            aria-label={t('ingest.targetBook')}
            value={book}
            onChange={(e) => setBook(Number(e.target.value))}
          >
            {(cards.data ?? []).map((c) => (
              <option key={c.book.id} value={c.book.id}>
                {c.book.name} ({c.course_name})
              </option>
            ))}
          </select>
        )}
        {scope === 'many' && (
          <div className="sm-exam-checklist">
            {(cards.data ?? []).map((c) => (
              <label key={c.book.id} className="sm-exam-checkrow">
                <span>
                  {c.book.name} <span className="sm-exam-muted">({c.course_name})</span>
                </span>
                <input
                  type="checkbox"
                  checked={books.includes(c.book.id)}
                  onChange={(e) =>
                    setBooks(
                      e.target.checked
                        ? [...books, c.book.id]
                        : books.filter((x) => x !== c.book.id),
                    )
                  }
                />
              </label>
            ))}
          </div>
        )}
        {scope === 'course' && (
          <select
            className="sm-exam-select"
            aria-label={t('nav.courses')}
            value={course}
            onChange={(e) => setCourse(Number(e.target.value))}
          >
            <option value="">{t('exams.pickCourse')}</option>
            {(courses.data ?? [])
              .filter((c) => !c.unsorted)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} — {c.name}
                </option>
              ))}
          </select>
        )}
        {scope === 'assets' && (
          <div className="sm-exam-checklist">
            {(assets.data ?? []).map((a) => (
              <label key={a.id} className="sm-exam-checkrow">
                <span>{a.title}</span>
                <input
                  type="checkbox"
                  checked={assetIds.includes(a.id)}
                  onChange={(e) =>
                    setAssetIds(
                      e.target.checked ? [...assetIds, a.id] : assetIds.filter((x) => x !== a.id),
                    )
                  }
                />
              </label>
            ))}
          </div>
        )}

        <div className="sm-exam-label mt-3 flex justify-between">
          <label htmlFor="ex-count">{t('exams.count')}</label>
          <span className="text-accent-strong">{t('exams.questions', { count })}</span>
        </div>
        <div className="sm-exam-range-wrap">
          <input
            id="ex-count"
            type="range"
            className="sm-exam-range w-full"
            min={5}
            max={50}
            step={1}
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          />
        </div>

        <div className="sm-exam-label mt-3">{t('exams.formats')}</div>
        <div className="sm-exam-pills">
          {TYPES.map((ty) => {
            const on = types.includes(ty)
            return (
              <button
                key={ty}
                type="button"
                aria-pressed={on}
                className={`sm-exam-pill ${on ? 'active' : ''}`}
                onClick={() => setTypes(on ? types.filter((x) => x !== ty) : [...types, ty])}
              >
                {t(`qtype.${ty}`)}
              </button>
            )
          })}
        </div>
        <label className="sm-exam-checkrow mt-2">
          <span>{t('exams.focusWeak')}</span>
          <input
            type="checkbox"
            checked={focusWeak}
            onChange={(e) => setFocusWeak(e.target.checked)}
          />
        </label>
      </div>

      <div className="sm-exam-card">
        <h3 className="sm-exam-h3 serif-display">{t('exams.difficultyTitle')}</h3>
        <div className="sm-exam-label">{t('exams.difficulty')}</div>
        <div className="sm-exam-pills" role="radiogroup">
          {(['easy', 'medium', 'hard', 'mixed'] as const).map((d) => (
            <button
              key={d}
              type="button"
              role="radio"
              aria-checked={difficulty === d}
              className={`sm-exam-pill ${difficulty === d ? 'active' : ''}`}
              onClick={() => setDifficulty(d)}
            >
              {t(`exams.diff.${d}`)}
            </button>
          ))}
        </div>
        <div className="sm-exam-label mt-3">{t('exams.target')}</div>
        <div className="sm-exam-stars" role="radiogroup">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={level === n}
              className={`sm-exam-starbtn ${level === n ? 'active' : ''}`}
              onClick={() => setLevel(n)}
            >
              {n} ★
            </button>
          ))}
        </div>
        <div className="sm-exam-inset mt-3 flex items-center justify-between">
          <span className="sm-exam-muted">{t('exams.starValue')}</span>
          <span className="sm-exam-starval">
            <Star size={12} aria-hidden /> {t('exams.worth', { n: starValue })}
          </span>
        </div>
        <button
          type="button"
          className="sm-exam-btn mt-3 w-full justify-center"
          disabled={!ready || busy}
          onClick={() => void go()}
        >
          <Sparkles size={13} aria-hidden /> {busy ? t('exams.generating') : t('exams.start')}
        </button>
        <button
          type="button"
          className="sm-exam-btn secondary mt-2 w-full justify-center"
          disabled={busy}
          onClick={() => void goWeak()}
        >
          {t('exams.weakStart')}
        </button>
      </div>
    </div>
  )
}

function ActiveTab({ attemptId }: { attemptId: number | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const questions = useAttemptQuestions(attemptId)
  const saveAnswer = useSaveAnswer(attemptId)
  const submit = useSubmitAttempt()
  const [idx, setIdx] = useState(0)
  const [answers, setAnswers] = useState<
    Record<number, { answer: string; certainty: Model<'Certainty'> | null }>
  >({})
  const [shown, setShown] = useState(Date.now())

  useEffect(() => setShown(Date.now()), [idx])

  if (!attemptId) {
    return (
      <div className="sm-exam-card p-8 text-center">
        <h3 className="sm-exam-h3 serif-display">{t('exams.noActive')}</h3>
        <p className="sm-exam-muted mb-3.5">{t('exams.noActiveHint')}</p>
        <button type="button" className="sm-exam-btn" onClick={() => navigate('/exams')}>
          {t('exams.goBuild')}
        </button>
      </div>
    )
  }
  if (questions.isPending) return <Loading />
  const list = questions.data ?? []
  const q = list[idx]
  if (!q) return <div className="sm-exam-card">{t('exams.empty')}</div>
  const a = answers[q.id] ?? { answer: '', certainty: null }
  const missing = list.filter((x) => !answers[x.id]?.certainty).length

  function set(next: { answer?: string; certainty?: Model<'Certainty'> | null }) {
    const merged = { ...a, ...next }
    setAnswers({ ...answers, [q.id]: merged })
    if (merged.answer || merged.certainty) {
      saveAnswer.mutate({
        question_id: q.id,
        answer: merged.answer,
        flagged: false,
        sure: merged.certainty === 'sure',
        certainty: merged.certainty,
        time_ms: Date.now() - shown,
      })
    }
  }

  async function finish() {
    try {
      const unset = list.filter((x) => !answers[x.id]?.certainty)
      for (const x of unset) {
        await saveAnswer.mutateAsync({
          question_id: x.id,
          answer: answers[x.id]?.answer ?? '',
          flagged: false,
          sure: false,
          certainty: 'dont_know',
          time_ms: null,
        })
      }
      await submit.mutateAsync(attemptId!)
      navigate(`/exams/history?attempt=${attemptId}`)
    } catch (e) {
      toast(errorText(t, e))
    }
  }

  const opts = q.type === 'true_false' && q.options.length === 0 ? ['True', 'False'] : q.options

  return (
    <div className="sm-exam-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2.5">
        <div>
          <h2 className="sm-exam-h2 serif-display">{t('exams.activeTitle')}</h2>
          <span className="sm-exam-muted">
            {q.topic} • {t('exams.qOf', { n: idx + 1, total: list.length })}
          </span>
        </div>
      </div>
      <div className="sm-exam-qnav">
        {list.map((x, i) => (
          <button
            key={x.id}
            type="button"
            aria-label={t('exams.goTo', { n: i + 1 })}
            aria-current={i === idx}
            className={`sm-exam-qdot ${i === idx ? 'current' : answers[x.id]?.certainty ? 'answered' : ''}`}
            onClick={() => setIdx(i)}
          >
            {i + 1}
          </button>
        ))}
      </div>
      <div className="sm-exam-inset bg-surface-2">
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          <span className="sm-exam-pill active">{t(`qtype.${q.type}`)}</span>
        </div>
        <div className="mb-3 text-sm font-semibold text-ink">{q.text}</div>
        {opts.length > 0 ? (
          <div role="radiogroup" aria-label={t('quiz.options')}>
            {opts.map((o, i) => (
              <button
                key={i}
                type="button"
                role="radio"
                aria-checked={a.answer === o}
                className={`sm-exam-opt w-full text-left ${a.answer === o ? 'selected' : ''}`}
                onClick={() => set({ answer: o })}
              >
                <span className="inline-flex size-[22px] items-center justify-center rounded-full border border-accent-strong text-[11px] font-bold">
                  {String.fromCharCode(65 + i)}
                </span>
                <span>{o}</span>
              </button>
            ))}
          </div>
        ) : q.type === 'essay' ? (
          <textarea
            className="sm-exam-textarea"
            rows={5}
            aria-label={t('quiz.yourAnswer')}
            value={a.answer}
            onChange={(e) => setAnswers({ ...answers, [q.id]: { ...a, answer: e.target.value } })}
            onBlur={() => set({})}
          />
        ) : (
          <input
            className="sm-exam-input"
            aria-label={t('quiz.yourAnswer')}
            value={a.answer}
            onChange={(e) => setAnswers({ ...answers, [q.id]: { ...a, answer: e.target.value } })}
            onBlur={() => set({})}
          />
        )}
        <div className="sm-exam-certainty" role="radiogroup" aria-label={t('quiz.certainty')}>
          <span className="sm-exam-label m-0 mr-1">{t('exams.certainty')}</span>
          {(['sure', 'not_sure', 'dont_know'] as const).map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={a.certainty === c}
              className={`sm-exam-pill ${a.certainty === c ? (c === 'sure' ? 'sage' : c === 'not_sure' ? 'amber' : 'active') : ''}`}
              onClick={() => set({ certainty: c })}
            >
              {a.certainty === c && <Check size={11} aria-hidden />} {t(`quiz.cert.${c}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex gap-2">
          <button
            type="button"
            className="sm-exam-btn secondary"
            disabled={idx === 0}
            onClick={() => setIdx(idx - 1)}
          >
            ← {t('exams.prev')}
          </button>
          <button
            type="button"
            className="sm-exam-btn secondary"
            disabled={idx >= list.length - 1}
            onClick={() => setIdx(idx + 1)}
          >
            {t('exams.next')} →
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {missing > 0 && (
            <span className="sm-exam-muted">{t('exams.unsetNote', { count: missing })}</span>
          )}
          <button
            type="button"
            className="sm-exam-btn sage"
            disabled={submit.isPending}
            onClick={() => void finish()}
          >
            <Check size={13} aria-hidden />{' '}
            {submit.isPending ? t('exams.grading') : t('exams.submit')}
          </button>
        </div>
      </div>
    </div>
  )
}

function HistoryTab({ attemptId }: { attemptId: number | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const attempts = useAttempts()
  const exams = useExams()
  const submitted = (attempts.data ?? []).filter((a) => a.submitted_at).sort((a, b) => b.id - a.id)
  const current = attemptId ?? submitted[0]?.id ?? null
  const result = useResult(current)

  if (attempts.isPending) return <Loading />
  if (!current) {
    return (
      <div className="sm-exam-card p-8 text-center">
        <h3 className="sm-exam-h3 serif-display">{t('exams.noResults')}</h3>
        <p className="sm-exam-muted mb-3.5">{t('exams.noResultsHint')}</p>
        <button type="button" className="sm-exam-btn" onClick={() => navigate('/exams')}>
          {t('exams.goBuild')}
        </button>
      </div>
    )
  }
  return (
    <>
      {result.isPending ? (
        <Loading />
      ) : (
        result.data && (
          <ResultView
            result={result.data}
            exam={exams.data?.find((e) => e.id === result.data!.attempt.exam_id)}
          />
        )
      )}
      {submitted.length > 1 && (
        <div className="sm-exam-card">
          <h3 className="sm-exam-h3 serif-display">{t('exams.history')}</h3>
          <div className="flex flex-col gap-1.5">
            {submitted.map((a) => (
              <button
                key={a.id}
                type="button"
                className="sm-exam-checkrow w-full text-left"
                aria-current={a.id === current}
                onClick={() => navigate(`/exams/history?attempt=${a.id}`)}
              >
                <span>
                  <strong>
                    {exams.data?.find((e) => e.id === a.exam_id)?.title ?? t('exams.exam')}
                  </strong>{' '}
                  <span className="sm-exam-muted">
                    • {new Date(a.submitted_at!).toLocaleString()}
                  </span>
                </span>
                <span className={`sm-exam-pill ${(a.score ?? 0) >= 70 ? 'sage' : 'amber'}`}>
                  {Math.round(a.score ?? 0)}%
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

function ResultView({
  result,
  exam,
}: {
  result: Model<'AttemptResult'>
  exam: Model<'Exam'> | undefined
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { toast } = useShell()
  const felt = useFeltLevel()
  const why = useWhy()
  const report = useReport()
  const [sourceFor, setSourceFor] = useState<number | null>(null)
  const [whyFor, setWhyFor] = useState<Record<number, string>>({})
  const source = useSource(sourceFor)
  const score = Math.round(result.attempt.score ?? 0)
  const weakest = [...result.topic_scores].sort(
    (a, b) => a.correct / Math.max(1, a.total) - b.correct / Math.max(1, b.total),
  )[0]

  return (
    <>
      <div className="sm-exam-card">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <span className="sm-exam-pill sage mb-1.5">
              <Check size={11} aria-hidden /> {t('exams.graded')}
            </span>
            <h2 className="sm-exam-h2 serif-display">{exam?.title ?? t('exams.exam')}</h2>
            <span className="sm-exam-muted">
              {result.attempt.submitted_at &&
                new Date(result.attempt.submitted_at).toLocaleString()}{' '}
              • {t('exams.timeTaken', { m: Math.round(result.time_taken_s / 60) })}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="sm-exam-inset min-w-[86px] px-3 py-2 text-center">
              <div className="text-xl font-bold text-ink">{score}%</div>
              <div className="sm-exam-muted">{t('exams.score')}</div>
            </div>
            {exam?.star_value != null && (
              <div className="sm-exam-inset min-w-[96px] border-warn bg-warn-soft px-3 py-2 text-center">
                <div className="text-xl font-bold text-warn">{Math.round(exam.star_value)} ★</div>
                <div className="sm-exam-muted">{t('exams.starMax')}</div>
              </div>
            )}
          </div>
        </div>
        {exam && (
          <div className="sm-exam-inset mt-3.5 flex flex-wrap items-center justify-between gap-2.5">
            <div>
              <strong>{t('exams.felt')}</strong>
              <div className="sm-exam-muted">{t('exams.feltHint')}</div>
            </div>
            <div
              className="sm-exam-stars min-w-[210px]"
              role="radiogroup"
              aria-label={t('exams.felt')}
            >
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  role="radio"
                  aria-checked={exam.felt_level === n}
                  className={`sm-exam-starbtn ${exam.felt_level === n ? 'active' : ''}`}
                  onClick={() =>
                    felt.mutate(
                      { examId: exam.id, level: n },
                      { onSuccess: () => toast(t('exams.feltSaved')) },
                    )
                  }
                >
                  {n}★
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="mt-3 flex flex-wrap gap-2 text-xs text-ink-2">
          <span className="sm-exam-pill sage">
            {t('exams.sureRight', { n: result.certainty.sure_right })}
          </span>
          <span className="sm-exam-pill rust">
            {t('exams.sureWrong', { n: result.certainty.sure_wrong })}
          </span>
          <span className="sm-exam-pill amber">
            {t('exams.guessRight', { n: result.certainty.guess_right })}
          </span>
        </div>
      </div>

      {weakest && weakest.correct < weakest.total && (
        <div className="sm-exam-weak-card">
          <div className="min-w-60 flex-1">
            <div className="mb-0.5 flex items-center gap-1.5 font-bold text-warn">
              <Sparkles size={13} aria-hidden /> {t('exams.weakTrigger')}
            </div>
            <div className="font-semibold text-ink">
              {t('exams.weakText', { topic: weakest.topic })}
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              className="sm-exam-btn secondary"
              onClick={() => navigate('/schedule')}
            >
              {t('dashboard.openSchedule')}
            </button>
          </div>
        </div>
      )}

      <div className="sm-exam-card">
        <h3 className="sm-exam-h3 serif-display">{t('exams.review')}</h3>
        <div className="flex flex-col gap-2.5">
          {result.questions.map((q, i) => {
            const ans = result.attempt.answers.find((x) => x.question_id === q.id)
            const cls = ans?.correct ? 'sage' : (ans?.credit ?? 0) > 0 ? 'amber' : 'rust'
            return (
              <div key={q.id} className="sm-exam-inset bg-surface-2">
                <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <strong>Q{i + 1}.</strong>
                    <span className={`sm-exam-pill ${cls}`}>
                      {ans?.correct
                        ? t('exams.correct')
                        : (ans?.credit ?? 0) > 0
                          ? t('exams.partial', { pct: Math.round((ans?.credit ?? 0) * 100) })
                          : t('exams.needsReview')}
                    </span>
                    <span className="sm-exam-pill">{t(`qtype.${q.type}`)}</span>
                    {ans?.graded_by && (
                      <span className="sm-exam-pill">{t(`gradedBy.${ans.graded_by}`)}</span>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      className="sm-exam-pill"
                      onClick={() => setSourceFor(sourceFor === q.id ? null : q.id)}
                    >
                      <FileText size={11} aria-hidden /> {t('exams.source')}
                    </button>
                    {!ans?.correct && (
                      <button
                        type="button"
                        className="sm-exam-pill"
                        onClick={() =>
                          why.mutate(
                            { id: q.id, answer: ans?.answer ?? '' },
                            { onSuccess: (w) => setWhyFor({ ...whyFor, [q.id]: w.text }) },
                          )
                        }
                      >
                        <HelpCircle size={11} aria-hidden /> {t('exams.why')}
                      </button>
                    )}
                    <button
                      type="button"
                      className="sm-exam-pill"
                      onClick={() =>
                        report.mutate(
                          { id: q.id, reason: 'wrong_answer', attempt_id: result.attempt.id },
                          { onSuccess: () => toast(t('exams.reported')) },
                        )
                      }
                    >
                      <Flag size={11} aria-hidden /> {t('exams.dispute')}
                    </button>
                  </div>
                </div>
                <div className="mb-1 font-semibold">{q.text}</div>
                <div className="sm-exam-muted">
                  <strong>{t('exams.yours')}</strong> {ans?.answer || '—'}
                </div>
                <div className="sm-exam-muted">
                  <strong>{t('exams.expected')}</strong> {q.correct_answer}
                </div>
                {ans?.grade_reason && <div className="sm-exam-muted">{ans.grade_reason}</div>}
                {q.explanation && <div className="mt-1 text-xs text-ink-2">{q.explanation}</div>}
                {whyFor[q.id] && <div className="sm-exam-inset mt-1.5 text-xs">{whyFor[q.id]}</div>}
                {sourceFor === q.id && (
                  <div className="sm-exam-inset mt-1.5 text-xs">
                    {source.isPending ? (
                      t('common.loading')
                    ) : source.data ? (
                      <>
                        <strong>
                          {source.data.file_name}
                          {source.data.page ? ` · p.${source.data.page}` : ''}
                        </strong>
                        <p className="mt-1">{source.data.snippet}</p>
                        {source.data.book_id && (
                          <button
                            type="button"
                            className="sm-exam-pill mt-1"
                            onClick={() =>
                              navigate(
                                source.data!.asset_id
                                  ? `/books/${source.data!.book_id}/assets/${source.data!.asset_id}`
                                  : `/books/${source.data!.book_id}`,
                              )
                            }
                          >
                            {t('common.open')}
                          </button>
                        )}
                      </>
                    ) : (
                      t('exams.noSource')
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </>
  )
}
