import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { beforeAll, describe, expect, it } from 'vitest'

import i18n from '../../../i18n'
import { ChatMarkdown } from '../ChatMarkdown'
import { LessonTree } from '../LessonTree'
import {
  LESSON,
  OFFER_PARTS,
  QUIZ_RESULT,
  SAFETY_PARTS,
  TEACHING_PARTS,
  TEACHING_TEXT,
} from './fixtures'
import { knownParts, MessageParts, type MessagePart } from './MessageParts'

// CHT-17 chat parts, rendered from mock v1.17 data (the endpoints are not built yet)

function html(node: ReactNode): string {
  const qc = new QueryClient({ defaultOptions: { queries: { enabled: false } } })
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  )
}

function parts(list: MessagePart[], extra: Partial<Parameters<typeof MessageParts>[0]> = {}) {
  return html(
    <MessageParts
      parts={knownParts(list)}
      text={<ChatMarkdown text={TEACHING_TEXT} />}
      live
      onChoice={() => {}}
      {...extra}
    />,
  )
}

beforeAll(async () => {
  await i18n.changeLanguage('vi')
})

describe('message parts (CHT-17)', () => {
  it('skips part kinds it does not know', () => {
    expect(knownParts(OFFER_PARTS).map((p) => p.kind)).toEqual(['text', 'revisit_offer'])
    expect(knownParts(null)).toEqual([])
  })

  it('draws the parts in the server order around the answer text', () => {
    const out = parts(TEACHING_PARTS)
    const at = (needle: string) => out.indexOf(needle)
    expect(at('Phần 2/3 · Bước 1/4')).toBeGreaterThan(-1)
    expect(at('Phần 2/3')).toBeLessThan(at('Thuật ngữ chính'))
    expect(at('Thuật ngữ chính')).toBeLessThan(at('giữ địa chỉ của một'))
    expect(at('giữ địa chỉ của một')).toBeLessThan(at('Kiểm tra nhanh'))
    expect(at('Kiểm tra nhanh')).toBeLessThan(at('Hiểu rồi'))
  })

  it('marks bold new terms and italic recalled terms in the text', () => {
    const out = parts(TEACHING_PARTS)
    expect(out).toMatch(
      /<button[^>]*class="term-mark[^"]*decoration-accent[^"]*"[^>]*>con trỏ<\/button>/,
    )
    expect(out).toMatch(
      /<button[^>]*class="term-mark[^"]*decoration-dotted[^"]*"[^>]*>biến<\/button>/,
    )
  })

  it('shows no answers before the quiz is graded, then each answer and the score', () => {
    const before = parts(TEACHING_PARTS)
    expect(before).not.toContain('Đáp án:')
    expect(before).not.toContain('Dấu &amp; đứng trước')
    expect(before).toContain('Chấm bài')
    const after = parts(TEACHING_PARTS, { quizResults: { [QUIZ_RESULT.quiz_id]: QUIZ_RESULT } })
    expect(after).toContain('Đáp án: &amp;')
    expect(after).toContain('Đúng 67%')
    expect(after).toContain('OOP_week4.pdf, tr. 7')
  })

  it('offers chips and the revisit card only on the newest answer', () => {
    expect(parts(TEACHING_PARTS)).toContain('Còn mơ hồ')
    expect(parts(TEACHING_PARTS, { live: false })).not.toContain('Còn mơ hồ')
    expect(parts(OFFER_PARTS)).toContain('Không, cảm ơn')
    expect(parts(OFFER_PARTS, { live: false })).not.toContain('Không, cảm ơn')
  })

  it('keeps the crisis banner calm: tel links and no entrance animation', () => {
    const out = parts(SAFETY_PARTS)
    expect(out).toContain('href="tel:115"')
    expect(out).toContain('href="tel:111"')
    const banner = out.slice(out.indexOf('<section role="region"'))
    expect(banner).not.toMatch(/part-(enter|stagger)/)
  })

  it('carries no server-only content in the mock data', () => {
    const all = JSON.stringify([TEACHING_PARTS, OFFER_PARTS, SAFETY_PARTS, LESSON])
    for (const key of ['expected_answer', 'misconceptions', 'example_seed', 'reference_solution'])
      expect(all).not.toContain(key)
  })
})

describe('lesson tab tree (CHT-17)', () => {
  it('shows every unit and step with minutes, the time left and "you are here" once', () => {
    const out = html(<LessonTree lesson={LESSON} onJump={() => {}} />)
    for (const title of [
      'Biến và bộ nhớ',
      'Con trỏ',
      'Con trỏ và mảng',
      'Toán tử *',
      'Cộng con trỏ',
    ])
      expect(out).toContain(title)
    expect(out).toContain('còn 60/80 phút')
    expect(out).toContain('35 phút')
    expect(out.match(/Bạn đang ở đây/g)?.length).toBe(2) // the visible marker + its aria-label
    expect(out.match(/aria-current="step"/g)).toHaveLength(1)
    expect(out).toContain('cần xem thêm') // weak: neutral wording, not an error colour
    expect(out).not.toContain('text-danger')
  })
})
