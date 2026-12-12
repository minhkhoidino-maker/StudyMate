import i18n from '../i18n'

/** "13:30:00" → "13:30". */
export function hhmm(time: string): string {
  return time.slice(0, 5)
}

/** Minutes between two "HH:MM[:SS]" times on the same day. */
export function minutesBetween(start: string, end: string): number {
  const [sh, sm] = start.split(':').map(Number)
  const [eh, em] = end.split(':').map(Number)
  return eh * 60 + em - (sh * 60 + sm)
}

/** Local date as YYYY-MM-DD (FreeSlot / StudySession dates are local wall-clock). */
export function isoDate(d: Date = new Date()): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** "1h 55m" from minutes. */
export function duration(minutes: number): string {
  const m = Math.max(0, Math.round(minutes))
  const h = Math.floor(m / 60)
  const r = m % 60
  if (!h) return `${r}m`
  return r ? `${h}h ${r}m` : `${h}h`
}

/** Whole days from today to a date (negative = past). */
export function daysUntil(date: string): number {
  const d = new Date(date.length === 10 ? `${date}T00:00:00` : date)
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  d.setHours(0, 0, 0, 0)
  return Math.round((d.getTime() - today.getTime()) / 86_400_000)
}

type When = string | number | Date

/** Date and time in the app's language, not the browser's (Intl, guidelines pass). */
export function fmtDateTime(v: When): string {
  return new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(v),
  )
}

/** Date in the app's language. */
export function fmtDate(v: When): string {
  return new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(new Date(v))
}

/** "14:05" style time in the app's language. */
export function fmtTime(v: When = new Date()): string {
  return new Intl.DateTimeFormat(i18n.language, { hour: '2-digit', minute: '2-digit' }).format(
    new Date(v),
  )
}
