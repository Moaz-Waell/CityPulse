import { Tray } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ticketRef } from '@/entities/ticket'
import {
  type CpColumn,
  CpDataTable,
  CpEmptyState,
  CpStatusBadge,
  type SortState,
} from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import type { TicketListItem } from '../api/civicApi'
import { DEFAULT_SORT, relativeTime, type SortContext, sortTickets } from '../model/sortTickets'

export interface TicketTableProps {
  tickets: readonly TicketListItem[]
  selectedId: string | null
  onSelect: (ticket: TicketListItem) => void
  ctx: SortContext
  /** Shown instead of the default empty state (e.g. "pick at least one status"). */
  emptyHelp?: string
}

/**
 * Loaded tickets (R5): every column sorts client-side; the Ref cell is a button so the table is
 * keyboard-navigable (Tab to a row, Enter/Space selects it).
 */
export function TicketTable({ tickets, selectedId, onSelect, ctx, emptyHelp }: TicketTableProps) {
  const { t, i18n } = useTranslation()
  const [sort, setSort] = useState<SortState>(DEFAULT_SORT)
  const rows = useMemo(() => sortTickets(tickets, sort, ctx), [tickets, sort, ctx])

  const columns: CpColumn<TicketListItem>[] = [
    {
      key: 'ref',
      header: t('civic.table.ref'),
      sortable: true,
      cell: (row) => {
        const ref = ticketRef(row.id)
        return (
          <button
            type="button"
            aria-label={t('civic.table.open', { ref })}
            onClick={(e) => {
              e.stopPropagation()
              onSelect(row)
            }}
            className="rounded-xs font-mono text-mono tnum whitespace-nowrap text-primary hover:underline"
          >
            {ref}
          </button>
        )
      },
    },
    {
      key: 'category',
      header: t('civic.table.category'),
      sortable: true,
      cell: (row) => <span className="whitespace-nowrap">{ctx.categoryName(row.category_id)}</span>,
    },
    {
      key: 'status',
      header: t('civic.table.status'),
      sortable: true,
      cell: (row) => <CpStatusBadge kind="ticket" status={row.status} />,
    },
    {
      key: 'severity',
      header: t('civic.table.severity'),
      sortable: true,
      cell: (row) => t(`civic.severity.${row.severity}`, { defaultValue: row.severity }),
    },
    {
      key: 'upvotes',
      header: t('civic.table.upvotes'),
      sortable: true,
      numeric: true,
      align: 'end',
      cell: (row) => row.upvote_count,
    },
    { key: 'zone', header: t('civic.table.zone'), sortable: true, cell: (row) => ctx.zoneLabel(row.zone_id) },
    {
      key: 'created',
      header: t('civic.table.created'),
      sortable: true,
      cell: (row) => (
        <time dateTime={row.created_at} title={formatDateTime(row.created_at, i18n.language)} className="whitespace-nowrap">
          {relativeTime(row.created_at, i18n.language)}
        </time>
      ),
    },
    {
      key: 'landmark',
      header: t('civic.table.landmark'),
      sortable: true,
      cell: (row) => (
        <span className="block max-w-48 truncate" title={row.landmark_text ?? undefined}>
          {row.landmark_text ?? ''}
        </span>
      ),
    },
  ]

  return (
    <CpDataTable
      columns={columns}
      rows={rows}
      getRowId={(row) => row.id}
      selectedId={selectedId}
      onRowClick={onSelect}
      sort={sort}
      onSortChange={setSort}
      caption={t('civic.table.caption')}
      className="h-full"
      empty={<CpEmptyState icon={Tray} title={t('civic.table.empty')} help={emptyHelp ?? t('civic.table.emptyHelp')} />}
    />
  )
}
