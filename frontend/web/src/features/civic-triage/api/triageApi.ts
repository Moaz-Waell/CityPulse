import type { components } from '@/shared/api/generated/openapi-civic'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type Category = Schemas['CategoryOut']
export type Zone = Schemas['ZoneOut']
export type CrewOut = Schemas['CrewOut']
export type TicketListItem = Schemas['TicketListItem']
export type TicketPage = Schemas['TicketPage']
export type TicketDetail = Schemas['TicketDetailOut']
export type TicketPhoto = Schemas['PhotoOut']
export type TicketHistoryEntry = Schemas['HistoryOut']
export type TriageBody = Schemas['TriageIn']
export type RejectBody = Schemas['RejectIn']
export type AssignmentBody = Schemas['AssignmentIn']
export type WorkOrderOut = Schemas['WorkOrderOut']

const ticketPath = (id: string) => `/civic/tickets/${encodeURIComponent(id)}`

/** GET /api/civic/tickets with a ready query string (`status`, `category_id`, `zone_id`, `limit`, `cursor`). */
export const getTicketPage = (query: URLSearchParams, signal?: AbortSignal) =>
  http<TicketPage>(`/civic/tickets?${query.toString()}`, { signal })

/** GET /api/civic/tickets/{id} — staff view: photos (presigned, 15 min), history, `work_order`. */
export const getTicket = (id: string, signal?: AbortSignal) => http<TicketDetail>(ticketPath(id), { signal })

export const getCategories = (signal?: AbortSignal) => http<Category[]>('/civic/categories', { signal })

/** GET /api/civic/zones — MANAGER only. */
export const getZones = (signal?: AbortSignal) => http<Zone[]>('/civic/zones', { signal })

/** GET /api/civic/crews — MANAGER only, all crews ordered by id (architecture §20.3). */
export const getCrews = (signal?: AbortSignal) => http<CrewOut[]>('/civic/crews', { signal })

/** POST /tickets/{id}/triage → 200 ticket detail. */
export const triageTicket = (id: string, body: TriageBody) =>
  http<TicketDetail>(`${ticketPath(id)}/triage`, { method: 'POST', body })

/** POST /tickets/{id}/reject → 200 ticket detail. */
export const rejectTicket = (id: string, body: RejectBody) =>
  http<TicketDetail>(`${ticketPath(id)}/reject`, { method: 'POST', body })

/** POST /tickets/{id}/assignments → 201 `WorkOrderOut` (assign, or reassign on an ASSIGNED ticket). */
export const assignCrew = (id: string, body: AssignmentBody) =>
  http<WorkOrderOut>(`${ticketPath(id)}/assignments`, { method: 'POST', body })
