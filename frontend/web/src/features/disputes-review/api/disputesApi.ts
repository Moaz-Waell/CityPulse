import type { components } from '@/shared/api/generated/openapi-civic'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type Category = Schemas['CategoryOut']
export type CrewOut = Schemas['CrewOut']
export type DisputeItem = Schemas['DisputeItem']
export type DisputePage = Schemas['DisputePage']
export type DisputeStatus = Schemas['DisputeStatus']
export type DisputeOut = Schemas['DisputeOut']
export type DecisionBody = Schemas['DecisionIn']
export type Decision = Schemas['Decision']
export type DisputePhoto = Schemas['PhotoOut']

/** GET /api/civic/disputes?status&limit&cursor — MANAGER, newest first (architecture §20.4). */
export const getDisputes = (status: DisputeStatus, limit: number, cursor: string | null, signal?: AbortSignal) =>
  http<DisputePage>('/civic/disputes', { query: { status, limit, cursor }, signal })

/** POST /api/civic/disputes/{id}/decision → 200 `DisputeOut`. */
export const decideDispute = (id: string, body: DecisionBody) =>
  http<DisputeOut>(`/civic/disputes/${encodeURIComponent(id)}/decision`, { method: 'POST', body })

export const getCategories = (signal?: AbortSignal) => http<Category[]>('/civic/categories', { signal })

/** GET /api/civic/crews — for the crew name on each card. */
export const getCrews = (signal?: AbortSignal) => http<CrewOut[]>('/civic/crews', { signal })
