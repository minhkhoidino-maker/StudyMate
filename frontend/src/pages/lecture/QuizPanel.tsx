import { Check, Play, Trophy } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Model } from '../../api/client'
import { useBookCards } from '../../api/hooks/books'
import {
  useQuizAnswer,
  useQuizBegin,
  useQuizLeave,
  useQuizSession,
  useStartQuiz,
  type QuizFeedback,
} from '../../api/hooks/lecture'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'
import { fmtTime } from '../../lib/time'
import '../../styles/modules/quiz.css'

const MODE_KEY = 'studymate.quiz.mode'
const TIMER_KEY = 'studymate.quiz.timer'

/** Quiz game settings (Q4 answer sheet): default mode and the timer. */
export function quizDefaults() {
  return {
    mode: (localStorage.getItem(MODE_KEY) as Model<'QuizMode'>) || 'all_books',
    timer: localStorage.getItem(TIMER_KEY) === '1',
  }
}
export function setQuizDefaults(mode: Model<'QuizMode'>, timer: boolean) {
  localStorage.setItem(MODE_KEY, mode)
  localStorage.setItem(TIMER_KEY, timer ? '1' : '0')
}

/**
 * The Quiz game (A14) in the Lecture side panel: questions picked by FSRS from the chosen Books,
 * certainty before checking, feedback with the right answer, and a summary at the end.
 */
export function QuizPanel({ bookId }: { bookId?: number }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const cards = useBookCards()
  const defaults = quizDefaults()
  const [mode, setMode] = useState<Model<'QuizMode'>>(bookId ? 'one_book' : defaults.mode)
  const [book, setBook] = useState<number | ''>(bookId ?? '')
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [choice, setChoice] = useState('')
  const [certainty, setCertainty] = useState<Model<'Certainty'>>('sure')
  const [feedback, setFeedback] = useState<QuizFeedback | null>(null)
  const [summary, setSummary] = useState<Model<'QuizSummary'> | null>(null)
  const [shownAt, setShownAt] = useState(Date.now())
  const start = useStartQuiz()
  const begin = useQuizBegin()
  const answer = useQuizAnswer()
  const leave = useQuizLeave()
  const session = useQuizSession(sessionId)
  const v = session.data
  const preparing = v?.session.status === 'preparing'
  const q = v?.question

  useEffect(() => {
    if (bookId) {
      setMode('one_book')
      setBook(bookId)
    }
  }, [bookId])

  useEffect(() => {
    setShownAt(Date.now())
    setChoice('')
    setCertainty('sure')
  }, [q?.id])

  function play() {
    setSummary(null)
    setFeedback(null)
    start.mutate(
      {
        mode,
        book_id: mode === 'one_book' && book !== '' ? Number(book) : null,
        timer: defaults.timer,
      },
      {
        onSuccess: (s) => {
          setSessionId(s.session.id)
          if (s.session.status === 'ready') begin.mutate(s.session.id)
        },
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function check() {
    if (!q || !sessionId || !choice.trim()) return
    answer.mutate(
      {
        id: sessionId,
        question_id: q.id,
        answer: choice,
        certainty,
        time_ms: Date.now() - shownAt,
      },
      {
        onSuccess: (f) => {
          setFeedback(f)
          if (f.correct) toast(t('quiz.right'), { star: true })
        },
        onError: (e) => toast(errorText(t, e)),
      },
    )
  }

  function next() {
    if (feedback?.finished && sessionId) {
      leave.mutate(sessionId, { onSuccess: (s) => setSummary(s) })
    }
    setFeedback(null)
    void session.refetch()
  }

  if (summary) {
    return (
      <div className="sm-quiz-wrap">
        <div className="sm-quiz-card text-center">
          <Trophy size={22} className="mx-auto text-accent" aria-hidden />
          <div className="mt-1 text-lg font-bold">{t('quiz.finished')}</div>
          <div className="text-sm text-ink-2">
            {t('quiz.score', {
              correct: Math.round(summary.session.correct),
              total: summary.session.answered,
            })}
          </div>
          <button
            type="button"
            className="lm-btn-primary mx-auto mt-3"
            onClick={() => {
              setSummary(null)
              setSessionId(null)
            }}
          >
            {t('quiz.again')}
          </button>
        </div>
      </div>
    )
  }

  if (!sessionId || !v) {
    return (
      <div className="sm-quiz-wrap">
        <div className="lm-field">
          <label className="lm-field-label" htmlFor="quiz-mode">
            {t('quiz.modeLabel')}
          </label>
          <select
            id="quiz-mode"
            className="lm-select"
            value={mode}
            onChange={(e) => setMode(e.target.value as Model<'QuizMode'>)}
          >
            {(['all_books', 'one_book', 'survival'] as const).map((m) => (
              <option key={m} value={m}>
                {t(`quiz.mode.${m}`)}
              </option>
            ))}
          </select>
        </div>
        {mode === 'one_book' && (
          <div className="lm-field">
            <label className="lm-field-label" htmlFor="quiz-book">
              {t('ingest.targetBook')}
            </label>
            <select
              id="quiz-book"
              className="lm-select"
              value={book}
              onChange={(e) => setBook(Number(e.target.value))}
            >
              <option value="">{t('quiz.pickBook')}</option>
              {(cards.data ?? []).map((c) => (
                <option key={c.book.id} value={c.book.id}>
                  {c.book.name}
                </option>
              ))}
            </select>
          </div>
        )}
        <p className="lm-panel-sub">{t(`quiz.modeHint.${mode}`)}</p>
        <button
          type="button"
          className="lm-btn-primary"
          disabled={start.isPending || (mode === 'one_book' && book === '')}
          onClick={play}
        >
          <Play size={13} aria-hidden /> {t('quiz.play')}
        </button>
      </div>
    )
  }

  if (preparing || v.session.status === 'ready') {
    return (
      <div className="sm-quiz-wrap">
        <div className="sm-quiz-breather">
          {preparing ? t('quiz.preparing') : t('quiz.ready')}
          {v.ready_at && (
            <div className="text-[11px] text-muted">
              {t('quiz.readyAt', { time: fmtTime(v.ready_at) })}
            </div>
          )}
        </div>
        <div className="sm-quiz-prep-footer">
          <button
            type="button"
            className="lm-btn-primary"
            disabled={preparing || begin.isPending}
            onClick={() => begin.mutate(sessionId)}
          >
            <Play size={13} aria-hidden /> {t('quiz.start')}
          </button>
        </div>
      </div>
    )
  }

  if (!q) {
    return (
      <div className="sm-quiz-wrap">
        <button
          type="button"
          className="lm-btn-primary"
          onClick={() => leave.mutate(sessionId, { onSuccess: (s) => setSummary(s) })}
        >
          {t('quiz.seeSummary')}
        </button>
      </div>
    )
  }

  const pct = Math.round(((q.number - 1) / Math.max(1, q.total)) * 100)
  const options =
    q.type === 'true_false' && q.options.length === 0
      ? [t('quiz.true'), t('quiz.false')]
      : q.options

  return (
    <div className="sm-quiz-wrap">
      <div className="sm-quiz-bar">
        <span>{t('quiz.question', { n: q.number, total: q.total })}</span>
        <span>{t('quiz.correctSoFar', { n: Math.round(v.session.correct) })}</span>
      </div>
      <div className="sm-quiz-progress-track">
        <div className="sm-quiz-progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <div className="sm-quiz-card">
        <div className="lm-q-text">{q.text}</div>
        {options.length > 0 ? (
          <div
            className="mt-2 flex flex-col gap-1.5"
            role="radiogroup"
            aria-label={t('quiz.options')}
          >
            {options.map((o, i) => (
              <button
                key={i}
                type="button"
                role="radio"
                aria-checked={choice === o}
                disabled={!!feedback}
                className={`sm-quiz-opt ${choice === o ? 'is-picked' : ''} ${feedback && o === feedback.correct_answer ? 'is-right' : ''} ${feedback && choice === o && !feedback.correct ? 'is-wrong' : ''}`}
                onClick={() => setChoice(o)}
              >
                <span className="lm-opt-letter">{String.fromCharCode(65 + i)}</span> {o}
              </button>
            ))}
          </div>
        ) : (
          <textarea
            className="lm-input mt-2"
            rows={3}
            aria-label={t('quiz.yourAnswer')}
            value={choice}
            disabled={!!feedback}
            onChange={(e) => setChoice(e.target.value)}
          />
        )}
      </div>
      {!feedback ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="lm-cert-chips" role="radiogroup" aria-label={t('quiz.certainty')}>
            {(['sure', 'not_sure', 'dont_know'] as const).map((c) => (
              <button
                key={c}
                type="button"
                role="radio"
                aria-checked={certainty === c}
                className={`lm-cert-chip ${certainty === c ? 'active' : ''}`}
                onClick={() => setCertainty(c)}
              >
                {t(`quiz.cert.${c}`)}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="lm-btn-primary"
            disabled={!choice.trim() || answer.isPending}
            onClick={check}
          >
            <Check size={13} aria-hidden /> {t('quiz.check')}
          </button>
        </div>
      ) : (
        <div className={`lm-feedback-box ${feedback.correct ? 'ok' : 'bad'}`} role="status">
          <strong>
            {feedback.correct
              ? t('quiz.right')
              : t('quiz.wrong', { answer: feedback.correct_answer })}
          </strong>
          {feedback.explanation && <div className="mt-1 text-xs">{feedback.explanation}</div>}
          <button type="button" className="lm-btn-primary mt-2" onClick={next}>
            {feedback.finished ? t('quiz.seeSummary') : t('quiz.next')}
          </button>
        </div>
      )}
      <button
        type="button"
        className="lm-link-btn self-start"
        onClick={() => leave.mutate(sessionId, { onSuccess: (s) => setSummary(s) })}
      >
        {t('quiz.leave')}
      </button>
    </div>
  )
}
