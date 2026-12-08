/** Emergency SOS lifecycle — SAD Table 1.4 (Emergency Realtime Service). Types + pure helpers only. */

export const EMERGENCY_STATES = [
  'RECEIVED',
  'ACKNOWLEDGED',
  'DISPATCHED',
  'ON_SCENE',
  'CLOSED',
  'CANCELLED',
  'FALSE_ALARM',
] as const
export type EmergencyState = (typeof EMERGENCY_STATES)[number]

export const EMERGENCY_TRANSITIONS: Readonly<Record<EmergencyState, readonly EmergencyState[]>> = {
  RECEIVED: ['ACKNOWLEDGED', 'CANCELLED', 'FALSE_ALARM'],
  ACKNOWLEDGED: ['DISPATCHED', 'CANCELLED', 'FALSE_ALARM'],
  DISPATCHED: ['ON_SCENE'],
  ON_SCENE: ['CLOSED'],
  CLOSED: [],
  CANCELLED: [],
  FALSE_ALARM: [],
}

/** Branch values (SAD Table 3.17 `emergencies.branch`, Table 4.5 POST /sos). */
export const EMERGENCY_BRANCHES = ['POLICE', 'AMBULANCE', 'FIRE', 'UNCLASSIFIED'] as const
export type EmergencyBranch = (typeof EMERGENCY_BRANCHES)[number]

export const EMERGENCY_PRIORITIES = ['P1', 'P2', 'P3'] as const
export type EmergencyPriority = (typeof EMERGENCY_PRIORITIES)[number]

/**
 * FR-13 call status values (SAD `CALL_STATUS` event, ADR-011 §4, architecture §19.8).
 * QUEUED is the status of the `202` and the first `call.updated` (P4-03).
 */
export const CALL_STATUSES = ['QUEUED', 'RINGING', 'IN_PROGRESS', 'COMPLETED', 'NO_ANSWER', 'FAILED'] as const
export type CallStatus = (typeof CALL_STATUSES)[number]

/** A call in one of these blocks a new call (`409 CALL_IN_PROGRESS`, §19.8). */
export const ACTIVE_CALL_STATUSES: readonly CallStatus[] = ['QUEUED', 'RINGING', 'IN_PROGRESS']

export function isCallStatus(value: unknown): value is CallStatus {
  return typeof value === 'string' && (CALL_STATUSES as readonly string[]).includes(value)
}

export function isCallActive(status: string | null | undefined): boolean {
  return isCallStatus(status) && ACTIVE_CALL_STATUSES.includes(status)
}

/**
 * Sub-types and default priority (architecture §19.2, FR-06). Mirrored by hand: no endpoint
 * serves the catalog (proposed in the P4-04 report §9). UNCLASSIFIED has no sub-type and is P1.
 */
export const SUB_TYPES = {
  POLICE: { TRAFFIC_ACCIDENT: 'P2', VIOLENT_CRIME: 'P1', ROBBERY_THEFT: 'P2', PUBLIC_DISTURBANCE: 'P3' },
  AMBULANCE: { SEVERE_BLEEDING: 'P1', UNCONSCIOUS: 'P1', HEART_BREATHING: 'P1', BURNS_POISONING: 'P1' },
  FIRE: { BUILDING_FIRE: 'P1', VEHICLE_FIRE: 'P2', GAS_LEAK: 'P1', TRAPPED_COLLAPSE: 'P1' },
  UNCLASSIFIED: {},
} as const satisfies Record<EmergencyBranch, Record<string, EmergencyPriority>>

/** Sub-type codes of one branch, in catalog order. */
export function subTypesFor(branch: EmergencyBranch): string[] {
  return Object.keys(SUB_TYPES[branch])
}

/** Default priority of a branch/sub-type pair (§19.2); UNCLASSIFIED or no sub-type → P1. */
export function defaultPriority(branch: EmergencyBranch, subType: string | null): EmergencyPriority {
  const table = SUB_TYPES[branch] as Readonly<Record<string, EmergencyPriority>>
  return (subType !== null ? table[subType] : undefined) ?? 'P1'
}

export function isSubTypeOf(branch: EmergencyBranch, subType: string | null): boolean {
  if (branch === 'UNCLASSIFIED') return subType === null
  return subType === null || subType in SUB_TYPES[branch]
}

export function isEmergencyState(value: unknown): value is EmergencyState {
  return typeof value === 'string' && (EMERGENCY_STATES as readonly string[]).includes(value)
}

export function canTransitionEmergency(from: EmergencyState, to: EmergencyState): boolean {
  return EMERGENCY_TRANSITIONS[from].includes(to)
}

export function isEmergencyFinal(state: EmergencyState): boolean {
  return EMERGENCY_TRANSITIONS[state].length === 0
}

/** GPS tracking runs from RECEIVED until a final state (SAD §1, Figure 2). */
export function isEmergencyActive(state: EmergencyState): boolean {
  return !isEmergencyFinal(state)
}

/**
 * Seq-aware merge rule for `alert.updated` frames (SAD Table 4.7 note):
 * apply only if the incoming seq is newer than the last one seen.
 */
export function isNewerSeq(lastSeen: number | undefined, incoming: number): boolean {
  return lastSeen === undefined || incoming > lastSeen
}
