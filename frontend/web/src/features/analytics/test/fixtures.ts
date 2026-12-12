// Fixtures shaped exactly like the P6-01 report §10 analytics bodies (generated types). Tests only.
import type { Category, Crew, CrewRatings, Heatmap, HeatFeature, ResponseTimes } from '../api/analyticsApi'

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json', ...headers },
  })

export const cell = (lng: number, lat: number, open_count: number, category_id: number | null = null): HeatFeature => ({
  type: 'Feature',
  geometry: { type: 'Point', coordinates: [lng, lat] },
  properties: { category_id, open_count },
})

export const heatmapView: Heatmap = {
  type: 'FeatureCollection',
  features: [cell(31.236, 30.044, 5), cell(31.236, 30.072, 1)],
  cell_size_deg: 0.002,
  source: 'view',
  truncated: false,
}

export const heatmapLive: Heatmap = { ...heatmapView, features: [cell(31.236, 30.044, 5)], source: 'live' }

export const responseTimesCrew: ResponseTimes = {
  rows: [
    { group: 1, p50_minutes: 68.5, p90_minutes: 89.7, count: 2 },
    { group: 2, p50_minutes: 30.0, p90_minutes: 30.0, count: 1 },
  ],
  overall: { p50_minutes: 42.0, p90_minutes: 84.4, count: 3 },
}

export const responseTimesCategory: ResponseTimes = {
  rows: [
    { group: 1, p50_minutes: 20.0, p90_minutes: 25.0, count: 1 },
    { group: 2, p50_minutes: 55.5, p90_minutes: 70.0, count: 2 },
  ],
  overall: { p50_minutes: 42.0, p90_minutes: 84.4, count: 3 },
}

export const emptyTimes: ResponseTimes = { rows: [], overall: null }

export const crewRatings: CrewRatings = {
  rows: [
    { crew_id: 1, avg_speed: 5.0, avg_quality: 4.0, count: 2 },
    { crew_id: 2, avg_speed: 4.5, avg_quality: 4.25, count: 1 },
  ],
  overall: { avg_speed: 5.0, avg_quality: 4.0, count: 3 },
}

export const emptyRatings: CrewRatings = { rows: [], overall: null }

export const crews: Crew[] = [
  { id: 1, name: 'Downtown Roads Crew', zone_id: 1, department_id: 1, is_active: true },
  { id: 2, name: 'Nasr City Lighting Crew', zone_id: 2, department_id: 2, is_active: true },
]

export const categories: Category[] = [
  { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement', department_id: 1, sla_hours: 72, sort_order: 1, is_active: true },
  { id: 2, code: 'STREET_LIGHTING', name: 'Street Lighting', department_id: 2, sla_hours: 48, sort_order: 2, is_active: true },
  { id: 6, code: 'BROKEN_BENCH', name: 'Broken bench', department_id: 6, sla_hours: 48, sort_order: 6, is_active: false },
]

export const problem503 = {
  type: 'https://citypulse.local/problems/service-unavailable',
  title: 'Service temporarily unavailable',
  status: 503,
  detail: 'The analytics query took too long. Try again shortly.',
  instance: '/api/civic/analytics/response-times',
  code: 'SERVICE_UNAVAILABLE',
  trace_id: 'abc',
  retryable: true,
}

export const problem422 = {
  type: 'https://citypulse.local/problems/validation-failed',
  title: 'Request validation failed',
  status: 422,
  detail: 'The window may not be longer than 90 days.',
  instance: '/api/civic/analytics/response-times',
  code: 'VALIDATION_FAILED',
  trace_id: 'def',
  retryable: false,
  errors: [{ field: 'from', code: 'INVALID', message: 'The window may not be longer than 90 days.' }],
}
