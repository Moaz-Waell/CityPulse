import { useTranslation } from 'react-i18next'
import { DisputesList } from '@/features/disputes-review'
import { PageHeader } from './PageHeader'

/** Disputes review for MANAGER (P5-05, light surface): filter chips, 3-pane cards, decision dialog. */
export function DisputesPage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
      <PageHeader title={t('pages.disputes.title')} />
      <DisputesList />
    </div>
  )
}
