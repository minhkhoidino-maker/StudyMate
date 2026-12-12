import type { TFunction } from 'i18next'

import { ApiError } from '../api/client'

/** Words an error for the user: our own wording for a code the UI knows (`errors.<CODE>` in the
 *  i18n files), else the server's message. Non-API errors give their own message. */
export function errorText(t: TFunction, error: unknown): string {
  if (error instanceof ApiError) {
    const key = `errors.${error.code}`
    const worded = t(key, { defaultValue: '' })
    return worded || error.message || t('common.error')
  }
  return error instanceof Error ? error.message : t('common.error')
}

/** True for a refused request that the form shows on its field (400/403, not a lost session). */
export function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 400 || error.status === 403)
}

/** Only a 401 about the session means the student is signed out. A refused form (wrong current
 *  password, a wrong sign-in) answers 401 with its own code and must not sign the student out. */
export function isSessionLost(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.status === 401 &&
    error.code !== 'WRONG_PASSWORD' &&
    error.code !== 'INVALID_CREDENTIALS'
  )
}
