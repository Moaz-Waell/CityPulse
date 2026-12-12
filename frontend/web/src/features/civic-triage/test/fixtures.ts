// Test fixtures shaped like the P5-01 / P5-02 report §10 JSON (generated types). Tests only.
import type { TicketState } from '@/entities/ticket'
import type { Category, CrewOut, TicketDetail, TicketListItem, TicketPage, Zone } from '../api/triageApi'

export const categories: Category[] = [
  { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement', department_id: 1, sla_hours: 72, sort_order: 1, is_active: true },
  { id: 2, code: 'STREET_LIGHTING', name: 'Street Lighting', department_id: 2, sla_hours: 48, sort_order: 2, is_active: true },
  { id: 9, code: 'BRIDGES', name: 'Bridges', department_id: 9, sla_hours: 96, sort_order: 3, is_active: true },
]

const square = (lng: number, lat: number) => ({
  type: 'Polygon' as const,
  coordinates: [
    [
      [lng, lat],
      [lng + 0.02, lat],
      [lng + 0.02, lat + 0.02],
      [lng, lat + 0.02],
      [lng, lat],
    ],
  ],
})

export const zones: Zone[] = [
  { id: 1, name: 'Downtown', is_active: true, boundary: square(31.23, 30.04) },
  { id: 2, name: 'Zamalek', is_active: true, boundary: square(31.21, 30.05) },
]

/** Seed crews (infra/seed) + one inactive crew. */
export const crews: CrewOut[] = [
  { id: 1, name: 'Downtown Roads Crew', zone_id: 1, department_id: 1, is_active: true },
  { id: 2, name: 'Zamalek Lighting Crew', zone_id: 2, department_id: 2, is_active: true },
  { id: 5, name: 'Downtown Parks Crew', zone_id: 1, department_id: 5, is_active: true },
  { id: 6, name: 'Zamalek Roads Crew', zone_id: 2, department_id: 1, is_active: true },
  { id: 7, name: 'Retired Roads Crew', zone_id: 1, department_id: 1, is_active: false },
]

export const TICKET_ID = '7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea'

export const item = (over: Partial<TicketListItem> = {}): TicketListItem => ({
  id: TICKET_ID,
  category_id: 1,
  status: 'SUBMITTED',
  severity: 'MEDIUM',
  location: { lat: 30.0444, lng: 31.2357 },
  landmark_text: 'Near the metro exit',
  upvote_count: 4,
  zone_id: 1,
  created_at: '2026-12-10T09:00:00Z',
  updated_at: '2026-12-10T09:00:00Z',
  ...over,
})

export const page = (items: TicketListItem[], next_cursor: string | null = null): TicketPage => ({ items, next_cursor })

export const detail = (status: TicketState = 'SUBMITTED', over: Partial<TicketDetail> = {}, photoSig = 'v1'): TicketDetail => ({
  ...item({ status }),
  resolved_at: null,
  closed_at: null,
  source: null,
  history: [
    { from_status: null, to_status: 'SUBMITTED', actor_role: 'CITIZEN', reason: null, changed_at: '2026-12-10T09:00:00Z' },
  ],
  photos: [
    {
      id: 'aaaa0000-0000-4000-8000-000000000001',
      media_type: 'INITIAL',
      url: `http://localhost:9000/media/civic-media/uploads/u1/p1.jpg?X-Amz-Signature=${photoSig}`,
      expires_at: '2026-12-10T09:15:00Z',
      captured_at: null,
      created_at: '2026-12-10T09:00:00Z',
    },
  ],
  work_order: null,
  ...over,
})

export const workOrder = (crew_id: number, status: 'ACTIVE' | 'COMPLETED' | 'CANCELLED' = 'ACTIVE') => ({
  id: '7d7e2a41-0822-48a3-b71f-4e98889d3213',
  crew_id,
  status,
  assigned_at: '2026-12-10T10:00:00Z',
  completed_at: status === 'COMPLETED' ? '2026-12-10T11:00:00Z' : null,
})

/** A JSON Response like the gateway's. */
export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json', ...headers },
  })

export const problem = (status: number, code: string, extra: Record<string, unknown> = {}) => ({
  type: `https://citypulse.local/problems/${code.toLowerCase().replaceAll('_', '-')}`,
  title: code,
  status,
  detail: `${code} detail`,
  code,
  retryable: status === 503,
  ...extra,
})
