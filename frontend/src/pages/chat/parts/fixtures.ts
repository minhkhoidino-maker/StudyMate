import type { QuizResult, LessonView } from '../../../api/lessonTypes'
import type { MessagePart } from './MessageParts'

/*
 * Mock data for the CHT-17 chat parts and lesson tab, shaped like schema v1.17 and the examples in
 * docs/agents/agent1/message-parts.md. Used by the unit tests and the e2e preview sheet until the
 * orchestrator endpoints exist. Nothing here is server-only content (no expected answers,
 * misconceptions, example seeds or reference solutions).
 */

export const TEACHING_TEXT =
  'Một **con trỏ** giữ địa chỉ của một *biến* khác. Viết `int* p = &x;` thì `p` trỏ tới `x`.'

export const TEACHING_PARTS: MessagePart[] = [
  {
    kind: 'unit_progress',
    id: 'up',
    lesson_id: 41,
    mode: 'lesson',
    unit_index: 2,
    unit_count: 3,
    sub_unit_index: 1,
    sub_unit_count: 4,
    title: 'Con trỏ và địa chỉ',
    status: 'teaching',
    minutes_left: 45,
  },
  {
    kind: 'term_block',
    id: 'tb-2-1',
    unit_index: 2,
    sub_unit_index: 1,
    terms: [
      {
        term_id: 't5',
        term: 'con trỏ',
        definition: 'biến lưu địa chỉ của một biến khác',
        example: 'int* p = &x;',
        page: 7,
        file_name: 'OOP_week4.pdf',
        chunk_id: 812,
        status: 'new',
        unit_index: 2,
        sub_unit_index: 1,
      },
      {
        term_id: 't2',
        term: 'biến',
        definition: 'một ô nhớ có tên, giữ một giá trị',
        example: '',
        page: 3,
        file_name: 'OOP_week4.pdf',
        chunk_id: 640,
        status: 'recall',
        unit_index: 1,
        sub_unit_index: 1,
      },
    ],
  },
  { kind: 'text', id: 'text' },
  {
    kind: 'unit_quiz',
    id: 'q-2',
    quiz_id: 'L41-U2-1',
    lesson_id: 41,
    unit_index: 2,
    items: [
      {
        item_id: 'i1',
        type: 'multiple_choice',
        text: 'Con trỏ lưu gì?',
        options: ['Giá trị của biến', 'Địa chỉ của biến', 'Kiểu của biến', 'Tên của biến'],
        term_id: 't5',
        from_earlier_unit: false,
      },
      {
        item_id: 'i2',
        type: 'true_false',
        text: 'Mỗi biến có một địa chỉ trong bộ nhớ.',
        term_id: 't2',
        from_earlier_unit: true,
      },
      {
        item_id: 'i3',
        type: 'fill_blank',
        text: 'Toán tử ___ lấy địa chỉ của một biến.',
        term_id: 't5',
        from_earlier_unit: false,
      },
    ],
  },
  {
    kind: 'choices',
    id: 'rate',
    purpose: 'self_rating',
    options: [
      { label: 'Hiểu rồi', value: 'got_it' },
      { label: 'Còn mơ hồ', value: 'unclear' },
    ],
  },
]

export const OFFER_PARTS: MessagePart[] = [
  { kind: 'text', id: 'text' },
  {
    kind: 'revisit_offer',
    id: 'rv',
    text: 'Hẹn ôn lại con trỏ vào Thứ Năm 19:00–19:30 nhé?',
    topic: 'con trỏ',
    slot: { on_date: '2026-12-03', start: '19:00:00', end: '19:30:00' },
    card: {
      type: 'task_confirm',
      payload: {
        tasks: [
          {
            title: 'Ôn lại: con trỏ',
            kind: 'self_study',
            deadline: '2026-12-03T12:30:00Z',
            estimated_hours: 0.5,
            course_id: null,
          },
        ],
        warnings: [],
      },
    } as never,
  },
  { kind: 'future_part_kind', id: 'x' } as never, // unknown kinds are skipped
]

export const SAFETY_PARTS: MessagePart[] = [
  { kind: 'text', id: 'text' },
  {
    kind: 'safety_banner',
    id: 'sb',
    level: 'crisis',
    contacts: [
      { label: 'Cấp cứu', number: '115' },
      { label: 'Tổng đài quốc gia bảo vệ trẻ em', number: '111' },
    ],
  },
]

export const QUIZ_RESULT: QuizResult = {
  quiz_id: 'L41-U2-1',
  score: 0.67,
  passed: true,
  results: [
    { item_id: 'i1', correct: true, credit: 1, answer: 'Địa chỉ của biến', explanation: '' },
    {
      item_id: 'i2',
      correct: true,
      credit: 1,
      answer: 'Đúng',
      explanation: '',
    },
    {
      item_id: 'i3',
      correct: false,
      credit: 0,
      answer: '&',
      explanation: 'Dấu & đứng trước tên biến cho ra địa chỉ của nó.',
      source: {
        file_id: 7,
        file_name: 'OOP_week4.pdf',
        page: 7,
        chunk_id: 812,
        score: 0.82,
        snippet: '',
      },
    },
  ],
}

export const LESSON: LessonView = {
  lesson_id: 41,
  mode: 'lesson',
  status: 'active',
  title: 'OOP tuần 4: con trỏ',
  files: [{ id: 7, name: 'OOP_week4.pdf' }],
  level: 'university',
  units: [
    {
      index: 1,
      title: 'Biến và bộ nhớ',
      goal: 'Biết biến nằm ở đâu trong bộ nhớ',
      minutes: 20,
      status: 'done',
      // [Antigravity 2026-11-28 CHT-17] Match generated SubUnitView.goal: string.
      sub_units: [
        { index: 1, title: 'Biến là gì', goal: '', minutes: 10, status: 'done' },
        { index: 2, title: 'Địa chỉ ô nhớ', goal: '', minutes: 10, status: 'weak' },
      ],
    },
    {
      index: 2,
      title: 'Con trỏ',
      goal: 'Dùng con trỏ để đọc và sửa một biến',
      minutes: 35,
      status: 'teaching',
      sub_units: [
        { index: 1, title: 'Con trỏ và địa chỉ', goal: '', minutes: 10, status: 'teaching' },
        { index: 2, title: 'Toán tử *', goal: '', minutes: 10, status: 'pending' },
        { index: 3, title: 'Con trỏ null', goal: '', minutes: 15, status: 'pending' },
      ],
    },
    {
      index: 3,
      title: 'Con trỏ và mảng',
      goal: 'Duyệt mảng bằng con trỏ',
      minutes: 25,
      status: 'pending',
      sub_units: [
        { index: 1, title: 'Tên mảng là địa chỉ', goal: '', minutes: 10, status: 'pending' },
        { index: 2, title: 'Cộng con trỏ', goal: '', minutes: 15, status: 'pending' },
      ],
    },
  ],
  current_unit: 2,
  current_sub_unit: 1,
  minutes_total: 80,
  minutes_left: 60,
  terms: [
    {
      term_id: 't2',
      term: 'biến',
      definition: 'một ô nhớ có tên, giữ một giá trị',
      example: '',
      page: 3,
      file_name: 'OOP_week4.pdf',
      status: 'recall',
      unit_index: 1,
      sub_unit_index: 1,
    },
  ],
  weak: ['Địa chỉ ô nhớ'],
  subgoals: [],
}
