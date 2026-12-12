import type { StaffMember } from '../api/staffApi'

/** Demo staff shaped like `StaffMemberView` (P2-01); spare test numbers only. */
export const MONA_ID = '11111111-0000-4000-8000-000000000001'
export const PHONES = ['+201000000201', '+201000000202', '+201000000203', '+201000000199'] as const

export const staffPage1: StaffMember[] = [
  {
    id: MONA_ID,
    full_name: 'Mona Manager',
    phone_number: PHONES[0],
    role: 'MANAGER',
    is_active: true,
    created_at: '2026-12-01T08:00:00Z',
  },
  {
    id: '11111111-0000-4000-8000-000000000002',
    full_name: 'Dina Dispatcher',
    phone_number: PHONES[1],
    role: 'DISPATCHER',
    is_active: true,
    created_at: '2026-12-01T08:00:00Z',
  },
]
export const staffPage2: StaffMember[] = [
  {
    id: '11111111-0000-4000-8000-000000000003',
    full_name: 'Omar Roads Worker',
    phone_number: PHONES[2],
    role: 'WORKER',
    is_active: true,
    created_at: '2026-12-02T08:00:00Z',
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
