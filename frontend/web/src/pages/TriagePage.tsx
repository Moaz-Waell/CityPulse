import { useTranslation } from 'react-i18next'
import { TriageQueue } from '@/features/civic-triage'
import { PageHeader } from './PageHeader'

/** Triage & assignment for MANAGER (P5-05, light surface): queue tabs, drawer, dialogs. */
export function TriagePage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader title={t('pages.triage.title')} />
      <TriageQueue />
    </div>
  )
}
