import type { Model } from './client'

/*
 * TEMPORARY (CHT-17): the lesson tab's read model and the quiz grading shapes are defined in
 * src/models/schemas.py v1.17 (LessonView, QuizSubmit, QuizResult ...), but no endpoint uses them
 * yet, so `npm run gen:types` does not emit them. These mirror schemas.py field for field. When
 * Agent 1's orchestrator PR adds GET /chat/conversations/{id}/lesson and
 * POST /chat/lessons/{id}/quiz, regenerate the types and replace each line below with
 * `Model<'...'>` (AGENTS.md section 4: API types are generated, not hand-written).
 */

type Source = Model<'Source'>

export type LessonFileRef = { id: number; name: string }

export type SubUnitView = {
  index: number
  title: string
  goal?: string
  minutes: number
  status: Model<'UnitStatus'>
}

export type UnitView = SubUnitView & { sub_units: SubUnitView[] }

export type SubGoalView = {
  index: number
  title: string
  minutes: number
  status: Model<'UnitStatus'>
}

export type LessonView = {
  lesson_id: number
  mode: Model<'LessonKind'>
  status: 'active' | 'done' | 'left'
  title: string
  files: LessonFileRef[]
  level?: Model<'LearnerLevel'> | null
  units: UnitView[]
  current_unit: number
  current_sub_unit: number
  minutes_total: number
  minutes_left: number
  terms: Model<'TermView'>[]
  weak: string[]
  subgoals: SubGoalView[]
}

export type QuizAnswerIn = { item_id: string; answer: string }
export type QuizSubmit = { quiz_id: string; answers: QuizAnswerIn[] }

export type QuizItemResult = {
  item_id: string
  correct: boolean
  credit: number
  answer: string // the correct answer, shown after submit
  explanation: string
  source?: Source | null
}

export type QuizResult = {
  quiz_id: string
  results: QuizItemResult[]
  score: number
  passed: boolean
}
