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

/** FR-13 call status values (SAD `CALL_STATUS` event, ADR-011 §4). */
export const CALL_STATUSES = ['RINGING', 'IN_PROGRESS', 'COMPLETED', 'NO_ANSWER', 'FAILED'] as const
export type CallStatus = (typeof CALL_STATUSES)[number]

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
