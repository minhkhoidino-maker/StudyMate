// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import { FileViewer } from './FileViewer'

vi.mock('./PdfPageViewer', () => ({
  PdfPageViewer: ({ url, page, title }: { url: string; page: number; title: string }) => (
    <div data-testid="pdf-page-viewer" data-url={url} data-page={page} aria-label={title} />
  ),
}))

const FILE = {
  id: 12,
  name: 'Week3-Abstraction.pdf',
  status: 'ready',
  file_type: 'pdf',
  folder_id: null,
  course_id: null,
  size_bytes: 1024,
  page_count: 38,
  flagged: false,
  ocr_confidence: null,
  error: null,
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

beforeAll(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.endsWith('/files/12')) return json(FILE)
      if (url.includes('/files/12/pages/1')) {
        return json({ page: 1, page_count: 38, text: 'Abstraction simplifies complexity.' })
      }
      if (url.endsWith('/files/12/opened')) return json({ ok: true })
      return json({})
    }),
  )
})

beforeEach(async () => {
  await i18n.changeLanguage('vi')
})

afterEach(cleanup)

describe('FileViewer', () => {
  it('mounts canvas PDF viewer on Original tab without iframe and unmounts it on tab switch', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const user = userEvent.setup()

    const { container } = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <FileViewer fileId={12} initialPage={1} passage={null} />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByText('Abstraction simplifies complexity.')).toBeTruthy()
    })

    await user.click(screen.getByRole('radio', { name: 'Nguyên bản' }))
    expect(screen.getByTestId('pdf-page-viewer').getAttribute('data-url')).toBe(
      '/api/v1/files/12/download?inline=true',
    )
    expect(container.querySelector('iframe')).toBeNull()

    await user.click(screen.getByRole('radio', { name: 'Văn bản' }))
    expect(screen.queryByTestId('pdf-page-viewer')).toBeNull()
    expect(screen.getByText('Abstraction simplifies complexity.')).toBeTruthy()
  })
})
