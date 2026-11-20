import { describe, expect, it } from 'vitest'

import { ApiError } from '../client'
import { isMissingConversation } from './chat'

describe('isMissingConversation (CHT-08)', () => {
  it('is true for a 404 from the API', () => {
    expect(
      isMissingConversation(new ApiError(404, 'NOT_FOUND', 'Conversation not found', null)),
    ).toBe(true)
  })

  it('is false for other errors, so they still show an error message', () => {
    expect(isMissingConversation(new ApiError(429, 'RATE_LIMITED', 'Too many', null))).toBe(false)
    expect(isMissingConversation(new ApiError(0, 'NETWORK_ERROR', 'Offline', null))).toBe(false)
    expect(isMissingConversation(new Error('boom'))).toBe(false)
    expect(isMissingConversation(null)).toBe(false)
  })
})
