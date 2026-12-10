import type { TicketState } from '@/entities/ticket'

/** Triage tabs (P5-05 R1). The URL holds the lower-case key: `/triage?tab=reopened`. */
export const TRIAGE_TABS = ['new', 'triaged', 'reopened', 'assigned'] as const
export type TriageTab = (typeof TRIAGE_TABS)[number]

export const TAB_STATUS: Readonly<Record<TriageTab, TicketState>> = {
  new: 'SUBMITTED',
  triaged: 'TRIAGED',
  reopened: 'REOPENED',
  assigned: 'ASSIGNED',
}

export const QUEUE_LIMIT = 50
export const QUEUE_REFETCH_MS = 30_000

export const PARAM = { tab: 'tab', category: 'category', zone: 'zone', ticket: 'ticket' } as const

export interface QueueFilters {
  tab: TriageTab
  categoryId: number | null
  zoneId: number | null
}

const positiveInt = (raw: string | null): number | null => {
  if (raw === null || !/^\d+$/.test(raw)) return null
  const n = Number(raw)
  return n >= 1 ? n : null
}

export function parseQueueFilters(params: URLSearchParams): QueueFilters {
  const raw = params.get(PARAM.tab)
  const tab = (TRIAGE_TABS as readonly string[]).includes(raw ?? '') ? (raw as TriageTab) : 'new'
  return { tab, categoryId: positiveInt(params.get(PARAM.category)), zoneId: positiveInt(params.get(PARAM.zone)) }
}

/** Writes the filters into a copy of `params`; the default tab (`new`) is left out. */
export function writeQueueFilters(params: URLSearchParams, filters: QueueFilters): URLSearchParams {
  const next = new URLSearchParams(params)
  const set = (key: string, value: string | null) => (value === null ? next.delete(key) : next.set(key, value))
  set(PARAM.tab, filters.tab === 'new' ? null : filters.tab)
  set(PARAM.category, filters.categoryId === null ? null : String(filters.categoryId))
  set(PARAM.zone, filters.zoneId === null ? null : String(filters.zoneId))
  return next
}

/** `GET /tickets?status=…&limit=50[&category_id][&zone_id][&cursor]` for one tab. */
export function queueQuery(filters: QueueFilters, cursor: string | null = null): URLSearchParams {
  const q = new URLSearchParams()
  q.set('status', TAB_STATUS[filters.tab])
  if (filters.categoryId !== null) q.set('category_id', String(filters.categoryId))
  if (filters.zoneId !== null) q.set('zone_id', String(filters.zoneId))
  q.set('limit', String(QUEUE_LIMIT))
  if (cursor) q.set('cursor', cursor)
  return q
}
