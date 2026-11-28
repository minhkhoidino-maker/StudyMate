import { useQueries } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../api/client'
import { useAttempts, type QuestionReview } from '../api/hooks/exams'
import { fastIn } from '../lib/motion'
import { Button } from './ui/Button'
import { Dialog } from './ui/Dialog'

const KEY = 'studymate.flashcards'
const DAY = 86_400_000
const INTERVALS = [1, 3, 7] // EXM-14: spaced repetition after 1, 3 and 7 days

type Card = { box: number; due: number } // box = index into INTERVALS; box 3 = learned

function load(): Record<number, Card> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<number, Card>
  } catch {
    return {}
  }
}

function store(cards: Record<number, Card>) {
  try {
    localStorage.setItem(KEY, JSON.stringify(cards))
  } catch {
    // storage blocked: progress resets next visit
  }
}

/** Flashcards from exam mistakes, due on the dashboard (EXM-14). Progress is kept on this device. */
export function Flashcards() {
  const { t } = useTranslation()
  const { data: attempts = [] } = useAttempts()
  const [open, setOpen] = useState(false)
  const [cards, setCards] = useState(load)
  const [flipped, setFlipped] = useState(false)

  const wrong = useMemo(() => {
    const out = new Map<number, { examId: number; since: number }>()
    for (const a of attempts) {
      if (!a.submitted_at) continue
      for (const ans of a.answers) {
        if (ans.credit < 1 && !ans.reported && !out.has(ans.question_id)) {
          out.set(ans.question_id, { examId: a.exam_id, since: new Date(a.submitted_at).getTime() })
        }
      }
    }
    return out
  }, [attempts])

  const examIds = [...new Set([...wrong.values()].map((w) => w.examId))]
  const questionLists = useQueries({
    queries: examIds.map((id) => ({
      queryKey: ['questions', id],
      queryFn: () => api<QuestionReview[]>(`/exams/${id}/questions`),
    })),
  })
  // A missed question was shown in its result, so its answer is no longer hidden (EXM-16)
  const questions = questionLists
    .flatMap((q) => q.data ?? [])
    .flatMap((q) =>
      q.correct_answer === null || q.status === 'rejected'
        ? []
        : [{ ...q, correct_answer: q.correct_answer }],
    )
  const now = Date.now()
  const due = questions.filter((q) => {
    const w = wrong.get(q.id)
    if (!w) return false
    const card = cards[q.id] ?? { box: 0, due: w.since + INTERVALS[0] * DAY }
    return card.box < INTERVALS.length && card.due <= now
  })
  const current = due[0]

  function answer(gotIt: boolean) {
    if (!current) return
    const old = cards[current.id] ?? { box: 0, due: now }
    const box = gotIt ? old.box + 1 : 0
    const next = {
      ...cards,
      [current.id]: { box, due: now + (INTERVALS[Math.min(box, 2)] ?? 7) * DAY },
    }
    setCards(next)
    store(next)
    setFlipped(false)
  }

  if (due.length === 0 && !open) return null
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="pressable flex items-center gap-3 rounded-md bg-surface-2 p-4 text-left hover:bg-surface-3"
      >
        <Layers size={18} strokeWidth={1.5} className="text-accent" aria-hidden />
        <span className="font-medium">{t('flashcards.due', { count: due.length })}</span>
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} title={t('flashcards.title')}>
        {current ? (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-muted">{t('flashcards.left', { count: due.length })}</p>
            <button
              type="button"
              onClick={() => setFlipped((f) => !f)}
              className="pressable grid min-h-40 place-items-center rounded-md bg-surface-2 p-6 text-center"
              aria-label={flipped ? t('flashcards.showQuestion') : t('flashcards.showAnswer')}
            >
              <AnimatePresence mode="wait">
                <motion.span
                  key={flipped ? 'a' : 'q'}
                  initial={{ opacity: 0, scale: 0.97 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.97 }}
                  transition={fastIn}
                  className={flipped ? 'font-semibold' : ''}
                >
                  {flipped
                    ? current.type === 'true_false'
                      ? t(`exams.${current.correct_answer}`)
                      : current.correct_answer.split('|')[0]
                    : current.text}
                </motion.span>
              </AnimatePresence>
            </button>
            {flipped && current.explanation && (
              <p className="text-sm text-muted">{current.explanation}</p>
            )}
            <div className="flex gap-2">
              <Button onClick={() => answer(true)} disabled={!flipped}>
                {t('flashcards.gotIt')}
              </Button>
              <Button variant="secondary" onClick={() => answer(false)} disabled={!flipped}>
                {t('flashcards.again')}
              </Button>
            </div>
          </div>
        ) : (
          <p>{t('flashcards.allDone')}</p>
        )}
      </Dialog>
    </>
  )
}
