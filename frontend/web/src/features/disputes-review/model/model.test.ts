import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { badgeText, takeNewDisputes } from './badge'
import { describeDecisionProblem } from './problems'

const problem = (status: number, code?: string) =>
  new ProblemError({ type: 'about:blank', title: 'Conflict', status, code, detail: `${code} detail`, retryable: status === 503 })

describe('disputes badge (R7)', () => {
  it('shows nothing for 0, the count up to 99, then 99+', () => {
    expect([0, 1, 3, 99, 100, 250].map(badgeText)).toEqual([null, '1', '3', '99', '99+', '99+'])
  })

  it('records the first load silently, then returns each new id once', () => {
    const seen: { current: Set<string> | null } = { current: null }
    expect(takeNewDisputes(seen, [{ id: 'a' }, { id: 'b' }])).toEqual([])
    expect(takeNewDisputes(seen, [{ id: 'c' }, { id: 'a' }, { id: 'b' }])).toEqual([{ id: 'c' }])
    expect(takeNewDisputes(seen, [{ id: 'c' }, { id: 'a' }])).toEqual([])
    // A decided dispute leaving the list and coming back never toasts twice.
    expect(takeNewDisputes(seen, [{ id: 'b' }])).toEqual([])
  })

  it('an empty first load still counts as the first load', () => {
    const seen: { current: Set<string> | null } = { current: null }
    expect(takeNewDisputes(seen, [])).toEqual([])
    expect(takeNewDisputes(seen, [{ id: 'x' }])).toEqual([{ id: 'x' }])
  })
})

describe('decision problem mapping (R6)', () => {
  it('409 DISPUTE_ALREADY_DECIDED → reload + "Another manager already decided this dispute"', () => {
    expect(describeDecisionProblem(problem(409, 'DISPUTE_ALREADY_DECIDED'))).toEqual({
      key: 'disputes.problems.DISPUTE_ALREADY_DECIDED',
      reload: true,
      unavailable: false,
    })
  })

  it('409 TICKET_INVALID_TRANSITION and 404 NOT_FOUND reload too', () => {
    expect(describeDecisionProblem(problem(409, 'TICKET_INVALID_TRANSITION')).reload).toBe(true)
    expect(describeDecisionProblem(problem(404, 'NOT_FOUND')).key).toBe('disputes.problems.NOT_FOUND')
  })

  it('503 waits; network and unknown problems use plain text', () => {
    expect(describeDecisionProblem(problem(503, 'SERVICE_UNAVAILABLE')).unavailable).toBe(true)
    expect(describeDecisionProblem(problem(0)).key).toBe('disputes.problems.network')
    expect(describeDecisionProblem(problem(422, 'VALIDATION_FAILED'))).toMatchObject({ key: null, text: 'VALIDATION_FAILED detail' })
    expect(describeDecisionProblem('x').key).toBe('disputes.problems.generic')
  })
})
