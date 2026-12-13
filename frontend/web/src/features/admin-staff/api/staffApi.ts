import type { components } from '@/shared/api/generated/openapi-identity'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type StaffMember = Schemas['StaffMemberView']
export type StaffRole = StaffMember['role']
export type StaffPage = Schemas['StaffListResponse']
export type StaffCreate = Schemas['StaffCreateRequest']
export type StaffUpdate = Schemas['StaffUpdateRequest']
/** `POST` / `PATCH /staff` answer `{user: StaffMemberView}` (P2-01). */
export type StaffUserResponse = Schemas['StaffUserResponse']

export const STAFF_ROLES: readonly StaffRole[] = ['WORKER', 'DISPATCHER', 'MANAGER']
export const STAFF_PAGE_SIZE = 50

/** GET /api/identity/staff?role&limit=50&cursor — MANAGER, oldest first (R3). */
export const getStaffPage = (role: StaffRole | null, cursor: string | null, signal?: AbortSignal) =>
  http<StaffPage>('/identity/staff', {
    signal,
    query: { role, limit: STAFF_PAGE_SIZE, cursor },
  })

/** POST /api/identity/staff → 201 {user}. The phone number travels in the body only (R4). */
export const createStaff = (body: StaffCreate) => http<StaffUserResponse>('/identity/staff', { method: 'POST', body })

/** PATCH /api/identity/staff/{user_id} `{role?, is_active?}` → 200 {user}. */
export const updateStaff = (userId: string, body: StaffUpdate) =>
  http<StaffUserResponse>(`/identity/staff/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    body,
  })
