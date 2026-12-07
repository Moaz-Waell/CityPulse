import type { components } from '@/shared/api/generated/openapi-civic'
import { http } from '@/shared/api/http'

export type Category = components['schemas']['CategoryOut']
export type Zone = components['schemas']['ZoneOut']
export type TicketListItem = components['schemas']['TicketListItem']
export type TicketPage = components['schemas']['TicketPage']
export type TicketDetail = components['schemas']['TicketDetailOut']
export type TicketPhoto = components['schemas']['PhotoOut']
export type TicketHistoryEntry = components['schemas']['HistoryOut']

/** GET /api/civic/categories — any signed-in role. */
export const getCategories = (signal?: AbortSignal) => http<Category[]>('/civic/categories', { signal })

/** GET /api/civic/zones — MANAGER only; never call it for a DISPATCHER (P3-04 R2). */
export const getZones = (signal?: AbortSignal) => http<Zone[]>('/civic/zones', { signal })

/**
 * GET /api/civic/tickets with a ready query string. `http()`'s `query` option holds one value per
 * key, and `status` must be repeated (`?status=A&status=B`), so the string is built by the caller.
 */
export const getTicketPage = (query: URLSearchParams, signal?: AbortSignal) =>
  http<TicketPage>(`/civic/tickets?${query.toString()}`, { signal })

/** GET /api/civic/tickets/{id} — photos carry 15-minute presigned URLs. */
export const getTicket = (id: string, signal?: AbortSignal) =>
  http<TicketDetail>(`/civic/tickets/${encodeURIComponent(id)}`, { signal })
