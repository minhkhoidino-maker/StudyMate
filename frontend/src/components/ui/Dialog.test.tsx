// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import '../../i18n'
import { Dialog } from './Dialog'

afterEach(cleanup)

// E2E-05: a dialog inside the page sheet (a size container) was placed against the scrolled
// page, off-screen at 360 px. It is rendered on <body>, outside any container.
describe('Dialog', () => {
  it('renders on document.body, not inside the page it is declared in', () => {
    const { container } = render(
      <main className="@container">
        <Dialog open onClose={() => {}} title="Viewer">
          <p>content</p>
        </Dialog>
      </main>,
    )
    const dialog = screen.getByRole('dialog')
    expect(container.contains(dialog)).toBe(false)
    expect(document.body.contains(dialog)).toBe(true)
  })
})
