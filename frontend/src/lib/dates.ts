import { useSyncExternalStore } from 'react'

export type TimeFormat = '24h' | '12h'

const TIME_FORMAT_KEY = 'studymate.timeFormat'
const listeners = new Set<() => void>()

/** Read the persisted time display format ('24h' default). */
export function getTimeFormat(): TimeFormat {
  try {
    return localStorage.getItem(TIME_FORMAT_KEY) === '12h' ? '12h' : '24h'
  } catch {
    return '24h'
  }
}

/** Persist the time display format and notify subscribed components. */
export function setTimeFormat(format: TimeFormat): void {
  try {
    localStorage.setItem(TIME_FORMAT_KEY, format)
  } catch {
    // storage blocked
  }
  listeners.forEach((fn) => fn())
}

function subscribeTimeFormat(cb: () => void): () => void {
  listeners.add(cb)
  const onStorage = (e: StorageEvent) => {
    if (e.key === TIME_FORMAT_KEY) cb()
  }
  window.addEventListener('storage', onStorage)
  return () => {
    listeners.delete(cb)
    window.removeEventListener('storage', onStorage)
  }
}

/** Subscribe to the user's 24h / 12h (AM/PM) display preference. */
export function useTimeFormat(): TimeFormat {
  return useSyncExternalStore(subscribeTimeFormat, getTimeFormat, () => '24h')
}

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

/** 'HH:MM' for internal values. */
export function hhmm(time: string): string {
  return time.slice(0, 5)
}

/** Format 'HH:MM[:SS]' for display in 24h or 12h (AM/PM). */
export function formatTime(time: string, format: TimeFormat = getTimeFormat()): string {
  const clean = time.slice(0, 5)
  if (format === '24h') return clean
  const [hStr, mStr] = clean.split(':')
  const h = Number(hStr)
  if (Number.isNaN(h)) return clean
  const period = h >= 12 ? 'PM' : 'AM'
  const h12 = h % 12 === 0 ? 12 : h % 12
  return `${h12}:${mStr ?? '00'} ${period}`
}

/** Format a time range ('HH:MM'–'HH:MM') compactly in 24h or 12h (AM/PM). */
export function formatTimeRange(
  start: string,
  end: string,
  format: TimeFormat = getTimeFormat(),
): string {
  if (format === '24h') return `${start.slice(0, 5)}–${end.slice(0, 5)}`
  const s = formatTime(start, '12h')
  const e = formatTime(end, '12h')
  const sPeriod = s.slice(-2)
  const ePeriod = e.slice(-2)
  if (sPeriod === ePeriod) return `${s.slice(0, -3)}–${e}`
  return `${s}–${e}`
}

/** Format a whole hour (0..23) for calendar/grid axes. */
export function formatHour(hour: number, format: TimeFormat = getTimeFormat()): string {
  if (format === '24h') return `${String(hour).padStart(2, '0')}:00`
  const period = hour >= 12 ? 'PM' : 'AM'
  const h12 = hour % 12 === 0 ? 12 : hour % 12
  return `${h12} ${period}`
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
export function dateTime(
  iso: string,
  lang: string,
  format: TimeFormat = getTimeFormat(),
): string {
  return new Date(iso).toLocaleString(lang === 'vi' ? 'vi-VN' : 'en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: format === '12h' ? 'numeric' : '2-digit',
    minute: '2-digit',
    hour12: format === '12h',
    hourCycle: format === '12h' ? 'h12' : 'h23',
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
