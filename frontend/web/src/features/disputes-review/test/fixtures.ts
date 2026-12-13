// Fixtures shaped exactly like the P5-02 report §10 `GET /disputes` item (generated types). Tests only.
import type { Category, CrewOut, DisputeItem, DisputePage, DisputePhoto } from '../api/disputesApi'

export const categories: Category[] = [
  { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement', department_id: 1, sla_hours: 72, sort_order: 1, is_active: true },
]

export const crews: CrewOut[] = [{ id: 1, name: 'Downtown Roads Crew', zone_id: 1, department_id: 1, is_active: true }]

const photo = (id: string, media_type: DisputePhoto['media_type'], sig: string, captured_at: string | null = null): DisputePhoto => ({
  id,
  media_type,
  url: `http://localhost:9000/media/civic-media/uploads/4ee99f50-0000-4000-8000-000000000001/${id}.jpg?X-Amz-Signature=${sig}`,
  expires_at: '2026-12-10T14:02:43Z',
  captured_at,
  created_at: '2026-12-10T13:47:43.027646Z',
})

export const DISPUTE_ID = '8483deb1-13b7-40e0-a3f5-0517bc8312a4'
export const TICKET_ID = '7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea'

export const dispute = (over: Partial<DisputeItem> = {}, sig = 'v1'): DisputeItem => ({
  id: DISPUTE_ID,
  ticket_id: TICKET_ID,
  work_order_id: '7d7e2a41-0822-48a3-b71f-4e98889d3213',
  status: 'OPEN',
  reason: '<b>The hole is back</b> after one day',
  created_at: '2026-12-10T13:47:43.302867Z',
  decided_at: null,
  decision_reason: null,
  crew_id: 1,
  ticket: {
    id: TICKET_ID,
    category_id: 1,
    status: 'DISPUTED_ESCALATED',
    severity: 'MEDIUM',
    location: { lat: 30.0444, lng: 31.2357 },
    landmark_text: null,
    zone_id: null,
    upvote_count: 0,
  },
  photos: {
    before: [photo('6adaaec5-b933-48d0-b171-8a69ed3a7d77', 'INITIAL', sig), photo('6adaaec5-b933-48d0-b171-8a69ed3a7d78', 'INITIAL', sig)],
    after: [photo('3301e274-572f-4b32-9d53-7ec50ecabd5a', 'COMPLETION', sig, '2026-12-10T13:47:33.217850Z')],
    dispute: photo('10cc9049-d084-40e1-a07d-1ee7ae9ee6db', 'DISPUTE', sig),
  },
  ...over,
})

export const page = (items: DisputeItem[], next_cursor: string | null = null): DisputePage => ({ items, next_cursor })

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json', ...headers },
  })

export const problem = (status: number, code: string) => ({
  type: `https://citypulse.local/problems/${code.toLowerCase().replaceAll('_', '-')}`,
  title: code,
  status,
  detail: `${code} detail`,
  code,
  retryable: status === 503,
})
