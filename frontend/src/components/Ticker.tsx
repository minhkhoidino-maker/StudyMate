import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'

import type { TodayView } from '../api/hooks/dashboard'
import { hhmm } from '../lib/time'

/** The header's live ticker (prototype v7): today's next mission, lesson hours and deadlines,
 *  scrolling slowly; it stands still for reduced motion. */
export function Ticker({ today }: { today: TodayView | undefined }) {
  const { t } = useTranslation()
  const items: { key: string; label: string; text: string }[] = []
  if (today) {
    const now = new Date()
    const nowHm = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
    const left = today.sessions.filter((s) => s.status === 'planned')
    const next = left.find((s) => s.end.slice(0, 5) >= nowHm)
    if (next) {
      items.push({
        key: 'next',
        label: t('ticker.nextUp'),
        text: `${hhmm(next.start)}–${hhmm(next.end)} · ${next.reason || t(`sessionKind.${next.kind}`)}`,
      })
    }
    items.push({
      key: 'left',
      label: t('ticker.missions'),
      text: t('ticker.left', { count: left.length }),
    })
    for (const h of today.lesson_hours.slice(0, 3)) {
      items.push({
        key: `lh${h.task_id}`,
        label: t('ticker.inClass'),
        text: `${hhmm(h.start)} · ${h.title}`,
      })
    }
    for (const d of today.deadlines.slice(0, 4)) {
      items.push({
        key: `d${d.task_id}`,
        label: t(`risk.${d.risk}`),
        text: `${d.title} · ${t('ticker.hoursLeft', { count: Math.round(d.hours_left) })}`,
      })
    }
    if (today.rest_day)
      items.unshift({ key: 'rest', label: t('ticker.restDay'), text: t('ticker.restDayText') })
  }

  const seq = (hidden: boolean) => (
    <div className="dash-ticker-seq" aria-hidden={hidden || undefined}>
      {items.map((it, i) => (
        <Fragment key={it.key}>
          {i > 0 && <span className="dash-ticker-sep">◆</span>}
          <span>
            {it.label}: <strong>{it.text}</strong>
          </span>
        </Fragment>
      ))}
    </div>
  )

  return (
    <div className="dash-glass-ticker" role="marquee" aria-label={t('ticker.label')}>
      <span className="dash-ticker-dot" aria-hidden />
      <div className="dash-ticker-viewport">
        {items.length > 0 ? (
          <div className="dash-ticker-track sm-ticker-run">
            {seq(false)}
            {seq(true)}
          </div>
        ) : (
          <div className="dash-ticker-seq">{t('ticker.quiet')}</div>
        )}
      </div>
    </div>
  )
}
