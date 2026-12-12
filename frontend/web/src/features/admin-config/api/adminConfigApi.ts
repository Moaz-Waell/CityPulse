import type { components } from '@/shared/api/generated/openapi-civic'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type Department = Schemas['DepartmentOut']
export type DepartmentBody = Schemas['DepartmentIn']
export type DepartmentPatch = Schemas['DepartmentPatchIn']
export type Category = Schemas['CategoryOut']
export type CategoryBody = Schemas['CategoryIn']
export type CategoryPatch = Schemas['CategoryPatchIn']
export type Zone = Schemas['ZoneOut']
export type ZoneBody = Schemas['ZoneIn']
export type ZonePatch = Schemas['ZonePatchIn']

const id = (n: number) => encodeURIComponent(String(n))

/** GET /api/civic/departments — MANAGER, all, ordered by id (§21.1). */
export const getDepartments = (signal?: AbortSignal) => http<Department[]>('/civic/departments', { signal })
export const createDepartment = (body: DepartmentBody) =>
  http<Department>('/civic/departments', { method: 'POST', body })
export const updateDepartment = (departmentId: number, body: DepartmentPatch) =>
  http<Department>(`/civic/departments/${id(departmentId)}`, { method: 'PATCH', body })

/** GET /api/civic/categories?include_inactive=true — MANAGER, every category, from PostgreSQL. */
export const getAllCategories = (signal?: AbortSignal) =>
  http<Category[]>('/civic/categories', { signal, query: { include_inactive: true } })
export const createCategory = (body: CategoryBody) => http<Category>('/civic/categories', { method: 'POST', body })
export const updateCategory = (categoryId: number, body: CategoryPatch) =>
  http<Category>(`/civic/categories/${id(categoryId)}`, { method: 'PATCH', body })

/** GET /api/civic/zones — MANAGER, all zones with their boundary. */
export const getZones = (signal?: AbortSignal) => http<Zone[]>('/civic/zones', { signal })
export const createZone = (body: ZoneBody) => http<Zone>('/civic/zones', { method: 'POST', body })
export const updateZone = (zoneId: number, body: ZonePatch) =>
  http<Zone>(`/civic/zones/${id(zoneId)}`, { method: 'PATCH', body })
