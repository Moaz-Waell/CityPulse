/** Crews — SAD Table 3.16 `crews`, `crew_members` (Civic). Types + pure helpers only. */
import type { components } from '@/shared/api/generated/openapi-civic'

/** `GET /api/civic/crews` item (architecture §20.3). Rows are never deleted. */
export type Crew = components['schemas']['CrewOut']

/** Inactive crews cannot receive work orders (422 CREW_INACTIVE). */
export function isAssignable(crew: Pick<Crew, 'is_active'>): boolean {
  return crew.is_active
}

/** Suggested = same department and same zone; then same department; then every other crew. */
export type CrewGroup = 'suggested' | 'department' | 'other'

export interface OrderedCrew<C> {
  crew: C
  group: CrewGroup
  /** False for an inactive crew (shown disabled with "Inactive"). */
  assignable: boolean
}

type CrewFields = Pick<Crew, 'id' | 'zone_id' | 'department_id' | 'is_active'>

const GROUP_RANK: Record<CrewGroup, number> = { suggested: 0, department: 1, other: 2 }

/**
 * Crew list order for the assign dialog (P5-05 R3). Active crews first:
 * 1. the category's department **and** the ticket's zone ("Suggested");
 * 2. the category's department, other zones;
 * 3. every other crew (crews of the ticket's zone first).
 * Inactive crews follow, in the same group order. Ties keep `id` order (the API order).
 * A ticket outside all zones (`zone_id = null`) has no "Suggested" group.
 */
export function orderCrewsForTicket<C extends CrewFields>(
  crews: readonly C[],
  departmentId: number | null,
  zoneId: number | null,
): OrderedCrew<C>[] {
  const groupOf = (c: C): CrewGroup => {
    if (departmentId !== null && c.department_id === departmentId) {
      return zoneId !== null && c.zone_id === zoneId ? 'suggested' : 'department'
    }
    return 'other'
  }
  const sameZone = (c: C) => (zoneId !== null && c.zone_id === zoneId ? 0 : 1)
  return crews
    .map((crew) => ({ crew, group: groupOf(crew), assignable: isAssignable(crew) }))
    .sort(
      (a, b) =>
        Number(!a.assignable) - Number(!b.assignable) ||
        GROUP_RANK[a.group] - GROUP_RANK[b.group] ||
        (a.group === 'other' ? sameZone(a.crew) - sameZone(b.crew) : 0) ||
        a.crew.id - b.crew.id,
    )
}
