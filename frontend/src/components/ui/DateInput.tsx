import { Calendar, ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { addDays, isoDate, parseDate, startOfWeek } from '../../lib/dates'

function formatDisplayDate(iso: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return ''
  const [y, m, d] = iso.split('-')
  return `${d}/${m}/${y}`
}

function validYMD(year: number, month: number, day: number): string | null {
  if (year < 1900 || year > 2100 || month < 1 || month > 12 || day < 1 || day > 31) return null
  const dt = new Date(year, month - 1, day)
  if (dt.getFullYear() !== year || dt.getMonth() !== month - 1 || dt.getDate() !== day) {
    return null
  }
  return `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

/** Parse 'YYYY-MM-DD', 'DD/MM/YYYY', 'DD-MM-YYYY', 'DD/MM', or 'DDMMYYYY' into 'YYYY-MM-DD'. */
function parseDateInput(raw: string, fallbackYear: number): string | null {
  const s = raw.trim()
  if (!s) return null

  const isoMatch = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/)
  if (isoMatch) {
    return validYMD(Number(isoMatch[1]), Number(isoMatch[2]), Number(isoMatch[3]))
  }

  const dmyMatch = s.match(/^(\d{1,2})[-/.](\d{1,2})(?:[-/.](\d{2,4}))?$/)
  if (dmyMatch) {
    const day = Number(dmyMatch[1])
    const month = Number(dmyMatch[2])
    let year = dmyMatch[3] ? Number(dmyMatch[3]) : fallbackYear
    if (dmyMatch[3] && dmyMatch[3].length === 2) year += 2000
    return validYMD(year, month, day)
  }

  if (/^\d{8}$/.test(s)) {
    return validYMD(Number(s.slice(4, 8)), Number(s.slice(2, 4)), Number(s.slice(0, 2)))
  }

  if (/^\d{4}$/.test(s)) {
    return validYMD(fallbackYear, Number(s.slice(2, 4)), Number(s.slice(0, 2)))
  }

  return null
}

export type DateInputProps = {
  label?: string
  value: string // 'YYYY-MM-DD' or ''
  onChange: (value: string) => void
  required?: boolean
  disabled?: boolean
  className?: string
  popoverAlign?: 'left' | 'right'
  'aria-label'?: string
}

/** Date input matching TimeInput24: clears on focus for typing, with a calendar popover picker. */
export function DateInput({
  label,
  value,
  onChange,
  required,
  disabled,
  className = '',
  popoverAlign = 'left',
  'aria-label': ariaLabel,
}: DateInputProps) {
  const { t, i18n } = useTranslation()
  const id = useId()
  const wrapRef = useRef<HTMLDivElement>(null)
  const cancelBlurRef = useRef(false)
  const [todayIso] = useState(() => isoDate(new Date()))
  const [focused, setFocused] = useState(false)
  const [draft, setDraft] = useState('')
  const [open, setOpen] = useState(false)
  const [viewMonth, setViewMonth] = useState<Date>(() => {
    const base = /^\d{4}-\d{2}-\d{2}$/.test(value) ? parseDate(value) : new Date()
    return new Date(base.getFullYear(), base.getMonth(), 1)
  })

  const displayValue = formatDisplayDate(value)
  const locale = i18n.language === 'vi' ? 'vi-VN' : 'en-GB'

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

  const weekdayNames = useMemo(
    () =>
      Array.from({ length: 7 }, (_, i) =>
        addDays(startOfWeek(parseDate(todayIso)), i).toLocaleDateString(locale, {
          weekday: 'short',
        }),
      ),
    [locale, todayIso],
  )

  const calendarDays = useMemo(() => {
    const first = startOfWeek(viewMonth)
    return Array.from({ length: 42 }, (_, i) => addDays(first, i))
  }, [viewMonth])

  function commitDraft() {
    setFocused(false)
    if (cancelBlurRef.current) {
      cancelBlurRef.current = false
      return
    }
    const trimmed = draft.trim()
    if (!trimmed) return
    const parsed = parseDateInput(trimmed, Number(todayIso.slice(0, 4)))
    if (parsed) onChange(parsed)
  }

  function toggleOpen() {
    if (!open) {
      const base = /^\d{4}-\d{2}-\d{2}$/.test(value) ? parseDate(value) : parseDate(todayIso)
      setViewMonth(new Date(base.getFullYear(), base.getMonth(), 1))
    }
    setOpen((o) => !o)
  }

  return (
    <div ref={wrapRef} className={`relative flex flex-col gap-1.5 ${className}`}>
      {label && (
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
      )}
      <div className="flex h-10 items-center rounded-md border border-line bg-surface focus-within:outline-2 focus-within:outline-accent">
        <input
          id={id}
          type="text"
          inputMode="numeric"
          placeholder="dd/mm/yyyy"
          aria-label={ariaLabel ?? label ?? 'Date'}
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
          aria-label={ariaLabel ? `${ariaLabel} picker` : label ? `${label} picker` : 'Pick date'}
          aria-expanded={open}
          onClick={toggleOpen}
          className="grid h-full w-9 shrink-0 place-items-center border-l border-line text-muted hover:bg-surface-2 hover:text-ink disabled:opacity-50"
        >
          <Calendar size={15} strokeWidth={1.75} aria-hidden />
        </button>
      </div>

      {open && (
        <div
          role="dialog"
          aria-label={label ?? ariaLabel ?? 'Date picker'}
          className={`absolute top-full z-50 mt-1 flex w-64 flex-col gap-2 rounded-md border border-line bg-surface p-2.5 shadow-lg ${
            popoverAlign === 'right' ? 'right-0' : 'left-0'
          }`}
        >
          <div className="flex items-center justify-between gap-1">
            <button
              type="button"
              aria-label={t('schedule.previous')}
              onClick={() =>
                setViewMonth((m) => new Date(m.getFullYear(), m.getMonth() - 1, 1))
              }
              className="grid size-7 place-items-center rounded text-muted hover:bg-surface-2 hover:text-ink"
            >
              <ChevronLeft size={15} strokeWidth={1.75} aria-hidden />
            </button>
            <span className="text-xs font-medium capitalize text-ink">
              {viewMonth.toLocaleDateString(locale, { month: 'long', year: 'numeric' })}
            </span>
            <button
              type="button"
              aria-label={t('schedule.next')}
              onClick={() =>
                setViewMonth((m) => new Date(m.getFullYear(), m.getMonth() + 1, 1))
              }
              className="grid size-7 place-items-center rounded text-muted hover:bg-surface-2 hover:text-ink"
            >
              <ChevronRight size={15} strokeWidth={1.75} aria-hidden />
            </button>
          </div>

          <div className="grid grid-cols-7 gap-0.5 text-center">
            {weekdayNames.map((w) => (
              <span key={w} className="pb-1 text-[11px] text-muted">
                {w}
              </span>
            ))}
            {calendarDays.map((d) => {
              const iso = isoDate(d)
              const inMonth = d.getMonth() === viewMonth.getMonth()
              const selected = iso === value
              const isToday = iso === todayIso
              return (
                <button
                  key={iso}
                  type="button"
                  onClick={() => {
                    onChange(iso)
                    setOpen(false)
                  }}
                  className={`grid h-7 place-items-center rounded text-xs tabular-nums ${
                    selected
                      ? 'bg-accent font-medium text-accent-ink'
                      : isToday
                        ? 'border border-accent/60 font-medium text-accent hover:bg-surface-2'
                        : inMonth
                          ? 'text-ink hover:bg-surface-2'
                          : 'text-muted/50 hover:bg-surface-2'
                  }`}
                >
                  {d.getDate()}
                </button>
              )
            })}
          </div>

          <button
            type="button"
            onClick={() => {
              onChange(todayIso)
              setOpen(false)
            }}
            className="rounded py-1 text-xs font-medium text-accent hover:bg-surface-2"
          >
            {t('schedule.today')}
          </button>
        </div>
      )}
    </div>
  )
}
