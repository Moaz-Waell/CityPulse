import type { components } from '@/shared/api/generated/openapi-civic'
import { boundaryFromVertices, ringToVertices, type LngLat } from './polygon'

type Schemas = components['schemas']

/**
 * PATCH bodies (P6-01 §10): only the fields that changed, never `null` (→ 422 on that field),
 * never `code` (→ 422). `null` result = nothing changed, so the dialog keeps "Save" disabled.
 */
export function departmentPatch(
  original: Schemas['DepartmentOut'],
  form: { name: string },
): Schemas['DepartmentPatchIn'] | null {
  const name = form.name.trim()
  return name !== original.name ? { name } : null
}

export interface CategoryForm {
  name: string
  departmentId: number
  slaHours: string
  sortOrder: string
}

export function categoryPatch(original: Schemas['CategoryOut'], form: CategoryForm): Schemas['CategoryPatchIn'] | null {
  const body: Schemas['CategoryPatchIn'] = {}
  const name = form.name.trim()
  if (name !== original.name) body.name = name
  if (form.departmentId !== original.department_id) body.department_id = form.departmentId
  const sla = Number(form.slaHours.trim())
  if (sla !== original.sla_hours) body.sla_hours = sla
  const sort = form.sortOrder.trim()
  if (sort !== '' && Number(sort) !== original.sort_order) body.sort_order = Number(sort)
  return Object.keys(body).length > 0 ? body : null
}

const sameRing = (a: number[][][], b: number[][][]) => JSON.stringify(a) === JSON.stringify(b)

export function zonePatch(
  original: Schemas['ZoneOut'],
  form: { name: string; vertices: readonly LngLat[] },
): Schemas['ZonePatchIn'] | null {
  const body: Schemas['ZonePatchIn'] = {}
  const name = form.name.trim()
  if (name !== original.name) body.name = name
  const next = boundaryFromVertices(form.vertices)
  const before = boundaryFromVertices(ringToVertices(original.boundary.coordinates[0] ?? []))
  if (!sameRing(next.coordinates, before.coordinates)) body.boundary = next
  return Object.keys(body).length > 0 ? body : null
}
