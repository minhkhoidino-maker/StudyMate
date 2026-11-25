import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { ChatMarkdown } from './ChatMarkdown'

describe('ChatMarkdown math (CHT-01)', () => {
  it('keeps formulas out of page translation and lets block formulas take focus', () => {
    const html = renderToStaticMarkup(
      <ChatMarkdown text={'Inline \\(k \\times m\\)\n\n\\[n!\\]'} />,
    )
    expect(html).toMatch(/<span class="katex" translate="no">/)
    expect(html).toMatch(/<span class="katex-display" translate="no" tabindex="0" role="group"/)
  })
})
