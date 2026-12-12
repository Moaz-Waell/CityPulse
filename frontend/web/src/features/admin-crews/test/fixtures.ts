import type { Crew, CrewMember, Department, StaffMember, Zone } from '../api/crewsApi'

/** Demo data shaped like the real P6-01 / P2-01 responses (P6-01 report §10). */
export const departments: Department[] = [
  {
    id: 1,
    code: 'ROADS',
    name: 'Roads',
    is_active: true,
    created_at: '2026-12-01T08:00:00Z',
  },
  {
    id: 2,
    code: 'LIGHTING',
    name: 'Street Lighting',
    is_active: true,
    created_at: '2026-12-01T08:00:00Z',
  },
  {
    id: 6,
    code: 'OLD_DEPT',
    name: 'Old Department',
    is_active: false,
    created_at: '2026-12-02T08:00:00Z',
  },
]

const square: number[][][] = [
  [
    [31.23, 30.04],
    [31.24, 30.04],
    [31.24, 30.05],
    [31.23, 30.05],
    [31.23, 30.04],
  ],
]

export const zones: Zone[] = [
  {
    id: 1,
    name: 'Downtown',
    is_active: true,
    boundary: { type: 'Polygon', coordinates: square },
  },
  {
    id: 2,
    name: 'Zamalek',
    is_active: true,
    boundary: { type: 'Polygon', coordinates: square },
  },
  {
    id: 3,
    name: 'Old Zone',
    is_active: false,
    boundary: { type: 'Polygon', coordinates: square },
  },
]

export const crews: Crew[] = [
  {
    id: 1,
    name: 'Downtown Roads Crew',
    zone_id: 1,
    department_id: 1,
    is_active: true,
  },
  {
    id: 2,
    name: 'Downtown Lighting Crew',
    zone_id: 1,
    department_id: 2,
    is_active: true,
  },
  { id: 5, name: 'Old Crew', zone_id: 3, department_id: 6, is_active: false },
]

export const OMAR_ID = '280f65e4-0000-4000-8000-000000000001'
export const TEST_WORKER_ID = '280f65e4-0000-4000-8000-000000000002'
export const KARIM_ID = '280f65e4-0000-4000-8000-000000000003'

export const members: CrewMember[] = [
  {
    crew_id: 1,
    user_id: OMAR_ID,
    display_name: 'Omar Roads Worker',
    is_lead: true,
    joined_at: '2026-12-01T09:00:00Z',
  },
]

/** Phone numbers of the fixtures — R4 tests assert none of these leaks anywhere. */
export const PHONES = ['+201000000101', '+201000000102', '+201000000103', '+201000000104'] as const

export const workers: StaffMember[] = [
  {
    id: OMAR_ID,
    full_name: 'Omar Roads Worker',
    phone_number: PHONES[0],
    role: 'WORKER',
    is_active: true,
    created_at: '2026-12-01T08:00:00Z',
  },
  {
    id: TEST_WORKER_ID,
    full_name: 'Test Worker',
    phone_number: PHONES[1],
    role: 'WORKER',
    is_active: true,
    created_at: '2026-12-12T08:00:00Z',
  },
  {
    id: KARIM_ID,
    full_name: 'Karim Paving',
    phone_number: PHONES[2],
    role: 'WORKER',
    is_active: true,
    created_at: '2026-12-10T08:00:00Z',
  },
  {
    id: '280f65e4-0000-4000-8000-000000000004',
    full_name: 'Gone Worker',
    phone_number: PHONES[3],
    role: 'WORKER',
    is_active: false,
    created_at: '2026-12-10T08:00:00Z',
  },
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

/** The exact P6-01 404 body for a member that is not in the crew. */
export const MEMBER_NOT_FOUND = {
  type: 'https://citypulse.local/problems/not-found',
  title: 'Not found',
  status: 404,
  detail: 'No crew member with this id.',
  instance: `/api/civic/crews/1/members/${OMAR_ID}`,
  code: 'NOT_FOUND',
  trace_id: '963ea448',
  retryable: false,
}
