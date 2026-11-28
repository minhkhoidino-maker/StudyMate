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
])

/** Words an ApiError from its code (details fill the placeholders); the server's own text only
 *  for a code the UI does not know. Other errors give their own message. */
export function errorText(t: TFunction, error: unknown): string {
  if (error instanceof ApiError) {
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
