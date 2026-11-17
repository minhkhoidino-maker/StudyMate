import { useTranslation } from 'react-i18next'

/** The switch shown next to the Practice buttons. */
export function StopToggle({
  value,
  onChange,
}: {
  value: boolean
  onChange: (v: boolean) => void
}) {
  const { t } = useTranslation()
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm">
      <input
        type="checkbox"
        checked={value}
        onChange={(e) => onChange(e.target.checked)}
        className="size-4 accent-(--color-accent)"
      />
      <span>{t('exams.stopAt3')}</span>
    </label>
  )
}
