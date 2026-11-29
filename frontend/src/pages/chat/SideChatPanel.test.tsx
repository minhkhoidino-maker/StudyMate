// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import ChatPage from './ChatPage'
import { bringText, BRING_CHARS } from '../../lib/chat'

const MAIN = 5
const SIDE = 9
const SIDE_ANSWER = 'A stack is last in, first out.'
const streamed: Record<string, unknown>[] = []
let mainMessages: unknown[] = []

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

/** A streaming response whose body yields one text chunk (what pipeThrough(TextDecoderStream)
 *  gives the chat's reader). */
function sse(chunk: string) {
  const pending = [chunk]
  const reader = {
    read: async () => (pending.length ? { done: false, value: pending.shift() } : { done: true }),
  }
  return { ok: true, status: 200, body: { pipeThrough: () => ({ getReader: () => reader }) } }
}

function answer(text: string, conversationId: number, messageId: number) {
  return {
    route: 'explain',
    text,
    sources: [],
    web_sources: [],
    parts: [],
    quick_replies: [],
    checks_passed: [],
    ai_calls: [],
    conversation_id: conversationId,
    message_id: messageId,
  }
}

beforeAll(() => {
  vi.stubGlobal('TextDecoderStream', class {}) // jsdom has none; the fake stream below ignores it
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
        const done = { kind: 'done', response: answer(SIDE_ANSWER, SIDE, 90 + streamed.length) }
        return sse(`data: ${JSON.stringify(done)}\n\n`)
      }
      if (url.endsWith(`/conversations/${MAIN}/messages`)) return json(mainMessages)
      if (url.endsWith(`/chat/conversations/${MAIN}/side`)) {
        return json([{ id: SIDE, title: 'What is a stack?', pinned: false, parent_id: MAIN }])
      }
      if (url.includes('/auth/me') || url.includes('/users/me')) return json(null, 401)
      if (url.includes('/files')) return json([])
      return json([])
    }),
  )
})
beforeEach(async () => {
  streamed.length = 0
  mainMessages = []
  sessionStorage.clear()
  localStorage.clear()
  await i18n.changeLanguage('en')
})
afterEach(cleanup)

function renderChat(path = `/chat?c=${MAIN}`) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <ChatPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const panel = () => screen.getByRole('complementary', { name: 'Side chat' })

describe('side chat (CHT-19)', () => {
  it('is disabled until the main conversation exists', () => {
    renderChat('/chat')
    expect(
      (screen.getByRole('button', { name: 'Open side chat' }) as HTMLButtonElement).disabled,
    ).toBe(true)
  })

  it('opens, sends side_of on the first message only, then continues on its own conversation', async () => {
    renderChat()
    await userEvent.click(screen.getByRole('button', { name: 'Open side chat' }))
    expect(within(panel()).getByText(/won't change your lesson/)).toBeTruthy()
    expect(within(panel()).getByText(/the main chat stays as it is/)).toBeTruthy()
    const box = within(panel()).getByRole('textbox')
    await waitFor(() => expect(document.activeElement).toBe(box)) // focus moves into the panel
    await userEvent.type(box, 'what is a stack?{Enter}')
    await waitFor(() => expect(streamed.length).toBe(1))
    expect(streamed[0]).toMatchObject({ conversation_id: null, side_of: MAIN, guided: false })
    expect(await within(panel()).findByText(SIDE_ANSWER)).toBeTruthy()
    await userEvent.type(within(panel()).getByRole('textbox'), 'and a queue?{Enter}')
    await waitFor(() => expect(streamed.length).toBe(2))
    expect(streamed[1]).toMatchObject({ conversation_id: SIDE, side_of: null })
  })

  it('lists earlier side chats of this conversation', async () => {
    renderChat()
    await userEvent.click(screen.getByRole('button', { name: 'Open side chat' }))
    await userEvent.click(within(panel()).getByRole('button', { name: 'Earlier side chats' }))
    expect(await within(panel()).findByRole('button', { name: 'What is a stack?' })).toBeTruthy()
  })

  it('brings the last side answer to the main composer as a draft, not sent', async () => {
    renderChat()
    await userEvent.click(screen.getByRole('button', { name: 'Open side chat' }))
    const bring = within(panel()).getByRole('button', { name: 'Bring to main chat' })
    expect((bring as HTMLButtonElement).disabled).toBe(true) // nothing to bring yet
    await userEvent.type(within(panel()).getByRole('textbox'), 'what is a stack?{Enter}')
    await within(panel()).findByText(SIDE_ANSWER)
    await userEvent.click(bring)
    const main = screen
      .getAllByRole('textbox')
      .find((el) => !panel().contains(el)) as HTMLTextAreaElement
    await waitFor(() => expect(main.value).toBe(`From side chat: ${SIDE_ANSWER}`))
    expect(streamed.length).toBe(1) // the main composer was not sent
  })

  it('quotes an answer into the side composer from "Ask in side chat"', async () => {
    mainMessages = [
      { id: 1, conversation_id: MAIN, role: 'user', text: 'explain the heap', sources: [] },
      {
        id: 2,
        conversation_id: MAIN,
        role: 'assistant',
        route: 'explain',
        text: 'The heap is memory you manage yourself.',
        sources: [],
        web_sources: [],
        parts: [],
      },
    ]
    renderChat()
    await userEvent.click(await screen.findByRole('button', { name: 'Ask in side chat' }))
    const box = within(panel()).getByRole('textbox') as HTMLTextAreaElement
    await waitFor(() => expect(box.value).toBe('> The heap is memory you manage yourself.\n\n'))
  })

  it('closes with Escape and gives focus back to the button', async () => {
    renderChat()
    const open = screen.getByRole('button', { name: 'Open side chat' })
    open.focus()
    await userEvent.click(open)
    await within(panel()).findByRole('textbox')
    await userEvent.keyboard('{Escape}')
    await waitFor(() =>
      expect(screen.queryByRole('complementary', { name: 'Side chat' })).toBeNull(),
    )
    await waitFor(() => expect(document.activeElement).toBe(open))
  })

  it('trims the text brought to the main chat', () => {
    const long = 'word '.repeat(200)
    const text = bringText('From side chat: ', long)
    expect(text.startsWith('From side chat: word')).toBe(true)
    expect(text.length).toBeLessThanOrEqual('From side chat: '.length + BRING_CHARS + 1)
  })

  it('brings plain words, not Markdown marks or code blocks', () => {
    const answer = '**Con trỏ** giữ `địa chỉ`.\n```cpp\nint *p = &a;\n```\n## Tóm lại\n- dùng $p$'
    expect(bringText('', answer)).toBe('Con trỏ giữ địa chỉ. [code] Tóm lại dùng p')
  })
})
