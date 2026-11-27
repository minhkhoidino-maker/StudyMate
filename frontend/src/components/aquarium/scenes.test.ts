import { describe, expect, it } from 'vitest'

import { SCENES, sceneFor } from './scenes'

describe('sceneFor (tank window per page)', () => {
  it('gives each main page its own scene', () => {
    for (const area of [
      'dashboard',
      'schedule',
      'exams',
      'library',
      'progress',
      'shop',
      'settings',
    ])
      expect(sceneFor(`/${area}`, '')).toBe(area)
    expect(sceneFor('/exams/12', '')).toBe('exams')
    expect(sceneFor('/chat', '?c=3')).toBe('chat')
  })

  it('keeps focus pages quiet (taking an exam, reading a file)', () => {
    expect(sceneFor('/exams/take/5', '')).toBe('quiet')
    expect(sceneFor('/library', '?file=7')).toBe('quiet')
    expect(sceneFor('/library', '?q=graphs')).toBe('library')
  })

  it('shows nothing on pages outside the shell', () => {
    expect(sceneFor('/', '')).toBeNull()
    expect(sceneFor('/onboarding', '')).toBeNull()
  })

  it('places the penguin inside the band', () => {
    for (const spec of Object.values(SCENES)) {
      expect(spec.water === null || (spec.water >= 0 && spec.water <= 100)).toBe(true)
      expect(spec.end.bottom).toMatch(/%$/)
    }
  })
})
