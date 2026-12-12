import { RotateCcw } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useAssets, useRestoreAsset } from '../../api/hooks/assets'
import { useShell } from '../../app/shellContext'
import { Loading } from '../../components/ui/States'
import { errorText } from '../../lib/apiError'
import { fmtDateTime } from '../../lib/time'

/** The Book's trash: assets deleted in the last 30 days, each with Restore. */
export function TrashDrawer({ bookId, onClose }: { bookId: number; onClose: () => void }) {
  const { t } = useTranslation()
  const { toast } = useShell()
  const trash = useAssets(bookId, true)
  const restore = useRestoreAsset(bookId)
  return (
    <div className="sm-wb-drawer" role="dialog" aria-label={t('board.trash')}>
      <div className="sm-wb-drawer-head">
        <div className="text-sm font-bold">{t('board.trash')}</div>
        <button
          type="button"
          className="sm-wb-btn ghost"
          aria-label={t('common.close')}
          onClick={onClose}
        >
          ✕
        </button>
      </div>
      <div className="sm-wb-drawer-body">
        {trash.isPending ? (
          <Loading />
        ) : (trash.data ?? []).length === 0 ? (
          <div className="p-4 text-center text-xs text-muted">{t('board.trashEmpty')}</div>
        ) : (
          trash.data!.map((a) => (
            <div key={a.id} className="sm-wb-list-card">
              <div className="mb-1 text-xs font-bold text-ink">{a.title}</div>
              <div className="mb-1.5 text-[10.5px] text-muted">
                {a.deleted_at ? fmtDateTime(a.deleted_at) : ''}
              </div>
              <button
                type="button"
                className="sm-wb-btn px-2 py-0.5 text-[11px]"
                onClick={() =>
                  restore.mutate(a.id, {
                    onSuccess: () => toast(t('board.restored', { title: a.title })),
                    onError: (e) => toast(errorText(t, e)),
                  })
                }
              >
                <RotateCcw size={12} aria-hidden /> {t('studio.restore')}
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
