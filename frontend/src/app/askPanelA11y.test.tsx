// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useRef, useState } from 'react'
import { afterEach, describe, expect, it } from 'vitest'

import { tabListKeys, trapTab, useDialogFocus } from './askPanelA11y'

const TABS = ['chat', 'lesson'] as const

// Same wiring as the Ask StudyMate panel in AppShell, without the app's providers.
function Harness() {
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState<(typeof TABS)[number]>('chat')
  const ref = useRef<HTMLElement>(null)
  useDialogFocus(open, ref)
  return (
    <>
      <button onClick={() => setOpen(true)}>open</button>
      {open && (
        <aside
          ref={ref}
          role="dialog"
          aria-modal="true"
          aria-label="Ask"
          tabIndex={-1}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setOpen(false)
            else trapTab(e)
          }}
        >
          <div
            role="tablist"
            aria-label="tabs"
            onKeyDown={(e) => tabListKeys(e, TABS, tab, setTab, (x) => `tab-${x}`)}
          >
            {TABS.map((x) => (
              <button
                key={x}
                role="tab"
                id={`tab-${x}`}
                aria-selected={tab === x}
                tabIndex={tab === x ? 0 : -1}
              >
                {x}
              </button>
            ))}
          </div>
          <div role="tabpanel" hidden={tab !== 'chat'}>
            <textarea aria-label="composer" />
          </div>
          <button>close</button>
        </aside>
      )}
    </>
  )
}

afterEach(cleanup)

async function openPanel() {
  const user = userEvent.setup()
  render(<Harness />)
  await user.click(screen.getByText('open'))
  return user
}

describe('Ask panel keyboard (CHT-17)', () => {
  it('moves focus into the dialog, onto the composer', async () => {
    await openPanel()
    expect(screen.getByRole('dialog').getAttribute('aria-modal')).toBe('true')
    expect(document.activeElement).toBe(screen.getByLabelText('composer'))
  })

  it('arrows wrap, Home/End jump, and only the selected tab is tabbable', async () => {
    const user = await openPanel()
    const chat = screen.getByRole('tab', { name: 'chat' })
    const lesson = screen.getByRole('tab', { name: 'lesson' })
    chat.focus()
    expect(chat.tabIndex).toBe(0)
    expect(lesson.tabIndex).toBe(-1)
    await user.keyboard('{ArrowRight}')
    expect(document.activeElement).toBe(lesson)
    expect(lesson.getAttribute('aria-selected')).toBe('true')
    expect(lesson.tabIndex).toBe(0)
    expect(chat.tabIndex).toBe(-1)
    await user.keyboard('{ArrowRight}')
    expect(document.activeElement).toBe(chat)
    await user.keyboard('{ArrowLeft}')
    expect(document.activeElement).toBe(lesson)
    await user.keyboard('{Home}')
    expect(document.activeElement).toBe(chat)
    await user.keyboard('{End}')
    expect(document.activeElement).toBe(lesson)
  })

  it('traps Tab and Shift+Tab inside the dialog', async () => {
    const user = await openPanel()
    // tabbable order: selected tab, composer, close
    const close = screen.getByText('close')
    close.focus()
    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('tab', { name: 'chat' }))
    await user.tab({ shift: true })
    expect(document.activeElement).toBe(close)
  })

  it('Escape closes and focus returns to the opener', async () => {
    const user = await openPanel()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(document.activeElement).toBe(screen.getByText('open'))
  })

  it('reopen on the Lesson tab → focus inside the dialog', async () => {
    const user = await openPanel()
    screen.getByRole('tab', { name: 'chat' }).focus()
    await user.keyboard('{ArrowRight}')
    await user.keyboard('{Escape}')
    await user.click(screen.getByText('open'))
    const dialog = screen.getByRole('dialog')
    expect(dialog.contains(document.activeElement)).toBe(true)
    expect(document.activeElement).toBe(screen.getByRole('tab', { name: 'lesson' }))
  })
})
