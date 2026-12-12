import type { TFunction } from 'i18next'

import type { BookCard } from '../../api/hooks/books'
import type { StudySession, Task } from '../../api/hooks/planner'

/** A mission's title and Course: its task or Book by name, else its kind (sessions carry ids). */
export function sessionInfo(
  s: StudySession,
  t: TFunction,
  tasks: Task[] | undefined,
  cards: BookCard[] | undefined,
): { title: string; courseId: number | null; color: string | null; course: string | null } {
  const task = s.task_id ? tasks?.find((x) => x.id === s.task_id) : undefined
  const card = s.book_id ? cards?.find((c) => c.book.id === s.book_id) : undefined
  const courseCard = card ?? cards?.find((c) => c.book.course_id === task?.course_id)
  const title = task?.title ?? card?.book.name ?? t(`sessionKind.${s.kind}`)
  const prefix =
    s.kind === 'review' || s.kind === 'weak_review' || s.kind === 'cram' || s.kind === 'lesson'
      ? `${t(`sessionKind.${s.kind}`)} · `
      : ''
  return {
    title: task || card ? `${prefix}${title}` : title,
    courseId: task?.course_id ?? card?.book.course_id ?? null,
    color: courseCard?.course_color ?? null,
    course: courseCard ? courseCard.course_name : null,
  }
}

/** Calendar file of the given sessions (Export .ics, SCH-10). */
export function toIcs(
  rows: { id: number; date: string; start: string; end: string; title: string }[],
): string {
  const stamp = (d: string, t: string) =>
    `${d.replaceAll('-', '')}T${t.replaceAll(':', '').slice(0, 6).padEnd(6, '0')}`
  const esc = (v: string) => v.replace(/[\\;,]/g, (m) => `\\${m}`).replace(/\n/g, '\\n')
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//StudyMate//Schedule//EN']
  for (const r of rows) {
    lines.push(
      'BEGIN:VEVENT',
      `UID:studymate-session-${r.id}@studymate`,
      `DTSTART:${stamp(r.date, r.start)}`,
      `DTEND:${stamp(r.date, r.end)}`,
      `SUMMARY:${esc(r.title)}`,
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR')
  return lines.join('\r\n')
}
