// Test fixtures shaped exactly like the P3-01 report §10 JSON (GET /categories, /zones, /tickets,
// /tickets/{id}). Used by tests only.
import type { Category, TicketDetail, TicketListItem, TicketPage, Zone } from '../api/civicApi'

export const categories: Category[] = [
  { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement', department_id: 1, sla_hours: 72, sort_order: 1, is_active: true },
  { id: 2, code: 'STREET_LIGHTING', name: 'Street lighting', department_id: 2, sla_hours: 48, sort_order: 2, is_active: true },
]

export const zones: Zone[] = [
  {
    id: 1,
    name: 'Downtown',
    is_active: true,
    boundary: {
      type: 'Polygon',
      coordinates: [
        [
          [31.23, 30.04],
          [31.25, 30.04],
          [31.25, 30.06],
          [31.23, 30.06],
          [31.23, 30.04],
        ],
      ],
    },
  },
]

export const ticketA: TicketListItem = {
  id: '7b1cdeaf-1111-4000-8000-000000000001',
  category_id: 1,
  status: 'SUBMITTED',
  severity: 'MEDIUM',
  location: { lat: 30.0444, lng: 31.2357 },
  landmark_text: 'Near the metro exit',
  upvote_count: 4,
  zone_id: 1,
  created_at: '2026-12-01T08:00:00Z',
  updated_at: '2026-12-01T08:00:00Z',
}

export const ticketB: TicketListItem = {
  id: '0a2b3c4d-2222-4000-8000-000000000002',
  category_id: 2,
  status: 'IN_PROGRESS',
  severity: 'HIGH',
  location: { lat: 30.05, lng: 31.24 },
  landmark_text: null,
  upvote_count: 12,
  zone_id: null,
  created_at: '2026-12-03T10:30:00Z',
  updated_at: '2026-12-04T09:00:00Z',
}

export const ticketC: TicketListItem = {
  id: 'ff00aa11-3333-4000-8000-000000000003',
  category_id: 1,
  status: 'DISPUTED_ESCALATED',
  severity: 'LOW',
  location: { lat: 30.046, lng: 31.238 },
  landmark_text: 'By the kiosk',
  upvote_count: 0,
  zone_id: 1,
  created_at: '2026-11-28T12:00:00Z',
  updated_at: '2026-12-02T12:00:00Z',
}

export const page = (items: TicketListItem[], next_cursor: string | null = null): TicketPage => ({ items, next_cursor })

export const detailA = (photoSuffix = 'v1'): TicketDetail => ({
  ...ticketA,
  resolved_at: null,
  closed_at: null,
  source: null,
  history: [
    {
      from_status: null,
      to_status: 'SUBMITTED',
      actor_role: 'CITIZEN',
      reason: null,
      changed_at: '2026-12-01T08:00:00Z',
    },
    {
      from_status: 'SUBMITTED',
      to_status: 'TRIAGED',
      actor_role: 'MANAGER',
      reason: 'Confirmed on site photo',
      changed_at: '2026-12-01T09:00:00Z',
    },
  ],
  photos: [
    {
      id: 'aaaa0000-0000-4000-8000-000000000001',
      media_type: 'INITIAL',
      url: `http://localhost:9000/media/civic-media/uploads/u1/p1.jpg?X-Amz-Signature=${photoSuffix}`,
      expires_at: '2026-12-07T11:45:00Z',
      captured_at: null,
      created_at: '2026-12-01T08:00:00Z',
    },
    {
      id: 'aaaa0000-0000-4000-8000-000000000002',
      media_type: 'INITIAL',
      url: `http://localhost:9000/media/civic-media/uploads/u2/p2.jpg?X-Amz-Signature=${photoSuffix}`,
      expires_at: '2026-12-07T11:45:00Z',
      captured_at: '2026-12-01T07:59:00Z',
      created_at: '2026-12-01T08:05:00Z',
    },
  ],
})

/** A JSON Response like the gateway's. */
export const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
  })
