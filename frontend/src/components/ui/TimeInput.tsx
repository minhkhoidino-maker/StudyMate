import { Clock } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'

import { formatTime, useTimeFormat } from '../../lib/dates'

const HOURS = Array.from({ length: 24 }, (_, i) => String(i).padStart(2, '0'))
const HOURS_12 = ['12', '01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11']

function minuteOptions(step: number, currentMinute: string): string[] {
  const set = new Set<string>()
  for (let m = 0; m < 60; m += step) {
    set.add(String(m).padStart(2, '0'))
  }
  if (currentMinute && /^\d{2}$/.test(currentMinute)) {
    set.add(currentMinute)
  }
  return Array.from(set).sort()
}

/** Parse flexible 24h or 12h input ('8', '19', '7p', '7:30 pm', '8h30', '0830') into 'HH:MM', or null. */
function parseTimeInput(raw: string): string | null {
  let s = raw.trim().toLowerCase()
  if (!s) return null

  let period: 'am' | 'pm' | null = null
  const periodMatch = s.match(/^(.*?)\s*(am|pm|a|p)$/)
  if (periodMatch && periodMatch[1].trim()) {
    s = periodMatch[1].trim()
    period = periodMatch[2].startsWith('p') ? 'pm' : 'am'
  }

  let h: number | null = null
  let m = 0

  const hourOnly = s.match(/^(\d{1,2})[:.,\-hg\s]*$/)
  if (hourOnly) {
    h = Number(hourOnly[1])
  } else if (/^\d{3,4}$/.test(s)) {
    const padded = s.padStart(4, '0')
    h = Number(padded.slice(0, 2))
    m = Number(padded.slice(2, 4))
  } else {
    const match = s.match(/^(\d{1,2})\s*[:.,\-hg\s]+\s*(\d{1,2})$/)
    if (match) {
      h = Number(match[1])
      m = Number(match[2])
    }
  }

  if (h === null || m < 0 || m > 59) return null
  if (period) {
    if (h < 1 || h > 12) return null
    if (period === 'am') h = h === 12 ? 0 : h
    else h = h === 12 ? 12 : h + 12
  } else if (h < 0 || h > 23) {
    return null
  }

  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

/** Snap 'HH:MM' to the nearest minute grid step, clamped within 00:00..23:(60-step). */
function snapToMinuteStep(hhmm: string, step: number): string {
  if (step <= 1) return hhmm
  const [hStr, mStr] = hhmm.split(':')
  const total = Number(hStr) * 60 + Number(mStr)
  const snapped = Math.min(Math.round(total / step) * step, 24 * 60 - step)
  const h = Math.floor(snapped / 60)
  const m = snapped % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

export type TimeInput24Props = {
  label?: string
  value: string // 'HH:MM' (or 'HH:MM:SS' or '')
  onChange: (value: string) => void
  minuteStep?: number
  allowEmpty?: boolean
  required?: boolean
  disabled?: boolean
  className?: string
  selectClassName?: string
  'aria-label'?: string
}

/** 24-hour time input: clears on focus for typing, with a clock-icon popover picker beside it. */
export function TimeInput24({
  label,
  value,
  onChange,
  minuteStep = 15,
  allowEmpty = false,
  required,
  disabled,
  className = '',
  selectClassName = '',
  'aria-label': ariaLabel,
}: TimeInput24Props) {
  const id = useId()
  const wrapRef = useRef<HTMLDivElement>(null)
  const cancelBlurRef = useRef(false)
  const timeFormat = useTimeFormat()
  const is12h = timeFormat === '12h'
  const clean = value ? value.slice(0, 5) : ''
  const displayValue = clean ? formatTime(clean, timeFormat) : ''
  const [focused, setFocused] = useState(false)
  const [draft, setDraft] = useState('')
  const [open, setOpen] = useState(false)

  const [hh = '', mm = ''] = clean.includes(':') ? clean.split(':') : ['', '']
  const minutes = minuteOptions(minuteStep, mm)
  const currentHourNum = hh ? Number(hh) : 0
  const currentPeriod: 'AM' | 'PM' = currentHourNum >= 12 ? 'PM' : 'AM'
  const currentHour12 = String(currentHourNum % 12 === 0 ? 12 : currentHourNum % 12).padStart(
    2,
    '0',
  )

  useEffect(() => {
    if (!open) return
    function onDocDown(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDocDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  function commitDraft() {
    setFocused(false)
    if (cancelBlurRef.current) {
      cancelBlurRef.current = false
      return
    }
    const trimmed = draft.trim()
    if (!trimmed) {
      if (allowEmpty) onChange('')
      return
    }
    const parsed = parseTimeInput(trimmed)
    if (parsed) onChange(snapToMinuteStep(parsed, minuteStep))
  }

  function pickHour(h: string) {
    onChange(`${h}:${mm || '00'}`)
  }

  function pickHour12(h12Str: string) {
    const h12 = Number(h12Str)
    const h24 =
      currentPeriod === 'AM' ? (h12 === 12 ? 0 : h12) : h12 === 12 ? 12 : h12 + 12
    onChange(`${String(h24).padStart(2, '0')}:${mm || '00'}`)
  }

  function pickPeriod(period: 'AM' | 'PM') {
    const base = hh ? Number(hh) % 12 : 0
    const h24 = period === 'PM' ? base + 12 : base
    onChange(`${String(h24).padStart(2, '0')}:${mm || '00'}`)
  }

  function pickMinute(m: string) {
    onChange(`${hh || '00'}:${m}`)
    setOpen(false)
  }

  return (
    <div ref={wrapRef} className={`relative flex flex-col gap-1.5 ${className}`}>
      {label && (
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
      )}
      <div
        className={`flex h-10 items-center rounded-md border border-line bg-surface focus-within:outline-2 focus-within:outline-accent ${selectClassName}`}
      >
        <input
          id={id}
          type="text"
          inputMode={is12h ? 'text' : 'numeric'}
          placeholder={is12h ? '--:-- --' : '--:--'}
          aria-label={ariaLabel ?? label ?? 'Time'}
          required={required}
          disabled={disabled}
          value={focused ? draft : displayValue}
          onFocus={() => {
            setFocused(true)
            setDraft('')
          }}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commitDraft}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              ;(e.currentTarget as HTMLInputElement).blur()
            } else if (e.key === 'Escape') {
              e.preventDefault()
              cancelBlurRef.current = true
              setDraft('')
              setFocused(false)
              ;(e.currentTarget as HTMLInputElement).blur()
            }
          }}
          className="h-full min-w-0 flex-1 bg-transparent px-2.5 text-sm text-ink tabular-nums placeholder:text-muted focus:outline-none"
        />
        <button
          type="button"
          disabled={disabled}
          aria-label={ariaLabel ? `${ariaLabel} picker` : label ? `${label} picker` : 'Pick time'}
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className="grid h-full w-9 shrink-0 place-items-center border-l border-line text-muted hover:bg-surface-2 hover:text-ink disabled:opacity-50"
        >
          <Clock size={15} strokeWidth={1.75} aria-hidden />
        </button>
      </div>

      {open && (
        <div
          role="dialog"
          aria-label={label ?? ariaLabel ?? 'Time picker'}
          className="absolute top-full right-0 z-50 mt-1 flex gap-1 rounded-md border border-line bg-surface p-1.5 shadow-lg"
        >
          <div className="flex max-h-48 flex-col overflow-y-auto pr-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            {(is12h ? HOURS_12 : HOURS).map((h) => (
              <button
                key={h}
                type="button"
                onClick={() => (is12h ? pickHour12(h) : pickHour(h))}
                className={`rounded px-2 py-1 text-xs tabular-nums ${
                  h === (is12h ? currentHour12 : hh)
                    ? 'bg-accent font-medium text-accent-ink'
                    : 'text-ink hover:bg-surface-2'
                }`}
              >
                {h}
              </button>
            ))}
          </div>
          <div className="w-px bg-line" />
          <div className="flex max-h-48 flex-col overflow-y-auto px-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            {minutes.map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => pickMinute(m)}
                className={`rounded px-2 py-1 text-xs tabular-nums ${
                  m === mm ? 'bg-accent font-medium text-accent-ink' : 'text-ink hover:bg-surface-2'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
          {is12h && (
            <>
              <div className="w-px bg-line" />
              <div className="flex flex-col gap-0.5 pl-1">
                {(['AM', 'PM'] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => pickPeriod(p)}
                    className={`rounded px-2 py-1 text-xs ${
                      p === currentPeriod
                        ? 'bg-accent font-medium text-accent-ink'
                        : 'text-ink hover:bg-surface-2'
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}

export type DateTimeInput24Props = {
  label: string
  value: string // 'YYYY-MM-DDTHH:MM'
  onChange: (value: string) => void
  required?: boolean
  className?: string
}

/** Date + 24-hour time input replacing native datetime-local (avoids AM/PM). */
export function DateTimeInput24({
  label,
  value,
  onChange,
  required,
  className = '',
}: DateTimeInput24Props) {
  const id = useId()
  const timeFormat = useTimeFormat()
  const [datePart = '', rawTime = '23:59'] = value.split('T')
  const timePart = rawTime.slice(0, 5) || '23:59'

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={id}
          type="date"
          required={required}
          value={datePart}
          onChange={(e) => e.target.value && onChange(`${e.target.value}T${timePart}`)}
          className="h-10 flex-1 rounded-md border border-line bg-surface px-3 text-ink tabular-nums"
        />
        <TimeInput24
          value={timePart}
          minuteStep={5}
          required={required}
          aria-label={label}
          className={`${timeFormat === '12h' ? 'w-36' : 'w-28'} shrink-0`}
          onChange={(nextTime) => onChange(`${datePart}T${nextTime}`)}
        />
      </div>
    </div>
  )
}
