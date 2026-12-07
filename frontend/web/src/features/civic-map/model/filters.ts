import {
  statesForGroups,
  TICKET_STATUS_GROUP_KEYS,
  type TicketStatusGroup,
} from '@/entities/ticket'

/**
 * Console filters (P3-04 R3). The URL search params are the source of truth so a copied link
 * reproduces the view: `groups`, `category`, `zone`, `inView`, `ticket`, `lat`/`lng`/`z`.
 */
export interface CivicFilters {
  groups: TicketStatusGroup[]
  categoryId: number | null
  zoneId: number | null
  /** "Only tickets in the map view": send `bbox` when true, nothing when false. */
  inView: boolean
}

export interface MapView {
  latitude: number
  longitude: number
  zoom: number
}

export const DEFAULT_GROUPS: readonly TicketStatusGroup[] = ['open', 'inWork', 'fixed', 'disputed']

/** Cairo downtown, zoom 13 (R4). */
export const DEFAULT_VIEW: MapView = { latitude: 30.0444, longitude: 31.2357, zoom: 13 }

export const PARAM = {
  groups: 'groups',
  category: 'category',
  zone: 'zone',
  inView: 'inView',
  ticket: 'ticket',
  lat: 'lat',
  lng: 'lng',
  zoom: 'z',
} as const

const positiveInt = (raw: string | null): number | null => {
  if (raw === null || !/^\d+$/.test(raw)) return null
  const n = Number(raw)
  return n >= 1 ? n : null
}

const isGroup = (v: string): v is TicketStatusGroup => (TICKET_STATUS_GROUP_KEYS as string[]).includes(v)

export function parseFilters(params: URLSearchParams): CivicFilters {
  const rawGroups = params.get(PARAM.groups)
  const groups =
    rawGroups === null
      ? [...DEFAULT_GROUPS]
      : TICKET_STATUS_GROUP_KEYS.filter((g) => rawGroups.split(',').filter(isGroup).includes(g))
  return {
    groups,
    categoryId: positiveInt(params.get(PARAM.category)),
    zoneId: positiveInt(params.get(PARAM.zone)),
    inView: params.get(PARAM.inView) !== '0',
  }
}

const sameGroups = (a: readonly TicketStatusGroup[], b: readonly TicketStatusGroup[]) =>
  a.length === b.length && a.every((g) => b.includes(g))

/** Writes the filters into a copy of `params`; defaults are left out so links stay short. */
export function writeFilters(params: URLSearchParams, filters: CivicFilters): URLSearchParams {
  const next = new URLSearchParams(params)
  const set = (key: string, value: string | null) => (value === null ? next.delete(key) : next.set(key, value))
  const ordered = TICKET_STATUS_GROUP_KEYS.filter((g) => filters.groups.includes(g))
  set(PARAM.groups, sameGroups(ordered, DEFAULT_GROUPS) ? null : ordered.join(','))
  set(PARAM.category, filters.categoryId === null ? null : String(filters.categoryId))
  set(PARAM.zone, filters.zoneId === null ? null : String(filters.zoneId))
  set(PARAM.inView, filters.inView ? null : '0')
  return next
}

export function clearFilters(params: URLSearchParams): URLSearchParams {
  return writeFilters(params, { groups: [...DEFAULT_GROUPS], categoryId: null, zoneId: null, inView: true })
}

export function parseView(params: URLSearchParams): MapView {
  const lat = Number(params.get(PARAM.lat))
  const lng = Number(params.get(PARAM.lng))
  const zoom = Number(params.get(PARAM.zoom))
  const ok =
    params.has(PARAM.lat) &&
    params.has(PARAM.lng) &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    Math.abs(lat) <= 90 &&
    Math.abs(lng) <= 180
  if (!ok) return DEFAULT_VIEW
  return {
    latitude: lat,
    longitude: lng,
    zoom: params.has(PARAM.zoom) && Number.isFinite(zoom) && zoom >= 0 && zoom <= 22 ? zoom : DEFAULT_VIEW.zoom,
  }
}

export function writeView(params: URLSearchParams, view: MapView): URLSearchParams {
  const next = new URLSearchParams(params)
  next.set(PARAM.lat, view.latitude.toFixed(5))
  next.set(PARAM.lng, view.longitude.toFixed(5))
  next.set(PARAM.zoom, view.zoom.toFixed(2))
  return next
}

/** `[west, south, east, north]` as MapLibre's `LngLatBounds.toArray().flat()` gives them. */
export type Bounds = readonly [number, number, number, number]

/** `min_lng,min_lat,max_lng,max_lat`, 5 decimals (SAD Table 4.4). */
export function formatBbox([west, south, east, north]: Bounds): string {
  return [west, south, east, north].map((v) => v.toFixed(5)).join(',')
}

/** Query string for `GET /tickets`: one `status=` per state (the API takes it repeated). */
export function ticketQuery(
  filters: CivicFilters,
  bbox: string | null,
  limit: number,
  cursor: string | null = null,
): URLSearchParams {
  const q = new URLSearchParams()
  for (const state of statesForGroups(filters.groups)) q.append('status', state)
  if (filters.categoryId !== null) q.set('category_id', String(filters.categoryId))
  if (filters.zoneId !== null) q.set('zone_id', String(filters.zoneId))
  if (filters.inView && bbox) q.set('bbox', bbox)
  q.set('limit', String(limit))
  if (cursor) q.set('cursor', cursor)
  return q
}
