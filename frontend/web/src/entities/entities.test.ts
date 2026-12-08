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
} from './ticket'
import { CIVIC_PIN_TOKENS } from '@/shared/map/layers'
import { WORK_ORDER_ACTION_TARGET } from './workOrder'
import { isAssignable } from './crew'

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
