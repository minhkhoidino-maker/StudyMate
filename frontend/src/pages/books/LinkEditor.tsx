import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useCreateLink, useDeleteLink, type AssetLink } from '../../api/hooks/assets'
import { useShell } from '../../app/shellContext'
import { errorText } from '../../lib/apiError'

/** Edit an arrow's label and kind, or delete it. The API has no PATCH for arrows, so a change
 *  replaces the arrow with a new one. */
export function LinkEditor({
  bookId,
  link,
  onClose,
}: {
  bookId: number
  link: AssetLink
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const create = useCreateLink(bookId)
  const remove = useDeleteLink(bookId)
  const [label, setLabel] = useState(link.label ?? '')
  const [kind, setKind] = useState(link.kind)

  async function save() {
    try {
      await remove.mutateAsync(link.id)
      await create.mutateAsync({
        from_asset_id: link.from_asset_id,
        to_asset_id: link.to_asset_id,
        label: label.trim() || null,
        kind,
      })
      onClose()
    } catch (e) {
      toast(errorText(t, e))
    }
  }

  return (
    <div
      className="sm-wb-popover-backdrop"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        className="sm-wb-modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="link-edit-title"
      >
        <h3 className="sm-wb-modal-title" id="link-edit-title">
          {t('board.editArrowTitle')}
        </h3>
        <label className="sm-wb-panel-label" htmlFor="link-label">
          {t('board.arrowLabel')}
        </label>
        <input
          id="link-label"
          className="sm-wb-input mb-3"
          value={label}
          placeholder={t('board.arrowLabelHint')}
          onChange={(e) => setLabel(e.target.value)}
        />
        <div className="sm-wb-setting-row mb-3" role="radiogroup" aria-label={t('board.arrowKind')}>
          {(['related', 'prerequisite'] as const).map((k) => (
            <label key={k} className="flex items-center gap-1.5 text-xs">
              <input
                type="radio"
                name="link-kind"
                checked={kind === k}
                onChange={() => setKind(k)}
              />{' '}
              {t(k === 'related' ? 'board.related' : 'board.prereq')}
            </label>
          ))}
        </div>
        <div className="flex justify-between gap-2">
          <button
            type="button"
            className="sm-wb-btn rust"
            onClick={() => remove.mutate(link.id, { onSuccess: onClose })}
          >
            {t('board.deleteArrow')}
          </button>
          <div className="flex gap-2">
            <button type="button" className="sm-wb-btn" onClick={onClose}>
              {t('common.cancel')}
            </button>
            <button type="button" className="sm-wb-btn primary" onClick={() => void save()}>
              {t('common.save')}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
