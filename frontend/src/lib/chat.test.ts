import { describe, expect, it } from 'vitest'

import { cleanAnswer } from './chat'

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
