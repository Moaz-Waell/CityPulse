import { CaretDown, CaretUp, CaretUpDown } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { cn } from './cn'

export type SortDirection = 'asc' | 'desc'
export interface SortState {
  key: string
  direction: SortDirection
}

export interface CpColumn<Row> {
  key: string
  header: string
  cell: (row: Row) => ReactNode
  sortable?: boolean
  align?: 'start' | 'end'
  /** Numbers that change use tabular numerals. */
  numeric?: boolean
}

export interface CpDataTableProps<Row> {
  columns: readonly CpColumn<Row>[]
  rows: readonly Row[]
  getRowId: (row: Row) => string
  /** default = 40 px rows; compact = 32 px (live alert queue). */
  density?: 'default' | 'compact'
  selectedId?: string | null
  onRowClick?: (row: Row) => void
  sort?: SortState | null
  onSortChange?: (sort: SortState) => void
  caption?: string
  empty?: ReactNode
  className?: string
}

/** Dense data table (DESIGN_SYSTEM §6): sticky header, zebra off, hover sunken, selected primarySubtle. */
export function CpDataTable<Row>({
  columns,
  rows,
  getRowId,
  density = 'default',
  selectedId,
  onRowClick,
  sort,
  onSortChange,
  caption,
  empty,
  className,
}: CpDataTableProps<Row>) {
  const { t } = useTranslation()
  const rowHeight = density === 'compact' ? 'h-8' : 'h-10'

  const toggleSort = (key: string) => {
    if (!onSortChange) return
    const direction: SortDirection = sort?.key === key && sort.direction === 'asc' ? 'desc' : 'asc'
    onSortChange({ key, direction })
  }

  return (
    <div className={cn('overflow-auto rounded-md border border-border bg-surface', className)}>
      <table className="w-full border-collapse text-body text-text" data-density={density}>
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead className="sticky top-0 z-10 bg-surface">
          <tr className={cn(rowHeight, 'border-b border-border')}>
            {columns.map((col) => {
              const active = sort?.key === col.key
              const ariaSort = active ? (sort.direction === 'asc' ? 'ascending' : 'descending') : 'none'
              const SortIcon = active ? (sort.direction === 'asc' ? CaretUp : CaretDown) : CaretUpDown
              return (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={col.sortable ? ariaSort : undefined}
                  className={cn('px-3 text-caption text-text-muted', col.align === 'end' ? 'text-end' : 'text-start')}
                >
                  {col.sortable ? (
                    <button
                      type="button"
                      onClick={() => toggleSort(col.key)}
                      className="inline-flex items-center gap-1 rounded-xs hover:text-text"
                    >
                      {col.header}
                      <SortIcon size={12} aria-hidden />
                      <span className="sr-only">
                        {active ? t(sort.direction === 'asc' ? 'common.sortAscending' : 'common.sortDescending') : t('common.notSorted')}
                      </span>
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && empty ? (
            <tr>
              <td colSpan={columns.length}>{empty}</td>
            </tr>
          ) : (
            rows.map((row) => {
              const id = getRowId(row)
              const selected = selectedId === id
              return (
                <tr
                  key={id}
                  data-row-id={id}
                  aria-selected={onRowClick ? selected : undefined}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cn(
                    rowHeight,
                    'border-b border-border last:border-b-0 transition-colors duration-fast',
                    selected ? 'bg-primary-subtle' : 'hover:bg-surface-sunken',
                    onRowClick && 'cursor-pointer',
                  )}
                >
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={cn(
                        'px-3 py-0 align-middle',
                        col.align === 'end' ? 'text-end' : 'text-start',
                        col.numeric && 'tnum font-mono text-mono',
                      )}
                    >
                      {col.cell(row)}
                    </td>
                  ))}
                </tr>
              )
            })
          )}
        </tbody>
      </table>
    </div>
  )
}
