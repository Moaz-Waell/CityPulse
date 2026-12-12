import type { GroupBy, Window } from '../api/analyticsApi'

/**
 * Analytics filters (P6-02 R1). The URL is the source of truth: `period` (7 | 30 | 90, default 30),
 * `category` (heatmap only), `group` (crew | category, default crew) and `map` (now | period,
 * default now — the heatmap reads the "open now" view unless asked for the period).
 */
export const PERIODS = [7, 30, 90] as const
export type Period = (typeof PERIODS)[number]
export const DEFAULT_PERIOD: Period = 30

/** The views refresh every 5 min (§20.5): the window moves and the view calls refetch at this pace. */
export const ANALYTICS_REFRESH_MS = 5 * 60_000

export const MAP_MODES = ['now', 'period'] as const
export type MapMode = (typeof MAP_MODES)[number]

export const GROUPS = ['crew', 'category'] as const satisfies readonly GroupBy[]

export interface AnalyticsFilters {
  period: Period
  categoryId: number | null
  group: GroupBy
  map: MapMode
}

export const PARAM = { period: 'period', category: 'category', group: 'group', map: 'map' } as const

const DAY_MS = 24 * 60 * 60 * 1000
const MINUTE_MS = 60 * 1000

const positiveInt = (raw: string | null): number | null => {
  if (raw === null || !/^\d+$/.test(raw)) return null
  const n = Number(raw)
  return n >= 1 && n <= 32_767 ? n : null
}

export function parseFilters(params: URLSearchParams): AnalyticsFilters {
  const period = Number(params.get(PARAM.period))
  const group = params.get(PARAM.group)
  const map = params.get(PARAM.map)
  return {
    period: (PERIODS as readonly number[]).includes(period) ? (period as Period) : DEFAULT_PERIOD,
    categoryId: positiveInt(params.get(PARAM.category)),
    group: (GROUPS as readonly string[]).includes(group ?? '') ? (group as GroupBy) : 'crew',
    map: (MAP_MODES as readonly string[]).includes(map ?? '') ? (map as MapMode) : 'now',
  }
}

/** Writes the filters into a copy of `params`; defaults are left out so links stay short. */
export function writeFilters(params: URLSearchParams, filters: AnalyticsFilters): URLSearchParams {
  const next = new URLSearchParams(params)
  const put = (key: string, value: string | null) => (value === null ? next.delete(key) : next.set(key, value))
  put(PARAM.period, filters.period === DEFAULT_PERIOD ? null : String(filters.period))
  put(PARAM.category, filters.categoryId === null ? null : String(filters.categoryId))
  put(PARAM.group, filters.group === 'crew' ? null : filters.group)
  put(PARAM.map, filters.map === 'now' ? null : filters.map)
  return next
}

/** ISO 8601 UTC without milliseconds: `2026-12-12T14:30:00Z`. */
const isoMinute = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z')

/**
 * `to` = `now` rounded down to the minute, `from` = `to` − period days, so the query keys stay the
 * same for a whole minute (R1).
 */
export function windowFor(period: Period, nowMs: number): Window {
  const to = Math.floor(nowMs / MINUTE_MS) * MINUTE_MS
  return { from: isoMinute(to - period * DAY_MS), to: isoMinute(to) }
}

export type Bounds = [west: number, south: number, east: number, north: number]

const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v))
const round4 = (v: number) => Number(v.toFixed(4))

/**
 * `bbox` for the heatmap from the visible map bounds: clamped to valid ranges (a world view or a
 * pan across ±180° gives longitudes outside them, which the API rejects with 422) and rounded to
 * 4 decimals (~10 m) so tiny moves keep the same query key. Null when nothing valid is left.
 */
export function toBbox([west, south, east, north]: Bounds): string | null {
  const minLng = round4(clamp(west, -180, 180))
  const maxLng = round4(clamp(east, -180, 180))
  const minLat = round4(clamp(south, -90, 90))
  const maxLat = round4(clamp(north, -90, 90))
  if (!(minLng < maxLng && minLat < maxLat)) return null
  return `${minLng},${minLat},${maxLng},${maxLat}`
}
