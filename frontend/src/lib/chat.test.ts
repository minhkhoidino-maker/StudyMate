import { describe, expect, it } from 'vitest'

import { cleanAnswer, hostOf, mathToDollars } from './chat'

describe('cleanAnswer (CHT-01)', () => {
  it('keeps a table row on one line by turning <br> into a separator', () => {
    expect(cleanAnswer('| Stack | push<br>pop |')).toBe('| Stack | push; pop |')
  })

  it('turns <br> outside tables into a Markdown line break', () => {
    expect(cleanAnswer('line one<br/>line two')).toBe('line one  \nline two')
  })

  it('leaves normal text alone', () => {
    expect(cleanAnswer('**bold** and `code`')).toBe('**bold** and `code`')
  })
})

describe('hostOf', () => {
  it('shows the site without www', () => {
    expect(hostOf('https://www.geeksforgeeks.org/avl-tree/')).toBe('geeksforgeeks.org')
    expect(hostOf('not a url')).toBe('not a url')
  })
})

describe('mathToDollars (CHT-01)', () => {
  it('turns \\( \\) into inline math and \\[ \\] into a block', () => {
    expect(mathToDollars('là \\(k \\times m\\) cách')).toBe('là $$k \\times m$$ cách')
    expect(mathToDollars('Ta có\n\\[ 2^8 = 256 \\]')).toBe('Ta có\n\n$$\n2^8 = 256\n$$\n')
  })

  it('leaves code, plain parentheses and dollar prices alone', () => {
    const code = '`\\(x\\)` and\n```\nprintf("\\(%d\\)")\n```'
    expect(mathToDollars(code)).toBe(code)
    expect(mathToDollars('(0 hoặc 1) costs $5')).toBe('(0 hoặc 1) costs $5')
  })
})
