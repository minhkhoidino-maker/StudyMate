import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { beforeAll, describe, expect, it } from 'vitest'

import type { Course } from '../../api/hooks/settings'
import i18n from '../../i18n'
import { TaskConfirmCard } from './TaskConfirmCard'

// CHT-02: the chat can propose a task with course_id null; Save needs a course first
const task = {
  title: 'Nộp bài lab 3',
  course_id: null,
  type: 'lab',
  deadline: '2026-12-01T16:00:00Z',
  est_hours: 2,
  priority: 'normal',
} as unknown as Parameters<typeof TaskConfirmCard>[0]['tasks'][number]

function html(courses: Partial<Course>[], tasks = [task]) {
  const qc = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } })
  qc.setQueryData(['courses', false], courses)
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TaskConfirmCard tasks={tasks} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function saveButton(h: string): string {
  const label = i18n.t('tasks.save')
  const re = new RegExp(`<button[^>]*>(?:(?!</button>).)*${label}(?:(?!</button>).)*</button>`, 's')
  return re.exec(h)?.[0] ?? ''
}

describe('TaskConfirmCard without a course', () => {
  beforeAll(async () => {
    await i18n.changeLanguage('vi')
  })

  it('shows a course picker and keeps Save disabled until one is chosen', () => {
    const h = html([{ id: 3, code: 'CSC10014', name: 'Tư duy tính toán' }])
    expect(h).toContain(i18n.t('tasks.pickCourse'))
    expect(h).toContain('CSC10014')
    expect(h).not.toContain('/settings?tab=courses')
    expect(saveButton(h)).toMatch(/ disabled(=|>)/)
  })

  it('points to adding a course when the student has none', () => {
    const h = html([])
    expect(h).toContain(i18n.t('tasks.noCourse'))
    expect(h).toContain('href="/settings?tab=courses"')
    expect(saveButton(h)).toMatch(/ disabled(=|>)/)
  })

  it('keeps Save enabled when the task already has a course', () => {
    const h = html([{ id: 3, code: 'CSC10014', name: 'x' }], [{ ...task, course_id: 3 }])
    expect(saveButton(h)).not.toMatch(/ disabled(=|>)/)
  })

  it('renders multiple tasks as a compact list without repeating full forms', () => {
    const h = html(
      [{ id: 3, code: 'CSC10002', name: 'Programming Techniques' }],
      [
        { ...task, course_id: 3, title: 'Tuần 1: Cơ bản', est_hours: 4 },
        { ...task, course_id: 3, title: 'Tuần 2: Hàm & Vòng lặp', est_hours: 5 },
      ],
    )
    expect(h).toContain('Tuần 1: Cơ bản')
    expect(h).toContain('Tuần 2: Hàm &amp; Vòng lặp')
    expect(h).toContain('2 nhiệm vụ · tổng 9 giờ')
    // Compact rows start collapsed (no full fieldset until Edit is clicked).
    expect(h).not.toContain('<fieldset')
    expect(h).toContain('aria-expanded="false"')
  })
})
