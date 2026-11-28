// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import { LessonTab } from './LessonTree'

afterEach(cleanup)

// CHT-17: the empty lesson tab says what to do next and offers a button that does it
describe('lesson tab empty state', () => {
  it('offers a button that starts a lesson from a file', async () => {
    await i18n.changeLanguage('en')
    const onStart = vi.fn()
    const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
    render(
      <QueryClientProvider client={qc}>
        <LessonTab conversationId={null} onJump={() => {}} onStart={onStart} />
      </QueryClientProvider>,
    )
    expect(screen.getByText('No lesson in this conversation yet')).toBeTruthy()
    expect(screen.getByText(/attach a file and ask for a lesson/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'Start a lesson from a file' }))
    expect(onStart).toHaveBeenCalledTimes(1)
  })
})
