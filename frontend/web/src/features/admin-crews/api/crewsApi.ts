import type { components as Civic } from '@/shared/api/generated/openapi-civic'
import type { components as Identity } from '@/shared/api/generated/openapi-identity'
import { http } from '@/shared/api/http'

type CivicSchemas = Civic['schemas']

export type Crew = CivicSchemas['CrewOut']
export type CrewBody = CivicSchemas['CrewIn']
export type CrewPatch = CivicSchemas['CrewPatchIn']
export type CrewMember = CivicSchemas['CrewMemberOut']
export type CrewMemberBody = CivicSchemas['CrewMemberIn']
export type Zone = CivicSchemas['ZoneOut']
export type Department = CivicSchemas['DepartmentOut']
export type StaffMember = Identity['schemas']['StaffMemberView']
export type StaffPage = Identity['schemas']['StaffListResponse']

const seg = (v: number | string) => encodeURIComponent(String(v))

/** GET /api/civic/crews — MANAGER, all crews ordered by id (§20.3). */
export const getCrews = (signal?: AbortSignal) => http<Crew[]>('/civic/crews', { signal })
export const createCrew = (body: CrewBody) => http<Crew>('/civic/crews', { method: 'POST', body })
export const updateCrew = (crewId: number, body: CrewPatch) =>
  http<Crew>(`/civic/crews/${seg(crewId)}`, { method: 'PATCH', body })

/** GET /api/civic/crews/{id}/members — ordered by is_lead desc, joined_at (§21.1). */
export const getCrewMembers = (crewId: number, signal?: AbortSignal) =>
  http<CrewMember[]>(`/civic/crews/${seg(crewId)}/members`, { signal })
/** POST = add (201) or update (200) — a re-add updates display_name / is_lead. */
export const putCrewMember = (crewId: number, body: CrewMemberBody) =>
  http<CrewMember>(`/civic/crews/${seg(crewId)}/members`, {
    method: 'POST',
    body,
  })
export const removeCrewMember = (crewId: number, userId: string) =>
  http<void>(`/civic/crews/${seg(crewId)}/members/${seg(userId)}`, {
    method: 'DELETE',
  })

export const getZones = (signal?: AbortSignal) => http<Zone[]>('/civic/zones', { signal })
export const getDepartments = (signal?: AbortSignal) => http<Department[]>('/civic/departments', { signal })

/** GET /api/identity/staff?role=WORKER — one page (max 100 per page, P2-01). */
export const getWorkerPage = (cursor: string | null, signal?: AbortSignal) =>
  http<StaffPage>('/identity/staff', {
    signal,
    query: { role: 'WORKER', limit: WORKER_PAGE_SIZE, cursor },
  })

export const WORKER_PAGE_SIZE = 100
/** R2: the picker loads at most 500 workers (5 pages). */
export const WORKER_MAX = 500

/** Every page of WORKER staff, following the cursor, at most WORKER_MAX people. */
export async function getAllWorkers(signal?: AbortSignal): Promise<StaffMember[]> {
  const all: StaffMember[] = []
  let cursor: string | null = null
  do {
    const page: StaffPage = await getWorkerPage(cursor, signal)
    all.push(...page.items)
    cursor = page.next_cursor
  } while (cursor && all.length < WORKER_MAX)
  return all.slice(0, WORKER_MAX)
}
