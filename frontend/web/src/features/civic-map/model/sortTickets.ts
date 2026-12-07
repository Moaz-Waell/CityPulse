import { TICKET_SEVERITIES, TICKET_STATES, ticketRef } from '@/entities/ticket'
import type { SortState } from '@/shared/design-system'
import type { TicketListItem } from '../api/civicApi'

export type TicketColumnKey = 'ref' | 'category' | 'status' | 'severity' | 'upvotes' | 'zone' | 'created' | 'landmark'

export interface SortContext {
  categoryName: (id: number) => string
  zoneLabel: (id: number | null) => string
}

/** Default table order: newest first, like the API. */
export const DEFAULT_SORT: SortState = { key: 'created', direction: 'desc' }

const rank = (list: readonly string[], v: string) => {
  const i = list.indexOf(v)
  return i === -1 ? list.length : i
}

function value(row: TicketListItem, key: TicketColumnKey, ctx: SortContext): string | number {
  switch (key) {
    case 'ref':
      return ticketRef(row.id)
    case 'category':
      return ctx.categoryName(row.category_id)
    case 'status':
      return rank(TICKET_STATES, row.status) // lifecycle order, not alphabetical
    case 'severity':
      return rank(TICKET_SEVERITIES, row.severity)
    case 'upvotes':
      return row.upvote_count
    case 'zone':
      return ctx.zoneLabel(row.zone_id)
    case 'created':
      return Date.parse(row.created_at)
    case 'landmark':
      return row.landmark_text ?? ''
  }
}

/** Client-side sort on any column (P3-04 R5); stable, ties keep the API order. */
export function sortTickets(
  rows: readonly TicketListItem[],
  sort: SortState,
  ctx: SortContext,
): TicketListItem[] {
  const key = sort.key as TicketColumnKey
  const dir = sort.direction === 'asc' ? 1 : -1
  return rows
    .map((row, index) => ({ row, index, v: value(row, key, ctx) }))
    .sort((a, b) => {
      const c =
        typeof a.v === 'number' && typeof b.v === 'number' ? a.v - b.v : String(a.v).localeCompare(String(b.v))
      return c !== 0 ? c * dir : a.index - b.index
    })
    .map((x) => x.row)
}

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 365 * 24 * 3600],
  ['month', 30 * 24 * 3600],
  ['week', 7 * 24 * 3600],
  ['day', 24 * 3600],
  ['hour', 3600],
  ['minute', 60],
]

/** "3 days ago" in the UI language; the absolute time goes in the tooltip. */
export function relativeTime(iso: string, locale: string, now: Date = new Date()): string {
  const seconds = Math.round((Date.parse(iso) - now.getTime()) / 1000)
  const fmt = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return fmt.format(Math.round(seconds / size), unit)
  }
  return fmt.format(seconds, 'second')
}
