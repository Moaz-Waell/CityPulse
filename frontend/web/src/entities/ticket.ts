/** Civic ticket lifecycle — SAD Table 1.3 (Civic Workflow Service). Types + pure helpers only. */

export const TICKET_STATES = [
  'SUBMITTED',
  'TRIAGED',
  'ASSIGNED',
  'EN_ROUTE',
  'IN_PROGRESS',
  'RESOLVED',
  'CLOSED_VERIFIED',
  'DISPUTED_ESCALATED',
  'REOPENED',
  'CLOSED_BY_MANAGER',
  'CLOSED_AUTO',
  'REJECTED',
] as const
export type TicketState = (typeof TICKET_STATES)[number]

/** Allowed next states (SAD Table 1.3 "Next states"). Final states map to []. */
export const TICKET_TRANSITIONS: Readonly<Record<TicketState, readonly TicketState[]>> = {
  SUBMITTED: ['TRIAGED', 'ASSIGNED', 'REJECTED'],
  TRIAGED: ['ASSIGNED', 'REJECTED'],
  ASSIGNED: ['EN_ROUTE'],
  EN_ROUTE: ['IN_PROGRESS'],
  IN_PROGRESS: ['RESOLVED'],
  RESOLVED: ['CLOSED_VERIFIED', 'DISPUTED_ESCALATED', 'CLOSED_AUTO'],
  CLOSED_VERIFIED: [],
  DISPUTED_ESCALATED: ['REOPENED', 'CLOSED_BY_MANAGER'],
  REOPENED: ['ASSIGNED'],
  CLOSED_BY_MANAGER: [],
  CLOSED_AUTO: [],
  REJECTED: [],
}

/** States that still count as "open" for the 30 m nearby check (SAD §1, civic rule 1). */
export const OPEN_TICKET_STATES: readonly TicketState[] = [
  'SUBMITTED',
  'TRIAGED',
  'ASSIGNED',
  'EN_ROUTE',
  'IN_PROGRESS',
  'RESOLVED',
  'DISPUTED_ESCALATED',
  'REOPENED',
]

/** Intake receipt states (Redis only, before a ticket exists — SAD Table 3.18). */
export const RECEIPT_STATES = ['QUEUED', 'ACCEPTED', 'MERGED', 'FAILED'] as const
export type ReceiptState = (typeof RECEIPT_STATES)[number]

/** Triage severity (SAD Table 4.4, POST /tickets/{id}/triage). */
export const TICKET_SEVERITIES = ['LOW', 'MEDIUM', 'HIGH'] as const
export type TicketSeverity = (typeof TICKET_SEVERITIES)[number]

export function isTicketState(value: unknown): value is TicketState {
  return typeof value === 'string' && (TICKET_STATES as readonly string[]).includes(value)
}

export function canTransitionTicket(from: TicketState, to: TicketState): boolean {
  return TICKET_TRANSITIONS[from].includes(to)
}

export function isTicketFinal(state: TicketState): boolean {
  return TICKET_TRANSITIONS[state].length === 0
}

export function isTicketOpen(state: TicketState): boolean {
  return OPEN_TICKET_STATES.includes(state)
}

/**
 * Console status groups (P3-04 R3, DESIGN_SYSTEM §6 `CpMapPin`). Every state belongs to exactly
 * one group; the keys match `CIVIC_PIN_TOKENS` in shared/map/layers.ts.
 */
export const TICKET_STATUS_GROUPS = {
  open: ['SUBMITTED', 'TRIAGED', 'REOPENED'],
  inWork: ['ASSIGNED', 'EN_ROUTE', 'IN_PROGRESS'],
  fixed: ['RESOLVED'],
  disputed: ['DISPUTED_ESCALATED'],
  closed: ['CLOSED_VERIFIED', 'CLOSED_AUTO', 'CLOSED_BY_MANAGER', 'REJECTED'],
} as const satisfies Record<string, readonly TicketState[]>
export type TicketStatusGroup = keyof typeof TICKET_STATUS_GROUPS
export const TICKET_STATUS_GROUP_KEYS = Object.keys(TICKET_STATUS_GROUPS) as TicketStatusGroup[]

export function statusGroupOf(state: TicketState): TicketStatusGroup {
  for (const group of TICKET_STATUS_GROUP_KEYS) {
    if ((TICKET_STATUS_GROUPS[group] as readonly TicketState[]).includes(state)) return group
  }
  throw new Error(`no status group for ${state}`)
}

/** The states of the given groups, in TICKET_STATES order (for repeated `status=` params). */
export function statesForGroups(groups: readonly TicketStatusGroup[]): TicketState[] {
  return TICKET_STATES.filter((state) => groups.includes(statusGroupOf(state)))
}

/** `"CP-"` + the first 8 hex digits of the id, upper case (architecture §17; not an API field). */
export function ticketRef(id: string): string {
  return `CP-${id.replaceAll('-', '').slice(0, 8).toUpperCase()}`
}
