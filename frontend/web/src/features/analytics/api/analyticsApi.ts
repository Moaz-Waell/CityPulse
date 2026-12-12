import type { components } from '@/shared/api/generated/openapi-civic'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type Heatmap = Schemas['HeatmapOut']
export type HeatFeature = Schemas['HeatFeature']
export type ResponseTimes = Schemas['ResponseTimesOut']
export type TimeRow = Schemas['TimeRowOut']
export type TimeStats = Schemas['TimeStatsOut']
export type CrewRatings = Schemas['CrewRatingsOut']
export type RatingRow = Schemas['RatingRowOut']
export type RatingStats = Schemas['RatingStatsOut']
export type GroupBy = Schemas['GroupBy']
export type Category = Schemas['CategoryOut']
export type Crew = Schemas['CrewOut']
export type DisputePage = Schemas['DisputePage']

/** `[from, to)` in ISO 8601 with `Z`; both absent → the API defaults (heatmap: the "open now" view). */
export interface Window {
  from: string
  to: string
}

export interface HeatmapQuery {
  window: Window | null
  categoryId: number | null
  /** `min_lng,min_lat,max_lng,max_lat`, or null for no bbox. */
  bbox: string | null
}

/** GET /api/civic/analytics/heatmap — no window → `mv_defect_heatmap` (`source: "view"`). */
export const getHeatmap = ({ window, categoryId, bbox }: HeatmapQuery, signal?: AbortSignal) =>
  http<Heatmap>('/civic/analytics/heatmap', {
    query: { category_id: categoryId, from: window?.from, to: window?.to, bbox },
    signal,
  })

/** GET /api/civic/analytics/response-times?group_by=crew|category&from&to. */
export const getResponseTimes = (groupBy: GroupBy, window: Window, signal?: AbortSignal) =>
  http<ResponseTimes>('/civic/analytics/response-times', { query: { group_by: groupBy, ...window }, signal })

/** GET /api/civic/analytics/crew-ratings?from&to. */
export const getCrewRatings = (window: Window, signal?: AbortSignal) =>
  http<CrewRatings>('/civic/analytics/crew-ratings', { query: { ...window }, signal })

/** GET /api/civic/disputes?status=OPEN&limit=100 — the open-disputes KPI (shows 99+ beyond). */
export const getOpenDisputes = (limit: number, signal?: AbortSignal) =>
  http<DisputePage>('/civic/disputes', { query: { status: 'OPEN', limit }, signal })

/** GET /api/civic/crews — crew names for bars and the ratings table. */
export const getCrews = (signal?: AbortSignal) => http<Crew[]>('/civic/crews', { signal })

/** GET /api/civic/categories[?include_inactive=true] — MANAGER may ask for inactive ones too. */
export const getCategories = (includeInactive: boolean, signal?: AbortSignal) =>
  http<Category[]>('/civic/categories', { query: includeInactive ? { include_inactive: true } : undefined, signal })
