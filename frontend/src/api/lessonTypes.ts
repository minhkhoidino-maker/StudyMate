import type { Model } from './client'

// [Antigravity 2026-11-28 CHT-17] Generated API types for the lesson tab and unit quizzes
// (replaces temporary hand-written types after GET /chat/conversations/{id}/lesson and
// POST /chat/lessons/{id}/quiz landed in lead/cht-17-lesson-tab-api).

export type LessonFileRef = Model<'LessonFileRef'>
export type SubUnitView = Model<'SubUnitView'>
export type UnitView = Model<'UnitView'>
export type SubGoalView = Model<'SubGoalView'>
export type LessonView = Model<'LessonView'>
export type QuizAnswerIn = Model<'QuizAnswerIn'>
export type QuizSubmit = Model<'QuizSubmit'>
export type QuizItemResult = Model<'QuizItemResult'>
export type QuizResult = Model<'QuizResult'>
