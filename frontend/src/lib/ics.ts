import type { StudyPlan, Task } from '../api/hooks/planner'

/** Build an iCalendar file of future planned sessions and download it (SCH-14). */
export function downloadIcs(plan: StudyPlan, tasks: Task[]): void {
  const now = new Date()
  const stamp = now
    .toISOString()
    .replace(/[-:]/g, '')
    .replace(/\.\d{3}/, '')
  const local = (date: string, time: string) =>
    `${date.replace(/-/g, '')}T${time.replace(/:/g, '').slice(0, 6)}`
  const escape = (text: string) => text.replace(/[\\,;]/g, (c) => `\\${c}`).replace(/\n/g, '\\n')
  const events = plan.sessions
    .filter((s) => s.status === 'planned' && new Date(`${s.on_date}T${s.end}`) > now)
    .map((s) => {
      const title = tasks.find((x) => x.id === s.task_id)?.title ?? 'Study'
      return [
        'BEGIN:VEVENT',
        `UID:studymate-${plan.id}-${s.id}@studymate`,
        `DTSTAMP:${stamp}`,
        `DTSTART:${local(s.on_date, s.start)}`,
        `DTEND:${local(s.on_date, s.end)}`,
        `SUMMARY:${escape(title)}`,
        `DESCRIPTION:${escape(s.reason)}`,
        'END:VEVENT',
      ].join('\r\n')
    })
  const body = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//StudyMate//Study plan//EN',
    ...events,
    'END:VCALENDAR',
  ].join('\r\n')
  const url = URL.createObjectURL(new Blob([body], { type: 'text/calendar' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'studymate-plan.ics'
  link.click()
  URL.revokeObjectURL(url)
}
