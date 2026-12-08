import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertDrawer, HistoryList } from '@/features/emergency-live'
import { useSession } from '@/shared/auth/session'
import { PageHeader } from './PageHeader'

/** SOS history (R8) for DISPATCHER and MANAGER: `GET /history` + read-only `GET /{id}` detail. */
export function DispatcherHistoryPage() {
  const { t } = useTranslation()
  const userId = useSession((s) => s.user?.id ?? null)
  const [alertId, setAlertId] = useState<string | null>(null)
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
      <PageHeader title={t('dispatcher.history.title')} />
      <div className="max-w-console px-6 pb-6">
        <HistoryList onOpen={setAlertId} />
      </div>
      <AlertDrawer alertId={alertId} onClose={() => setAlertId(null)} userId={userId} />
    </div>
  )
}
