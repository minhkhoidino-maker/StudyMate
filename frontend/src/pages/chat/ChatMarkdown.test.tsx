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

  it('draws the $ … $ and $$ … $$ lines Gemini writes, and keeps prices as text', () => {
    const html = renderToStaticMarkup(
      <ChatMarkdown text={'chập $k$ của $n$, giá $5\n$$C_n^k = \\frac{n!}{k!}$$\nxong'} />,
    )
    expect(html.match(/<span class="katex" translate="no">/g)).toHaveLength(3)
    expect(html).toMatch(/class="katex-display"/)
    expect(html).toContain('giá $5')
    expect(html).not.toContain('$k$')
  })
})
