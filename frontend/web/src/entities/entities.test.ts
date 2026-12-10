import { describe, expect, it } from 'vitest'
import { EMERGENCY_STATUS_STYLES, RECEIPT_STATUS_STYLES, TICKET_STATUS_STYLES } from '@/shared/design-system'
import { averageRating, isRatingValue } from './rating'
import {
  CALL_STATUSES,
  canTransitionEmergency,
  defaultPriority,
  EMERGENCY_STATES,
  isEmergencyActive,
  isCallActive,
  isEmergencyFinal,
  isSubTypeOf,
  SUB_TYPES,
  subTypesFor,
  isNewerSeq,
} from './emergency'
import {
  canTransitionTicket,
  isTicketFinal,
  isTicketOpen,
  RECEIPT_STATES,
  statesForGroups,
  statusGroupOf,
  TICKET_STATES,
  TICKET_STATUS_GROUP_KEYS,
  TICKET_STATUS_GROUPS,
  ticketRef,
  ageParts,
  allowedTicketActions,
  categoryLabelKey,
  toSeverity,
  type TicketAction,
  type TicketState,
} from './ticket'
import { CIVIC_PIN_TOKENS } from '@/shared/map/layers'
import { currentCrewId, WORK_ORDER_ACTION_TARGET } from './workOrder'
import { type Crew, isAssignable, orderCrewsForTicket } from './crew'

describe('ticket states (SAD Table 1.3)', () => {
  it('has the 12 states and a badge for each', () => {
    expect(TICKET_STATES).toHaveLength(12)
    expect(Object.keys(TICKET_STATUS_STYLES).sort()).toEqual([...TICKET_STATES].sort())
    expect(Object.keys(RECEIPT_STATUS_STYLES).sort()).toEqual([...RECEIPT_STATES].sort())
  })

  it('follows the transition table', () => {
    expect(canTransitionTicket('SUBMITTED', 'ASSIGNED')).toBe(true)
    expect(canTransitionTicket('ASSIGNED', 'RESOLVED')).toBe(false)
    expect(canTransitionTicket('RESOLVED', 'CLOSED_AUTO')).toBe(true)
    expect(canTransitionTicket('REOPENED', 'ASSIGNED')).toBe(true)
    expect(['CLOSED_VERIFIED', 'CLOSED_BY_MANAGER', 'CLOSED_AUTO', 'REJECTED'].every((s) => isTicketFinal(s as never))).toBe(true)
  })

  it('counts RESOLVED as open for the 30 m check', () => {
    expect(isTicketOpen('RESOLVED')).toBe(true)
    expect(isTicketOpen('CLOSED_AUTO')).toBe(false)
  })
})

describe('emergency states (SAD Table 1.4)', () => {
  it('has the 7 states and a badge for each', () => {
    expect(EMERGENCY_STATES).toHaveLength(7)
    expect(Object.keys(EMERGENCY_STATUS_STYLES).sort()).toEqual([...EMERGENCY_STATES].sort())
  })

  it('allows cancel only before dispatch', () => {
    expect(canTransitionEmergency('ACKNOWLEDGED', 'CANCELLED')).toBe(true)
    expect(canTransitionEmergency('DISPATCHED', 'CANCELLED')).toBe(false)
    expect(isEmergencyFinal('FALSE_ALARM')).toBe(true)
    expect(isEmergencyActive('ON_SCENE')).toBe(true)
  })

  it('applies alert.updated only for a newer seq', () => {
    expect(isNewerSeq(undefined, 1)).toBe(true)
    expect(isNewerSeq(4, 5)).toBe(true)
    expect(isNewerSeq(5, 5)).toBe(false)
    expect(isNewerSeq(5, 3)).toBe(false)
  })

  it('mirrors the §19.2 sub-type catalog and default priorities', () => {
    expect(subTypesFor('AMBULANCE')).toEqual(['SEVERE_BLEEDING', 'UNCONSCIOUS', 'HEART_BREATHING', 'BURNS_POISONING'])
    expect(subTypesFor('UNCLASSIFIED')).toEqual([])
    expect(Object.values(SUB_TYPES).reduce<number>((n, t) => n + Object.keys(t).length, 0)).toBe(12)
    expect(defaultPriority('POLICE', 'PUBLIC_DISTURBANCE')).toBe('P3')
    expect(defaultPriority('FIRE', 'VEHICLE_FIRE')).toBe('P2')
    expect(defaultPriority('UNCLASSIFIED', null)).toBe('P1')
    expect(isSubTypeOf('FIRE', 'GAS_LEAK')).toBe(true)
    expect(isSubTypeOf('POLICE', 'GAS_LEAK')).toBe(false)
    expect(isSubTypeOf('UNCLASSIFIED', 'GAS_LEAK')).toBe(false)
  })

  it('knows QUEUED and which call statuses block a new call', () => {
    expect(CALL_STATUSES[0]).toBe('QUEUED')
    expect(['QUEUED', 'RINGING', 'IN_PROGRESS'].every(isCallActive)).toBe(true)
    expect(['COMPLETED', 'NO_ANSWER', 'FAILED', null, 'X'].some(isCallActive)).toBe(false)
  })
})

describe('work orders, crews, ratings', () => {
  it('maps crew actions to ticket states', () => {
    expect(WORK_ORDER_ACTION_TARGET).toEqual({ START_TRAVEL: 'EN_ROUTE', START_WORK: 'IN_PROGRESS' })
  })
  it('only active crews are assignable', () => {
    expect(isAssignable({ is_active: false })).toBe(false)
  })
  it('validates 1–5 ratings and averages them', () => {
    expect([0, 1, 5, 6, 2.5].map(isRatingValue)).toEqual([false, true, true, false, false])
    expect(averageRating([4, 5])).toBe(4.5)
    expect(averageRating([])).toBeNull()
  })
})

describe('ticket status groups and ref (P3-04 R3, R5)', () => {
  it('puts every state in exactly one group', () => {
    const all = Object.values(TICKET_STATUS_GROUPS).flat()
    expect([...all].sort()).toEqual([...TICKET_STATES].sort())
    expect(new Set(all).size).toBe(all.length)
  })

  it('uses the CpMapPin group keys', () => {
    expect([...TICKET_STATUS_GROUP_KEYS].sort()).toEqual(Object.keys(CIVIC_PIN_TOKENS).sort())
  })

  it.each([
    ['SUBMITTED', 'open'],
    ['REOPENED', 'open'],
    ['EN_ROUTE', 'inWork'],
    ['RESOLVED', 'fixed'],
    ['DISPUTED_ESCALATED', 'disputed'],
    ['REJECTED', 'closed'],
    ['CLOSED_AUTO', 'closed'],
  ] as const)('%s → %s', (state, group) => {
    expect(statusGroupOf(state)).toBe(group)
  })

  it('maps groups to states in lifecycle order', () => {
    expect(statesForGroups(['open', 'fixed'])).toEqual(['SUBMITTED', 'TRIAGED', 'RESOLVED', 'REOPENED'])
    expect(statesForGroups([])).toEqual([])
  })

  it('builds the CP- reference from the first 8 hex digits', () => {
    expect(ticketRef('7b1cdeaf-0000-4000-8000-000000000000')).toBe('CP-7B1CDEAF')
  })
})

describe('allowed console actions per status (P5-05 R1, SAD Table 1.3)', () => {
  const expected: Record<TicketState, TicketAction[]> = {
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

  it.each(TICKET_STATES.map((s) => [s, expected[s]] as const))('%s → %j', (state, actions) => {
    expect(allowedTicketActions(state)).toEqual(actions)
  })

  it('only offers actions whose target state the transition table allows', () => {
    const target: Record<TicketAction, TicketState> = { TRIAGE: 'TRIAGED', REJECT: 'REJECTED', ASSIGN: 'ASSIGNED', REASSIGN: 'ASSIGNED' }
    for (const state of TICKET_STATES) {
      for (const action of allowedTicketActions(state)) {
        if (action === 'REASSIGN') expect(state).toBe('ASSIGNED')
        else expect(canTransitionTicket(state, target[action])).toBe(true)
      }
    }
  })

  it('narrows the string severity, MEDIUM for anything unknown', () => {
    expect(['LOW', 'MEDIUM', 'HIGH', 'URGENT', null].map(toSeverity)).toEqual(['LOW', 'MEDIUM', 'HIGH', 'MEDIUM', 'MEDIUM'])
  })
})

describe('category labels by code (P5-05 R4)', () => {
  it('has a key for the 5 seeded codes and none for an unknown one', () => {
    expect(categoryLabelKey('ROADS_PAVEMENT')).toBe('civic.categories.ROADS_PAVEMENT')
    expect(categoryLabelKey('PARKS_PUBLIC')).toBe('civic.categories.PARKS_PUBLIC')
    expect(categoryLabelKey('NEW_CATEGORY')).toBeNull()
  })
})

describe('suggested-crew ordering (P5-05 R3)', () => {
  // Seed crews (infra/seed): 1 Downtown Roads (zone 1, dept 1) … 5 Downtown Parks (zone 1, dept 5).
  const crews: Crew[] = [
    { id: 1, name: 'Downtown Roads Crew', zone_id: 1, department_id: 1, is_active: true },
    { id: 2, name: 'Zamalek Lighting Crew', zone_id: 2, department_id: 2, is_active: true },
    { id: 3, name: 'Garden City Water Crew', zone_id: 3, department_id: 3, is_active: true },
    { id: 5, name: 'Downtown Parks Crew', zone_id: 1, department_id: 5, is_active: true },
    { id: 6, name: 'Zamalek Roads Crew', zone_id: 2, department_id: 1, is_active: true },
    { id: 7, name: 'Old Downtown Roads Crew', zone_id: 1, department_id: 1, is_active: false },
  ]
  const ids = (list: { crew: Crew }[]) => list.map((o) => o.crew.id)

  it('puts dept + zone first (Suggested), then the department, then others (same zone first), inactive last', () => {
    const ordered = orderCrewsForTicket(crews, 1, 1)
    expect(ids(ordered)).toEqual([1, 6, 5, 2, 3, 7])
    expect(ordered.map((o) => o.group)).toEqual(['suggested', 'department', 'other', 'other', 'other', 'suggested'])
    expect(ordered.map((o) => o.assignable)).toEqual([true, true, true, true, true, false])
  })

  it('has no Suggested group for a ticket outside all zones (zone_id = null)', () => {
    const ordered = orderCrewsForTicket(crews, 1, null)
    expect(ordered.some((o) => o.group === 'suggested')).toBe(false)
    expect(ids(ordered)).toEqual([1, 6, 2, 3, 5, 7])
    expect(ordered.slice(0, 2).every((o) => o.group === 'department')).toBe(true)
  })

  it('without a known category every crew is "other" (same zone first)', () => {
    expect(ids(orderCrewsForTicket(crews, null, 2))).toEqual([2, 6, 1, 3, 5, 7])
  })

  it('does not change the input array', () => {
    const copy = [...crews]
    orderCrewsForTicket(crews, 1, 1)
    expect(crews).toEqual(copy)
  })
})

describe('current crew (P5-05 R3)', () => {
  it('is the crew of an ACTIVE work order only', () => {
    expect(currentCrewId({ crew_id: 1, status: 'ACTIVE' })).toBe(1)
    expect(currentCrewId({ crew_id: 1, status: 'COMPLETED' })).toBeNull()
    expect(currentCrewId({ crew_id: 1, status: 'CANCELLED' })).toBeNull()
    expect(currentCrewId(null)).toBeNull()
    expect(currentCrewId(undefined)).toBeNull()
  })
})

describe('ticket age (P5-05 R1)', () => {
  const now = new Date('2026-12-10T12:00:00Z')
  it.each([
    ['2026-12-10T11:58:30Z', { unit: 'm', n: 1 }],
    ['2026-12-10T09:00:00Z', { unit: 'h', n: 3 }],
    ['2026-12-07T11:00:00Z', { unit: 'd', n: 3 }],
    ['2026-12-10T12:05:00Z', { unit: 'm', n: 0 }],
  ] as const)('%s → %j', (iso, parts) => {
    expect(ageParts(iso, now)).toEqual(parts)
  })
})
