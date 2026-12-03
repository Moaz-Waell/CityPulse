import { ChartBar } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState, CpSkeleton } from '@/shared/design-system'
import { PageHeader } from './PageHeader'

/** Placeholder for FR-14 analytics (manager surface, light by default). KPIs + heatmap come in P6-02. */
export function AnalyticsPage() {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t('pages.analytics.title')} />
      <div className="flex flex-col gap-6 px-6">
        <div className="grid grid-cols-4 gap-4" aria-hidden>
          <CpSkeleton className="h-20 w-full" />
          <CpSkeleton className="h-20 w-full" />
          <CpSkeleton className="h-20 w-full" />
          <CpSkeleton className="h-20 w-full" />
        </div>
        <CpEmptyState icon={ChartBar} title={t('pages.analytics.emptyTitle')} help={t('pages.analytics.emptyHelp')} />
      </div>
    </>
  )
}
