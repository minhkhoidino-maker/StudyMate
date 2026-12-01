// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import ChatPage from './ChatPage'

const FILES = [
  { id: 7, name: 'notes.pdf', status: 'ready', file_type: 'pdf', folder_id: null, size_bytes: 1 },
]
const streamed: unknown[] = []

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

beforeAll(() => {
  Element.prototype.scrollIntoView = () => {}
  window.matchMedia ??= ((q: string) => ({
    matches: true,
    media: q,
    addEventListener() {},
    removeEventListener() {},
  })) as unknown as typeof window.matchMedia
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/chat/stream')) {
        streamed.push(JSON.parse(String(init?.body)))
        return new Response('', { status: 500 })
      }
      if (url.includes('/lesson')) return json({ error: { code: 'NOT_FOUND', message: 'x' } }, 404)
      if (url.includes('/files')) return json(FILES)
      if (url.includes('/users/me') || url.includes('/auth/me')) return json(null, 401)
      return json([])
    }),
  )
})
afterEach(cleanup)

function renderChat(initial: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initial]}>
        <ChatPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

// E2E-04: the Chat page has the Lesson tab the chat points to, and its button starts a lesson
describe('Chat page lesson tab', () => {
  it('shows a Lesson tab with the empty state of the open conversation', async () => {
    await i18n.changeLanguage('en')
    renderChat('/chat?c=3')
    await userEvent.click(screen.getByRole('tab', { name: 'Lesson' }))
    expect(await screen.findByText('No lesson in this conversation yet')).toBeTruthy()
  })

  it('"Start a lesson from a file" sends the teach request with the chosen file', async () => {
    await i18n.changeLanguage('en')
    renderChat('/chat?c=3')
    await userEvent.click(screen.getByRole('tab', { name: 'Lesson' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Start a lesson from a file' }))
    await userEvent.click(await screen.findByRole('button', { name: 'notes.pdf' }))
    await waitFor(() => expect(streamed.length).toBe(1))
    expect(streamed[0]).toMatchObject({
      text: 'Teach me this file step by step',
      attached_file_ids: [7],
    })
    expect(streamed[0]).toMatchObject({ guided: false }) // no toggle: the server starts the lesson
  })
})
