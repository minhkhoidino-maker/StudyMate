import { describe, expect, it } from 'vitest'

import { letter, shownAnswer, sourceLink } from './exams'

describe('sourceLink (EXM-21, LIB-06)', () => {
  it('builds a library deep link with file, page and encoded highlight snippet', () => {
    const url = sourceLink({
      file_id: 7,
      file_name: 'Bài giảng 3.pdf',
      page: 12,
      chunk_id: 99,
      score: 1.0,
      snippet: 'Đệ quy cần trường hợp cơ sở để dừng.',
    })
    expect(url).toBe(
      `/library?file=7&page=12&hl=${encodeURIComponent('Đệ quy cần trường hợp cơ sở để dừng.')}`,
    )
  })

  it('truncates long snippets to 160 characters', () => {
    const longSnippet = 'a'.repeat(220)
    const url = sourceLink({
      file_id: 1,
      file_name: 'notes.pdf',
      page: 3,
      chunk_id: 4,
      score: 0.8,
      snippet: longSnippet,
    })
    expect(url).toBe(`/library?file=1&page=3&hl=${'a'.repeat(160)}`)
  })
})

describe('exam answer helpers', () => {
  it('maps option index to uppercase letters', () => {
    expect(letter(0)).toBe('A')
    expect(letter(3)).toBe('D')
  })

  it('formats multiple-choice answers with their option letter', () => {
    const t = (key: string) => key
    expect(
      shownAnswer({ type: 'multiple_choice', options: ['queue', 'stack'] }, 'stack', t),
    ).toBe('B. stack')
  })
})
