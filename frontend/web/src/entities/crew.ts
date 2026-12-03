/** Crews — SAD Table 3.16 `crews`, `crew_members` (Civic). Types + pure helpers only. */

export interface Crew {
  id: string
  /** Rows are never deleted; inactive crews cannot receive work orders (422 CREW_INACTIVE). */
  is_active: boolean
}

export function isAssignable(crew: Pick<Crew, 'is_active'>): boolean {
  return crew.is_active
}
