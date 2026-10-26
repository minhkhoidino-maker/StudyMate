/** Date helpers. Local wall-clock dates are 'YYYY-MM-DD' strings, like the API (FreeSlot, StudySession). */

/** 'YYYY-MM-DD' for a Date in the browser's time zone. */
export function isoDate(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** Parse 'YYYY-MM-DD' as a local date (no UTC shift). */
export function parseDate(value: string): Date {
  const [y, m, d] = value.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function addDays(d: Date, days: number): Date {
  const copy = new Date(d)
  copy.setDate(copy.getDate() + days)
  return copy
}

/** Monday of the week that contains d. */
export function startOfWeek(d: Date): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  return addDays(copy, -((copy.getDay() + 6) % 7))
}

/** Minutes since midnight for 'HH:MM[:SS]'. */
export function toMinutes(time: string): number {
  const [h, m] = time.split(':').map(Number)
  return h * 60 + m
}

/** 'HH:MM:00' for minutes since midnight. */
export function fromMinutes(minutes: number): string {
  const h = String(Math.floor(minutes / 60)).padStart(2, '0')
  const m = String(minutes % 60).padStart(2, '0')
  return `${h}:${m}:00`
}

/** 'HH:MM' for display. */
export function hhmm(time: string): string {
  return time.slice(0, 5)
}

/** Monday = 0 … Sunday = 6, like the API's `weekday`. */
export function weekday(d: Date): number {
  return (d.getDay() + 6) % 7
}

/** Days and hours left until an ISO datetime, never negative. */
export function countdown(iso: string, now = new Date()): { days: number; hours: number } {
  const ms = Math.max(new Date(iso).getTime() - now.getTime(), 0)
  const hours = Math.floor(ms / 3_600_000)
  return { days: Math.floor(hours / 24), hours: hours % 24 }
}

/** Localized short date, e.g. "Mon 27 Oct" / "T2, 27 thg 10". */
export function shortDate(d: Date | string, lang: string): string {
  const date = typeof d === 'string' ? (d.length === 10 ? parseDate(d) : new Date(d)) : d
  return date.toLocaleDateString(lang === 'vi' ? 'vi-VN' : 'en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
}

/** Localized date + time for deadlines. */
export function dateTime(iso: string, lang: string): string {
  return new Date(iso).toLocaleString(lang === 'vi' ? 'vi-VN' : 'en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Value for <input type="datetime-local"> from a Date. */
export function toLocalInput(d: Date): string {
  return `${isoDate(d)}T${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** ISO string with the browser's offset from a datetime-local value (the API needs a timezone). */
export function fromLocalInput(value: string): string {
  return new Date(value).toISOString()
}
