import type { CrewMember, StaffMember } from '../api/crewsApi'

/** What the "Add worker" picker offers: never a phone number (R4). */
export interface WorkerOption {
  userId: string
  fullName: string
}

/** R2: active WORKER staff, minus the users already in this crew, ordered by name. */
export function selectableWorkers(staff: readonly StaffMember[], members: readonly CrewMember[]): WorkerOption[] {
  const inCrew = new Set(members.map((m) => m.user_id))
  return staff
    .filter((s) => s.role === 'WORKER' && s.is_active && !inCrew.has(s.id))
    .map((s) => ({ userId: s.id, fullName: s.full_name }))
    .sort((a, b) => a.fullName.localeCompare(b.fullName))
}

/** Case-insensitive search on the name (Arabic names match as typed). */
export function filterWorkers(options: readonly WorkerOption[], query: string): WorkerOption[] {
  const q = query.trim().toLocaleLowerCase()
  return q ? options.filter((o) => o.fullName.toLocaleLowerCase().includes(q)) : [...options]
}

/** The picker shows this many matches; typing narrows the list. */
export const PICKER_VISIBLE = 8
