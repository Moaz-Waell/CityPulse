import { useTranslation } from 'react-i18next'
import {
  CrewRatingsTable,
  HeatmapPanel,
  KpiRow,
  kpiValues,
  PeriodChips,
  ResponseTimesPanel,
  useAnalyticsFilters,
  useCategories,
  useCrewNames,
  useCrewRatings,
  useOpenDefectsKpi,
  useOpenDisputeCount,
  useResponseTimes,
} from '@/features/analytics'
import { PageHeader } from './PageHeader'

/**
 * FR-14 analytics for the manager (P6-02, DESIGN_SYSTEM §7 layout): KPI row → heatmap (2/3) next
 * to the response-time bars → crew ratings. Filters live in the URL; each panel loads on its own.
 */
export function AnalyticsPage() {
  const { t } = useTranslation()
  const { filters, window, setFilters } = useAnalyticsFilters()
  const categories = useCategories(true)
  const crews = useCrewNames()
  const openDefects = useOpenDefectsKpi()
  // Same keys as the panels below: TanStack shares one request per key.
  const times = useResponseTimes(filters.group, window)
  const ratings = useCrewRatings(window)
  const disputes = useOpenDisputeCount()
  const values = kpiValues({
    heatmap: openDefects.data,
    times: times.data,
    ratings: ratings.data,
    openDisputes: disputes.data,
  })

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-auto pb-6">
      <PageHeader
        title={t('pages.analytics.title')}
        actions={<PeriodChips value={filters.period} onChange={(period) => setFilters({ period })} />}
      />
      <p className="-mt-3 px-6 pb-4 text-caption text-text-muted">{t('analytics.caption')}</p>
      <div className="flex flex-col gap-4 px-6">
        <KpiRow values={values} />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <HeatmapPanel
            className="lg:col-span-2"
            mode={filters.map}
            onModeChange={(map) => setFilters({ map })}
            period={filters.period}
            window={window}
            categoryId={filters.categoryId}
            onCategoryChange={(categoryId) => setFilters({ categoryId })}
            categories={categories.data}
          />
          <ResponseTimesPanel
            group={filters.group}
            onGroupChange={(group) => setFilters({ group })}
            window={window}
            crews={crews.data}
            categories={categories.data}
          />
        </div>
        <CrewRatingsTable window={window} crews={crews.data} />
      </div>
    </div>
  )
}
