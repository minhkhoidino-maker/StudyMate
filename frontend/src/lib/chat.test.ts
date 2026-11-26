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

  // 2026-11-26 review: Gemini writes $ … $ and puts $$ … $$ on a line of its own
  it('turns $ … $ into inline math the pandoc way', () => {
    expect(mathToDollars('chập $k$ của $n$ phần tử')).toBe('chập $$k$$ của $$n$$ phần tử')
    expect(mathToDollars('với $n = 5$ (tổng số bạn)')).toBe('với $$n = 5$$ (tổng số bạn)')
    expect(mathToDollars('- $C_5^2 = \\frac{5!}{2!3!} = 10$ (cách)')).toBe(
      '- $$C_5^2 = \\frac{5!}{2!3!} = 10$$ (cách)',
    )
  })

  it('leaves prices, escaped dollars and inline $$ alone', () => {
    for (const plain of [
      'costs $5 and $10',
      'from $5-$10',
      'it is $5 , ok',
      '\\$x\\$',
      'a $$x$$ b',
    ]) {
      expect(mathToDollars(plain)).toBe(plain)
    }
  })

  it('makes a $$ … $$ line a block', () => {
    expect(mathToDollars('Công thức:\n$$C_n^k = \\frac{n!}{k!}$$\nÁp dụng')).toBe(
      'Công thức:\n\n$$\nC_n^k = \\frac{n!}{k!}\n$$\n\nÁp dụng',
    )
  })
})
