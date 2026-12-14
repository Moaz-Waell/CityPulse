import { useTranslation } from 'react-i18next'
import { FilterBar, TicketDrawer, TicketMap, TicketTable, useCivicMap } from '@/features/civic-map'
import { isProblemError } from '@/shared/api/problem'
import { CpErrorState } from '@/shared/design-system'

/**
 * Civic ticket map for DISPATCHER and MANAGER (P3-04, light surface): filter bar on top, map
 * (≈ 60 %) and table (≈ 40 %) side by side from 1280 px, stacked in the same shares of the height
 * below; drawer from the end side.
 */
export function CivicMapPage() {
  const { t } = useTranslation()
  const civic = useCivicMap()
  const { tickets, filters } = civic
  const items = tickets.data?.items ?? []
  const error = tickets.error ?? civic.categories.error
  const noGroups = filters.groups.length === 0

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <h1 className="sr-only">{t('pages.civic.title')}</h1>
      <FilterBar
        filters={filters}
        categories={civic.categories.data ?? []}
        zones={civic.isManager ? (civic.zones.data ?? []) : null}
        onChange={civic.setFilters}
        onClear={civic.clear}
      />
      <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
        <section className="relative min-h-0 flex-3 xl:w-3/5 xl:flex-none" aria-label={t('civic.map.label')}>
          <TicketMap
            tickets={noGroups ? [] : items}
            categoryName={civic.ctx.categoryName}
            selectedId={civic.selectedId}
            onSelect={civic.select}
            initialView={civic.initialView}
            onViewChange={civic.onViewChange}
            zoneBoundary={civic.zoneBoundary}
            mapRef={civic.mapRef}
          />
          {tickets.data?.truncated && !noGroups ? (
            <p
              role="status"
              className="absolute inset-x-0 top-3 mx-auto w-fit rounded-sm bg-surface-raised px-3 py-1 text-label text-text shadow-e2"
            >
              {t('civic.map.truncated')}
            </p>
          ) : null}
        </section>
        <section
          className="flex min-h-0 min-w-0 flex-2 flex-col gap-2 border-border p-4 xl:w-2/5 xl:flex-none xl:border-s"
          aria-label={t('civic.table.caption')}
        >
          <p className="text-caption text-text-muted tnum" aria-live="polite">
            {tickets.isFetching && !tickets.data ? t('civic.map.loading') : t('civic.table.count', { count: noGroups ? 0 : items.length })}
          </p>
          {error && !noGroups ? (
            <CpErrorState
              title={isProblemError(error) ? error.title : t('common.tryAgain')}
              description={isProblemError(error) ? error.detail : undefined}
              onRetry={
                isProblemError(error) && error.retryable
                  ? () => {
                      void tickets.refetch()
                      void civic.categories.refetch()
                    }
                  : undefined
              }
            />
          ) : (
            <TicketTable
              tickets={noGroups ? [] : items}
              selectedId={civic.selectedId}
              onSelect={civic.selectAndFly}
              ctx={civic.ctx}
              emptyHelp={noGroups ? t('civic.filters.noGroups') : undefined}
            />
          )}
        </section>
      </div>
      <TicketDrawer
        ticketId={civic.selectedId}
        onClose={() => civic.select(null)}
        categoryName={civic.ctx.categoryName}
        zoneLabel={civic.ctx.zoneLabel}
      />
    </div>
  )
}
