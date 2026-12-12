import type { Category, Department, Zone } from '../api/adminConfigApi'

/** Demo data shaped like the real P6-01 responses (P6-01 report §10). */
export const departments: Department[] = [
  { id: 1, code: 'ROADS', name: 'Roads', is_active: true, created_at: '2026-12-01T08:00:00Z' },
  { id: 2, code: 'LIGHTING', name: 'Street Lighting', is_active: true, created_at: '2026-12-01T08:00:00Z' },
  { id: 6, code: 'OLD_DEPT', name: 'Old Department', is_active: false, created_at: '2026-12-02T08:00:00Z' },
]

export const categories: Category[] = [
  { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement', department_id: 1, sla_hours: 72, sort_order: 1, is_active: true },
  { id: 7, code: 'BROKEN_BENCH', name: 'Broken bench', department_id: 6, sla_hours: 48, sort_order: 7, is_active: false },
]

const square = (w: number, s: number, e: number, n: number): number[][][] => [
  [
    [w, s],
    [e, s],
    [e, n],
    [w, n],
    [w, s],
  ],
]

export const zones: Zone[] = [
  { id: 1, name: 'Downtown', is_active: true, boundary: { type: 'Polygon', coordinates: square(31.23, 30.04, 31.24, 30.05) } },
  { id: 2, name: 'Old Zone', is_active: false, boundary: { type: 'Polygon', coordinates: square(31.3, 30.1, 31.31, 30.11) } },
]

export const problemBody = (status: number, code: string, extra: Record<string, unknown> = {}) => ({
  type: `https://citypulse.local/problems/${code.toLowerCase().replaceAll('_', '-')}`,
  title: code,
  status,
  code,
  trace_id: 'test',
  retryable: status === 503,
  ...extra,
})

/** The exact P6-01 bodies (trace_id shortened). */
export const CODE_ALREADY_EXISTS = {
  type: 'https://citypulse.local/problems/code-already-exists',
  title: 'Code already in use',
  status: 409,
  detail: 'The code PARKS_MAINT is already in use.',
  instance: '/api/civic/departments',
  code: 'CODE_ALREADY_EXISTS',
  trace_id: '1726f831',
  retryable: false,
}
export const INVALID_GEOMETRY = {
  type: 'https://citypulse.local/problems/invalid-geometry',
  title: 'Invalid zone boundary',
  status: 422,
  detail: 'The boundary is not a valid polygon (it crosses itself or has no area).',
  instance: '/api/civic/zones',
  code: 'INVALID_GEOMETRY',
  trace_id: '633fbed3',
  retryable: false,
  errors: [
    { field: 'boundary', code: 'INVALID_GEOMETRY', message: 'The boundary is not a valid polygon (it crosses itself or has no area).' },
  ],
}
