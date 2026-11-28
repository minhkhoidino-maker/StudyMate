import { describe, expect, it } from 'vitest'

import { ApiError } from '../api/client'
import i18n from '../i18n'
import { errorText, isFieldError, isSessionLost, serverText } from './apiError'

describe('isSessionLost (E2E-03)', () => {
  it('is true only for a 401 about the session', () => {
    expect(isSessionLost(new ApiError(401, 'UNAUTHORIZED', 'x', null))).toBe(true)
    expect(isSessionLost(new ApiError(401, 'WRONG_PASSWORD', 'x', null))).toBe(false)
    expect(isSessionLost(new ApiError(401, 'INVALID_CREDENTIALS', 'x', null))).toBe(false)
    expect(isSessionLost(new ApiError(400, 'WRONG_PASSWORD', 'x', null))).toBe(false)
    expect(isSessionLost(new ApiError(403, 'WRONG_PASSWORD', 'x', null))).toBe(false)
    expect(isSessionLost(new Error('boom'))).toBe(false)
  })

  it('shows 400 and 403 on the form', () => {
    expect(isFieldError(new ApiError(400, 'WRONG_PASSWORD', 'x', null))).toBe(true)
    expect(isFieldError(new ApiError(403, 'WRONG_PASSWORD', 'x', null))).toBe(true)
    expect(isFieldError(new ApiError(401, 'UNAUTHORIZED', 'x', null))).toBe(false)
  })
})

describe('server messages in the Vietnamese UI (E2E-10)', () => {
  it('words known codes and statuses in Vietnamese, unknown codes keep the server text', async () => {
    await i18n.changeLanguage('vi')
    const t = i18n.t.bind(i18n)
    expect(
      errorText(t, new ApiError(401, 'INVALID_CREDENTIALS', 'Wrong email or password', null)),
    ).toBe('Email hoặc mật khẩu không đúng')
    expect(errorText(t, new ApiError(422, 'VALIDATION_ERROR', 'Invalid input', []))).not.toMatch(
      /Invalid input/,
    )
    expect(errorText(t, new ApiError(400, 'SOMETHING_NEW', 'Server words', null))).toBe(
      'Server words',
    )
    expect(serverText(t, 'No text found')).not.toBe('No text found')
    expect(serverText(t, 'Reading a photo needs the AI. Set GEMINI_API_KEY')).toMatch(/AI/)
    expect(serverText(t, 'Keyword match with the reference answer: 50%')).toContain('50%')
    expect(serverText(t, 'something else')).toBe('something else')
    await i18n.changeLanguage('en')
  })
})
