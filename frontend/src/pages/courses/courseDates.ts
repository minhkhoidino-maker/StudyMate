const VI_WEEKDAYS = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
const EN_WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/** Compact weekday + dd/mm date for course cards and detail stats (e.g. "T4, 09/12" / "Wed, 09/12"). */
export function formatCompactDate(iso: string, lang: string): string {
  const d = new Date(iso)
  const day = String(d.getDate()).padStart(2, '0')
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const wd = (lang.startsWith('vi') ? VI_WEEKDAYS : EN_WEEKDAYS)[d.getDay()]
  return `${wd}, ${day}/${month}`
}

/** Whole calendar days from `nowMs` (local midnight) to `iso` (local midnight). */
export function daysUntil(iso: string, nowMs: number): number {
  const now = new Date(nowMs)
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const target = new Date(iso)
  const targetStart = new Date(target.getFullYear(), target.getMonth(), target.getDate()).getTime()
  return Math.round((targetStart - todayStart) / 86_400_000)
}
