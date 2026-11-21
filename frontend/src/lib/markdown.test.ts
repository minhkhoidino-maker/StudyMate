import { describe, expect, it } from 'vitest'

import { parseBlocks } from './markdown'

describe('parseBlocks (chat Markdown, CHT-01)', () => {
  it('splits paragraphs, headings and lists', () => {
    const blocks = parseBlocks(
      '## Recursion\nA function calls itself.\nIt needs a base case.\n\n- base case\n- recursive case\n\n1. first\n2. second',
    )
    expect(blocks).toEqual([
      { kind: 'heading', text: 'Recursion' },
      { kind: 'p', lines: ['A function calls itself.', 'It needs a base case.'] },
      { kind: 'ul', items: ['base case', 'recursive case'] },
      { kind: 'ol', items: ['first', 'second'] },
    ])
  })

  it('keeps code blocks as they are', () => {
    expect(parseBlocks('```\nint f(int n) {\n  return n * f(n - 1);\n}\n```')).toEqual([
      { kind: 'code', text: 'int f(int n) {\n  return n * f(n - 1);\n}' },
    ])
  })

  it('reads quoted passages and drops heading marks inside them', () => {
    expect(parseBlocks('> # Programming Techniques\n> Recursion is… [notes.md, p. 1]')).toEqual([
      { kind: 'quote', lines: ['Programming Techniques', 'Recursion is… [notes.md, p. 1]'] },
    ])
  })

  it('drops heading marks at the start of list items', () => {
    expect(parseBlocks('- # Recursion\n- base case')).toEqual([
      { kind: 'ul', items: ['Recursion', 'base case'] },
    ])
  })

  it('leaves plain text alone', () => {
    expect(parseBlocks('2 * 3 = 6, see [notes.md, p. 2]')).toEqual([
      { kind: 'p', lines: ['2 * 3 = 6, see [notes.md, p. 2]'] },
    ])
  })
})
