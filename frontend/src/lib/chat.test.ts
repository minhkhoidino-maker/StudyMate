import { describe, expect, it } from 'vitest'

import {
  cleanAnswer,
  groupSources,
  hostOf,
  linkCitations,
  mathToDollars,
  showsSources,
} from './chat'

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

describe('groupSources (CHT-01)', () => {
  it('makes one group per file with each page once, sorted', () => {
    const a = (page: number) => ({ file_id: 1, file_name: 'a.pdf', page })
    const b = { file_id: 2, file_name: 'b.pdf', page: 4 }
    const groups = groupSources([a(19), a(3), b, a(3), a(10)])
    expect(groups.map((g) => [g.fileName, g.pages.map((p) => p.page)])).toEqual([
      ['a.pdf', [3, 10, 19]],
      ['b.pdf', [4]],
    ])
  })
})

describe('linkCitations (CHT-01)', () => {
  const sources = [
    { file_id: 7, file_name: 'IP-10-Linked List.pdf', page: 1, snippet: 'node' },
    { file_id: 7, file_name: 'IP-10-Linked List.pdf', page: 13 },
  ]

  it('turns the model citation into a page link with the file name as title', () => {
    expect(
      linkCitations('A node [file=IP-10-Linked List.pdf, p. 1].', sources, 'tr. {{page}}'),
    ).toBe('A node [tr. 1](/library?file=7&page=1&hl=node "IP-10-Linked List.pdf").')
  })

  it('links several citations in one bracket', () => {
    const out = linkCitations(
      'x [IP-10-Linked List.pdf, p. 1; IP-10-Linked List.pdf, tr. 13]',
      sources,
      'p. {{page}}',
    )
    expect(out).toContain('[p. 1](/library?file=7&page=1')
    expect(out).toContain('[p. 13](/library?file=7&page=13')
  })

  it('keeps an unknown citation as text without "file="', () => {
    expect(linkCitations('y [file=other.pdf, p. 2]', sources, 'p. {{page}}')).toBe(
      'y [other.pdf, p. 2]',
    )
  })

  it('keeps the link whole when the passage has brackets of code', () => {
    // 2026-11-29: "add(Fraction p1, Fraction p2)" ended the Markdown link at its ")" and the
    // rest of the URL showed as text in the answer
    const snippet = "Fraction add(Fraction p1, Fraction p2); it's *new*!"
    const code = [{ file_id: 11, file_name: 'OOP-02-Object and Class.pdf', page: 10, snippet }]
    const out = linkCitations('x [OOP-02-Object and Class.pdf, p. 10].', code, 'tr. {{page}}')
    const link = /^x \[tr\. 10\]\(([^)\s]+) "OOP-02-Object and Class\.pdf"\)\.$/.exec(out)
    expect(link).not.toBeNull()
    expect(new URLSearchParams(link![1].split('?')[1]).get('hl')).toBe(snippet)
  })

  it('leaves links, code and other brackets alone', () => {
    const text = '[docs](https://x.y) `[a.pdf, p. 1]` [note]'
    expect(linkCitations(text, sources, 'p. {{page}}')).toBe(text)
  })
})

describe('showsSources (CHT-01, CHT-17)', () => {
  const cited = [{ file_id: 1, file_name: 'a.pdf', page: 2 }]
  const ask = (purpose: string) =>
    showsSources({ route: 'explain', sources: cited, parts: [{ kind: 'choices', purpose }] })

  it('shows them for an answer that used file passages', () => {
    expect(showsSources({ route: 'explain', sources: cited, parts: [{ kind: 'text' }] })).toBe(true)
    expect(ask('level')).toBe(true) // the level chip rides on real answers
  })

  it('hides them on questions: diagnostic, file choice, clarify, nothing cited', () => {
    expect(ask('diagnostic')).toBe(false)
    expect(ask('pick_file')).toBe(false)
    expect(showsSources({ route: 'clarify', sources: cited, parts: [] })).toBe(false)
    expect(showsSources({ route: 'explain', sources: [], parts: [] })).toBe(false)
    expect(showsSources(undefined)).toBe(false)
  })
})
