import type { TFunction } from 'i18next'

import { ApiError } from '../api/client'

/** Error codes the UI words itself, so the Vietnamese UI never shows the server's English. */
const KNOWN_CODES = new Set([
  'INVALID_CREDENTIALS',
  'ACCOUNT_LOCKED',
  'EMAIL_TAKEN',
  'VALIDATION_ERROR',
  'UNAUTHORIZED',
  'WRONG_PASSWORD',
  'NOT_FOUND',
  'NETWORK_ERROR',
  'AI_UNAVAILABLE',
  'NOT_ENOUGH_CONTENT',
  'FILE_TYPE_NOT_ALLOWED',
  'FILE_TOO_LARGE',
  'QUOTA_EXCEEDED',
  'GUEST_DISABLED',
  'DEMO_READ_ONLY',
  'AI_KEY_INVALID',
  'AI_KEY_MODEL_UNKNOWN',
  'AI_KEY_NO_MODEL',
  'AI_KEY_SECRET_NOT_SET',
  'LLM_BAD_OUTPUT',
  'INVALID_TOKEN',
  'NOT_VERIFIED',
  'RATE_LIMITED',
  'FILE_NOT_FAILED',
  'FILE_NOT_READY',
  'UNSUPPORTED_FILE',
  'NO_COURSE',
  'PLAN_REPLACED',
  'MOVE_REJECTED',
  'SESSION_CONFLICT',
  'SLOT_CONFLICT',
  'TASK_DONE',
  'EXAM_EMPTY',
  'ATTEMPT_SUBMITTED',
  'ATTEMPT_NOT_SUBMITTED',
  'ANSWER_LOCKED',
  'ANSWER_NOT_SUPPORTED',
  'NO_FEEDBACK',
  'NO_HINTS',
  'NO_ITEM',
  'NO_SOURCE',
  'QUESTION_HIDDEN',
  'ALREADY_OWNED',
  'NOT_ON_SALE',
  'COURSE_CODE_TAKEN',
  'NOT_ENOUGH_COINS',
  'NO_WEAK_TOPICS',
])

/** Exact backend messages that carry a more specific reason than their shared error code. */
const EXACT_MESSAGES: Record<string, string> = {
  "After the task's deadline": 'afterDeadline',
  'Outside your free time': 'outsideFreeTime',
  'Overlaps another session': 'overlapsSession',
  'Sessions start and end on a 15-minute grid': 'grid15',
  'A session lasts 30 to 120 minutes': 'durationRange',
  'Cannot move a past or completed session': 'movePastSession',
  'Cannot move a session into the past': 'moveIntoPast',
  'Cannot swap with a past or completed session': 'swapPastSession',
  'Session exceeds day bounds': 'exceedsDayBounds',
  'Cannot push a locked, completed, or past session': 'pushFixedSession',
  'Deadline must be in the future': 'deadlineFuture',
  'Weekly slots need a weekday': 'weeklyNeedsWeekday',
  'Tell us how many minutes you studied': 'enterMinutes',
  'The file is empty': 'emptyFile',
  'Type "DELETE" to confirm': 'typeDelete',
  'This question is already in the exam': 'questionInExam',
  'Answer the question before checking it': 'answerBeforeCheck',
  'Photos are for essay questions': 'photosEssayOnly',
  '50/50 is for multiple-choice questions': 'fiftyMcOnly',
  'The answer must be one of the options': 'answerMustBeOption',
  'The answer must be true or false': 'answerMustBeBool',
  'Formula name and LaTeX are required': 'formulaRequired',
  'Term and definition are required': 'termRequired',
  'Add at least one question first': 'addQuestionFirst',
  'No wrong answers to retry': 'noWrongToRetry',
  'Time is up; your answers were submitted': 'timeUpSubmitted',
  'You hold the most': 'holdMost',
  'Could not write a different question from this passage': 'noDifferentQuestion',
  'The AI did not pick one of the options': 'aiNoOption',
  'Only PDF, DOCX, PPTX, TXT, MD, code files and photos (PNG, JPG, WEBP) are allowed':
    'allowedFileTypes',
  'This file is not a real PNG, JPG or WEBP image': 'notRealImage',
  'Binary file is not allowed as text or code': 'binaryNotAllowed',
}

/** Translates a specific backend reason before falling back to the generic code wording. */
function detailText(t: TFunction, message: string): string | null {
  const exact = EXACT_MESSAGES[message]
  if (exact) return t(`errors.detail.${exact}`)

  const swap = /^Cannot swap: (.+)$/.exec(message)
  if (swap) {
    const inner = detailText(t, swap[1]) ?? swap[1]
    return t('errors.detail.cannotSwap', { reason: inner })
  }
  const pushDeadline = /^Pushed session would exceed deadline for '(.+)'$/.exec(message)
  if (pushDeadline) return t('errors.detail.pushedExceedsDeadline', { title: pushDeadline[1] })

  const pushBounds = /^Pushed session for '(.+)' exceeds day bounds$/.exec(message)
  if (pushBounds) return t('errors.detail.pushedExceedsDayBounds', { title: pushBounds[1] })

  const pushFree = /^No available valid free time to push session for '(.+)'$/.exec(message)
  if (pushFree) return t('errors.detail.noFreeTimeToPush', { title: pushFree[1] })

  const qInvalid = /^This question is not valid: (.+)$/.exec(message)
  if (qInvalid) return t('errors.detail.questionInvalid', { problem: qInvalid[1] })

  const photoMb = /^Photos up to (\d+) MB$/.exec(message)
  if (photoMb) return t('errors.detail.photosMaxMb', { mb: photoMb[1] })

  const fileMb = /^Files can be at most (\d+) MB$/.exec(message)
  if (fileMb) return t('errors.detail.filesMaxMb', { mb: fileMb[1] })

  const badModel = /^This key cannot use the model '(.+)'$/.exec(message)
  if (badModel) return t('errors.detail.keyModelUnknown', { model: badModel[1] })

  if (message.startsWith("The saved key can't be read any more")) {
    return t('errors.detail.keyUnreadable')
  }
  return null
}

/** Words an ApiError from its specific reason or code (details fill the placeholders); the
 *  server's own text only for a code the UI does not know. Other errors give their own message. */
export function errorText(t: TFunction, error: unknown): string {
  if (error instanceof ApiError) {
    const detail = detailText(t, error.message)
    if (detail) return detail
    if (error.code === 'AI_KEY_INVALID' && error.message) {
      return t('errors.detail.keyInvalidDetail', { reason: error.message })
    }
    if (KNOWN_CODES.has(error.code)) {
      const d = (error.details ?? {}) as { needed?: number }
      return t(`errors.${error.code}`, { needed: d.needed })
    }
    return error.message
  }
  return error instanceof Error ? error.message : t('common.error')
}

/** True for a refused request that the form shows on its field (400/403, not a lost session). */
export function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 400 || error.status === 403)
}

/** Words a status text the backend stores on a row (file.error, answer.grade_reason). */
export function serverText(t: TFunction, text: string): string {
  if (text === 'No text found') return t('errors.noText')
  if (text.startsWith('Reading a photo needs the AI')) return t('errors.photoNeedsAi')
  const keyword = /^Keyword match with the reference answer: (\d+%)/.exec(text)
  if (keyword) return t('errors.keywordMatch', { share: keyword[1] })
  return text
}

/** E2E-03: only a 401 about the session means the student is signed out. A refused form (wrong
 *  current password, a wrong sign-in) answers 401/400/403 with its own code and must not sign
 *  the student out of the app. */
export function isSessionLost(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.status === 401 &&
    error.code !== 'WRONG_PASSWORD' &&
    error.code !== 'INVALID_CREDENTIALS'
  )
}
