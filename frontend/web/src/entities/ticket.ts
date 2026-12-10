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

/** Console (manager) actions on a ticket (SAD Table 1.3, architecture §20.2–20.3). */
export type TicketAction = 'TRIAGE' | 'REJECT' | 'ASSIGN' | 'REASSIGN'

const TICKET_ACTIONS: Readonly<Record<TicketState, readonly TicketAction[]>> = {
  SUBMITTED: ['TRIAGE', 'REJECT', 'ASSIGN'],
  TRIAGED: ['REJECT', 'ASSIGN'],
  ASSIGNED: ['REASSIGN'],
  EN_ROUTE: [],
  IN_PROGRESS: [],
  RESOLVED: [],
  CLOSED_VERIFIED: [],
  DISPUTED_ESCALATED: [],
  REOPENED: ['ASSIGN'],
  CLOSED_BY_MANAGER: [],
  CLOSED_AUTO: [],
  REJECTED: [],
}

/** The buttons the triage drawer shows for a status (disputes are decided on /disputes). */
export function allowedTicketActions(state: TicketState): readonly TicketAction[] {
  return TICKET_ACTIONS[state]
}

/** List/detail `severity` is typed `string`; anything unknown counts as MEDIUM (the DB default). */
export function toSeverity(value: string | null | undefined): TicketSeverity {
  return (TICKET_SEVERITIES as readonly string[]).includes(value ?? '') ? (value as TicketSeverity) : 'MEDIUM'
}

/** The 5 seeded category codes with an i18n label (`civic.categories.<CODE>`). */
export const KNOWN_CATEGORY_CODES = [
  'ROADS_PAVEMENT',
  'STREET_LIGHTING',
  'WATER_SEWAGE',
  'WASTE_MANAGEMENT',
  'PARKS_PUBLIC',
] as const

/** i18n key for a category label, or null for an unknown code (show the API `name` then). */
export function categoryLabelKey(code: string): string | null {
  return (KNOWN_CATEGORY_CODES as readonly string[]).includes(code) ? `civic.categories.${code}` : null
}

/** Compact age for tables and cards ("3 h"): minutes below 1 h, hours below 1 day, else days. */
export function ageParts(iso: string, now: Date = new Date()): { unit: 'm' | 'h' | 'd'; n: number } {
  const minutes = Math.max(0, Math.floor((now.getTime() - Date.parse(iso)) / 60_000))
  if (minutes < 60) return { unit: 'm', n: minutes }
  if (minutes < 24 * 60) return { unit: 'h', n: Math.floor(minutes / 60) }
  return { unit: 'd', n: Math.floor(minutes / (24 * 60)) }
}

/**
 * Category name by `code` (P5-05 R4): the i18n label for a seeded code, else the API `name`,
 * else `#id` while the catalog is not loaded. `translate` is i18next's `t`.
 */
export function categoryLabel(
  translate: (key: string) => string,
  categories: readonly { id: number; code: string; name: string }[] | undefined,
  id: number,
): string {
  const category = categories?.find((c) => c.id === id)
  if (!category) return `#${id}`
  const key = categoryLabelKey(category.code)
  return key ? translate(key) : category.name
}
