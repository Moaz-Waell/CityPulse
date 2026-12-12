import type { Crew, CrewPatch } from '../api/crewsApi'

export interface CrewForm {
  name: string
  zoneId: number | null
  departmentId: number | null
}

/**
 * PATCH body (P6-01 §10): only the fields that changed, never `null` (→ 422 on that field).
 * `null` result = nothing changed, so "Save" stays disabled.
 */
export function crewPatch(original: Crew, form: CrewForm): CrewPatch | null {
  const body: CrewPatch = {}
  const name = form.name.trim()
  if (name !== original.name) body.name = name
  if (form.zoneId !== null && form.zoneId !== original.zone_id) body.zone_id = form.zoneId
  if (form.departmentId !== null && form.departmentId !== original.department_id) body.department_id = form.departmentId
  return Object.keys(body).length > 0 ? body : null
}
