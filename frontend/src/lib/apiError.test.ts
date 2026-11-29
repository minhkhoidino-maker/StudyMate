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

  it('preserves detailed backend reasons in Vietnamese instead of generic code text', async () => {
    await i18n.changeLanguage('vi')
    const t = i18n.t.bind(i18n)
    expect(
      errorText(t, new ApiError(409, 'MOVE_REJECTED', "After the task's deadline", null)),
    ).toBe('Nằm sau hạn chót của nhiệm vụ')
    expect(
      errorText(
        t,
        new ApiError(409, 'MOVE_REJECTED', "Cannot swap: After the task's deadline", null),
      ),
    ).toBe('Không thể hoán đổi: Nằm sau hạn chót của nhiệm vụ')
    expect(
      errorText(
        t,
        new ApiError(409, 'MOVE_REJECTED', "Pushed session would exceed deadline for 'Lab 1'", null),
      ),
    ).toBe("Buổi học bị đẩy sẽ vượt quá hạn chót của 'Lab 1'")
    expect(
      errorText(t, new ApiError(422, 'VALIDATION_ERROR', 'Deadline must be in the future', null)),
    ).toBe('Hạn chót phải nằm trong tương lai')
    expect(
      errorText(t, new ApiError(409, 'EXAM_EMPTY', 'No wrong answers to retry', null)),
    ).toBe('Không có câu trả lời sai nào để làm lại')
    expect(
      errorText(t, new ApiError(409, 'ALREADY_OWNED', 'You hold the most', null)),
    ).toBe('Bạn đã giữ tối đa số lượng vật phẩm này')
    expect(
      errorText(t, new ApiError(413, 'FILE_TOO_LARGE', 'Files can be at most 20 MB', null)),
    ).toBe('Tệp tối đa 20 MB')
    expect(
      errorText(t, new ApiError(400, 'AI_KEY_INVALID', 'API key expired', null)),
    ).toBe('Khóa AI không hợp lệ: API key expired')
    expect(
      errorText(
        t,
        new ApiError(
          409,
          'NOT_VERIFIED',
          'Practise this exam first: the real exam only asks questions you have verified',
          null,
        ),
      ),
    ).toBe('Hãy luyện tập đề này trước: bài thi thật chỉ hỏi những câu bạn đã xác minh')
    await i18n.changeLanguage('en')
  })
})
