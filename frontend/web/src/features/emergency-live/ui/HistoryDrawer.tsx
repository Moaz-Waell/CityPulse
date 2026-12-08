import { useTranslation } from 'react-i18next'
import { CpDrawer } from '@/shared/design-system'
import { HistoryList } from './HistoryList'

export interface HistoryDrawerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Opens the read-only alert detail. */
  onOpenAlert: (id: string) => void
}

/** R8: the "History" drawer of the live console (MANAGER uses the /dispatcher/history page). */
export function HistoryDrawer({ open, onOpenChange, onOpenAlert }: HistoryDrawerProps) {
  const { t } = useTranslation()
  return (
    <CpDrawer open={open} onOpenChange={onOpenChange} title={t('dispatcher.history.title')}>
      {open ? <HistoryList onOpen={onOpenAlert} /> : null}
    </CpDrawer>
  )
}
