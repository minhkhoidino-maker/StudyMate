import { describe, expect, it } from 'vitest'

import { ApiError } from '../api/client'
import i18n from '../i18n'
import { errorText, isFieldError, isSessionLost } from './apiError'

describe('session loss', () => {
  it('is true only for a 401 about the session', () => {
    expect(isSessionLost(new ApiError(401, 'UNAUTHORIZED', 'x', null))).toBe(true)
    expect(isSessionLost(new ApiError(401, 'WRONG_PASSWORD', 'x', null))).toBe(false)
    expect(isSessionLost(new ApiError(401, 'INVALID_CREDENTIALS', 'x', null))).toBe(false)
    expect(isSessionLost(new ApiError(400, 'WRONG_PASSWORD', 'x', null))).toBe(false)
    expect(isSessionLost(new Error('boom'))).toBe(false)
  })

  it('shows 400 and 403 on the form', () => {
    expect(isFieldError(new ApiError(400, 'WRONG_PASSWORD', 'x', null))).toBe(true)
    expect(isFieldError(new ApiError(403, 'WRONG_PASSWORD', 'x', null))).toBe(true)
    expect(isFieldError(new ApiError(401, 'UNAUTHORIZED', 'x', null))).toBe(false)
  })
})

describe('error wording', () => {
  it('words known codes in Vietnamese and keeps the server text for unknown codes', async () => {
    await i18n.changeLanguage('vi')
    const t = i18n.t.bind(i18n)
    expect(errorText(t, new ApiError(401, 'INVALID_CREDENTIALS', 'Wrong email', null))).toBe(
      'Email hoặc mật khẩu không đúng',
    )
    expect(errorText(t, new ApiError(400, 'SOMETHING_NEW', 'Server words', null))).toBe(
      'Server words',
    )
    await i18n.changeLanguage('en')
    expect(errorText(t, new ApiError(0, 'NETWORK_ERROR', 'x', null))).toBe(
      'Cannot reach the server. Check your connection.',
    )
  })
})
