// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import ChatPage from './ChatPage'

const FILES = [
  { id: 7, name: 'notes.pdf', status: 'ready', file_type: 'pdf', folder_id: null, size_bytes: 3 },
]
const streamed: Record<string, unknown>[] = []
const uploads: string[] = []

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
      if (url.endsWith('/files') && init?.method === 'POST') {
        uploads.push(url)
        return json({ ...FILES[0], id: 8, name: 'new.pdf', status: 'processing' })
      }
      if (url.includes('/files')) return json(FILES)
      if (url.includes('/users/me') || url.includes('/auth/me')) return json(null, 401)
      return json([])
    }),
  )
})
beforeEach(async () => {
  streamed.length = 0
  uploads.length = 0
  sessionStorage.clear()
  localStorage.clear()
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

function renderChat() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/chat']}>
        <ChatPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('chat composer attachments (CHT-07)', () => {
  it('sends the file ids, moves the chip into the message and clears the composer', async () => {
    renderChat()
    await userEvent.click(screen.getByRole('button', { name: 'Attach a file' }))
    await userEvent.click(await screen.findByRole('button', { name: 'notes.pdf' }))
    await userEvent.type(screen.getByRole('textbox'), 'teach me about this file{Enter}')
    await waitFor(() => expect(streamed.length).toBe(1))
    expect(streamed[0]).toMatchObject({ attached_file_ids: [7], guided: false })
    const sent = await screen.findByRole('list', { name: 'Attached files' })
    expect(sent.textContent).toContain('notes.pdf')
    expect(screen.queryByRole('button', { name: 'Remove attachment' })).toBeNull()
  })

  it('has no "Step by step" toggle: the server starts the protocols by itself', () => {
    renderChat()
    expect(screen.queryByRole('button', { name: /step by step/i })).toBeNull()
    expect(screen.getByLabelText('Explanation level')).toBeTruthy()
  })

  it('drops a file already in the Library onto the chat without uploading it again', async () => {
    renderChat()
    await screen.findByRole('textbox')
    await waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalled())
    const file = new File(['abc'], 'notes.pdf', { type: 'application/pdf' })
    const zone = screen.getByRole('textbox').closest('form')!
    fireEvent.dragEnter(zone, { dataTransfer: { types: ['Files'], files: [file] } })
    expect(screen.getByText('Drop a file to attach it')).toBeTruthy()
    fireEvent.drop(zone, { dataTransfer: { types: ['Files'], files: [file] } })
    expect((await screen.findAllByText('notes.pdf')).length).toBeGreaterThan(0)
    expect(uploads).toEqual([])
  })

  it('uploads a dropped new file and attaches it', async () => {
    renderChat()
    await screen.findByRole('textbox')
    const file = new File(['abcd'], 'new.pdf', { type: 'application/pdf' })
    const zone = screen.getByRole('textbox').closest('form')!
    fireEvent.drop(zone, { dataTransfer: { types: ['Files'], files: [file] } })
    await waitFor(() => expect(uploads.length).toBe(1))
    expect((await screen.findAllByText('new.pdf')).length).toBeGreaterThan(0)
  })
})
