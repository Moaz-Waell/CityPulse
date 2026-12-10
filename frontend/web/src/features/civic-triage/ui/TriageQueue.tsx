import { Tray } from '@phosphor-icons/react'
import * as Tabs from '@radix-ui/react-tabs'
import { useTranslation } from 'react-i18next'
import { ticketRef } from '@/entities/ticket'
import { isProblemError } from '@/shared/api/problem'
import {
  cn,
  type CpColumn,
  CpButton,
  CpDataTable,
  CpEmptyState,
  CpErrorState,
  CpStatusBadge,
} from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import { useCategories, useTriageQueue, useZones } from '../api/queries'
import type { TicketListItem } from '../api/triageApi'
import { ageLabel, categoryLabel, zoneLabel } from '../model/labels'
import { TRIAGE_TABS, type TriageTab } from '../model/queue'
import { useQueueParams } from '../model/useQueueParams'
import { TriageDrawer } from './TriageDrawer'

const SELECT =
  'h-8 rounded-sm border border-border-strong bg-surface px-2 text-body text-text focus-visible:focus-ring'

/**
 * Triage queue (P5-05 R1): tabs New / Triaged / Reopened / Assigned (URL `?tab=`), category and
 * zone filters, newest first, 50 per page with "Load more"; a row opens the detail drawer.
 */
export function TriageQueue() {
  const { t, i18n } = useTranslation()
  const { filters, selectedId, setFilters, select } = useQueueParams()
  const categories = useCategories()
  const zones = useZones()
  const queue = useTriageQueue(filters)
  const rows = queue.data?.pages.flatMap((p) => p.items) ?? []

  const columns: CpColumn<TicketListItem>[] = [
    {
      key: 'ref',
      header: t('triage.table.ref'),
      cell: (row) => {
        const ref = ticketRef(row.id)
        return (
          <button
            type="button"
            data-testid={`triage-open-${row.id}`}
            aria-label={t('triage.table.open', { ref })}
            onClick={(e) => {
              e.stopPropagation()
              select(row.id)
            }}
            className="rounded-xs font-mono text-mono tnum whitespace-nowrap text-primary hover:underline focus-visible:focus-ring"
          >
            {ref}
          </button>
        )
      },
    },
    {
      key: 'category',
      header: t('triage.table.category'),
      cell: (row) => <span className="whitespace-nowrap">{categoryLabel(t, categories.data, row.category_id)}</span>,
    },
    {
      key: 'severity',
      header: t('triage.table.severity'),
      cell: (row) => t(`civic.severity.${row.severity}`, { defaultValue: row.severity }),
    },
    { key: 'status', header: t('triage.table.status'), cell: (row) => <CpStatusBadge kind="ticket" status={row.status} /> },
    { key: 'zone', header: t('triage.table.zone'), cell: (row) => zoneLabel(t, zones.data, row.zone_id) },
    { key: 'upvotes', header: t('triage.table.upvotes'), numeric: true, align: 'end', cell: (row) => row.upvote_count },
    {
      key: 'age',
      header: t('triage.table.age'),
      align: 'end',
      cell: (row) => (
        <time
          dateTime={row.created_at}
          title={formatDateTime(row.created_at, i18n.language)}
          className="tnum whitespace-nowrap"
        >
          {ageLabel(t, row.created_at)}
        </time>
      ),
    },
  ]

  const error = queue.error
  const panel = (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <p className="text-caption text-text-muted tnum" aria-live="polite">
        {queue.isPending ? t('triage.table.loading') : t('triage.table.count', { count: rows.length })}
      </p>
      {error && !queue.data ? (
        <CpErrorState
          title={isProblemError(error) ? error.title : t('triage.problems.generic')}
          description={isProblemError(error) ? error.detail : undefined}
          onRetry={isProblemError(error) && error.retryable ? () => void queue.refetch() : undefined}
        />
      ) : (
        <CpDataTable
          columns={columns}
          rows={rows}
          getRowId={(row) => row.id}
          selectedId={selectedId}
          onRowClick={(row) => select(row.id)}
          caption={t('triage.table.caption')}
          className="min-h-0 flex-1"
          empty={<CpEmptyState icon={Tray} title={t('triage.table.empty')} help={t('triage.table.emptyHelp')} />}
        />
      )}
      {queue.hasNextPage ? (
        <div className="flex justify-center">
          <CpButton
            variant="secondary"
            size="dense"
            data-testid="triage-load-more"
            loading={queue.isFetchingNextPage}
            onClick={() => void queue.fetchNextPage()}
          >
            {t('triage.table.loadMore')}
          </CpButton>
        </div>
      ) : null}
    </div>
  )

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 px-6 pb-6">
      <Tabs.Root
        value={filters.tab}
        onValueChange={(v) => setFilters({ tab: v as TriageTab })}
        className="flex min-h-0 flex-1 flex-col gap-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs.List aria-label={t('triage.tabs.label')} data-testid="triage-tabs" className="flex gap-1 border-b border-border">
            {TRIAGE_TABS.map((tab) => (
              <Tabs.Trigger
                key={tab}
                value={tab}
                data-testid={`triage-tab-${tab}`}
                className={cn(
                  'h-8 border-b-2 border-transparent px-3 text-label text-text-muted hover:text-text focus-visible:focus-ring',
                  'data-[state=active]:border-primary data-[state=active]:text-primary',
                )}
              >
                {t(`triage.tabs.${tab}`)}
              </Tabs.Trigger>
            ))}
          </Tabs.List>
          <div role="group" aria-label={t('triage.filters.label')} className="flex items-center gap-2">
            <label className="flex items-center gap-2 text-label text-text-muted">
              {t('triage.filters.category')}
              <select
                data-testid="triage-filter-category"
                className={SELECT}
                value={filters.categoryId ?? ''}
                onChange={(e) => setFilters({ categoryId: e.target.value ? Number(e.target.value) : null })}
              >
                <option value="">{t('triage.filters.allCategories')}</option>
                {(categories.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {categoryLabel(t, categories.data, c.id)}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2 text-label text-text-muted">
              {t('triage.filters.zone')}
              <select
                data-testid="triage-filter-zone"
                className={SELECT}
                value={filters.zoneId ?? ''}
                onChange={(e) => setFilters({ zoneId: e.target.value ? Number(e.target.value) : null })}
              >
                <option value="">{t('triage.filters.allZones')}</option>
                {(zones.data ?? []).map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
        {TRIAGE_TABS.map((tab) => (
          <Tabs.Content key={tab} value={tab} className="flex min-h-0 flex-1 flex-col focus-visible:focus-ring">
            {tab === filters.tab ? panel : null}
          </Tabs.Content>
        ))}
      </Tabs.Root>
      <TriageDrawer ticketId={selectedId} onClose={() => select(null)} categories={categories.data} zones={zones.data} />
    </div>
  )
}
