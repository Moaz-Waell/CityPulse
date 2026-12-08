import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { DINA, KARIM, view } from '../test/fixtures'
import { actionsFor, describeProblem, handlerOf, retryWaitSeconds } from './actions'

const pb = (status: number, code: string, extra: Record<string, unknown> = {}, retryAfterS?: number) =>
  new ProblemError({ type: 't', title: code, status, code, retryable: status === 503, ...extra }, retryAfterS)

describe('action buttons by status and handler (R5, §19.5)', () => {
  const keys = (v: ReturnType<typeof view>, me = DINA) =>
    actionsFor(v, me).map((a) => `${a.action}:${a.enabled ? 'on' : 'off'}`)

  it('RECEIVED: any dispatcher may acknowledge or mark a false alarm', () => {
    expect(keys(view())).toEqual(['acknowledge:on', 'false-alarm:on'])
  })

  it('ACKNOWLEDGED: dispatch + false alarm for the handler only', () => {
    expect(keys(view({ status: 'ACKNOWLEDGED', handled_by: DINA }))).toEqual(['dispatch:on', 'false-alarm:on'])
    expect(keys(view({ status: 'ACKNOWLEDGED', handled_by: KARIM }))).toEqual(['dispatch:off', 'false-alarm:off'])
  })

  it('DISPATCHED → on scene, ON_SCENE → close, for the handler', () => {
    expect(keys(view({ status: 'DISPATCHED', handled_by: DINA }))).toEqual(['on-scene:on'])
    expect(keys(view({ status: 'ON_SCENE', handled_by: DINA }))).toEqual(['close:on'])
    expect(keys(view({ status: 'ON_SCENE', handled_by: KARIM }))).toEqual(['close:off'])
  })

  it('final alerts have no actions', () => {
    for (const status of ['CLOSED', 'CANCELLED', 'FALSE_ALARM'] as const) expect(keys(view({ status }))).toEqual([])
  })

  it('disabled buttons say why', () => {
    const [dispatch] = actionsFor(view({ status: 'ACKNOWLEDGED', handled_by: KARIM }), DINA)
    expect(dispatch!.reasonKey).toBe('dispatcher.actions.notHandlerHint')
  })

  it('handler label: "You" for the signed-in user, otherwise "another dispatcher"', () => {
    expect(handlerOf(view({ handled_by: DINA }), DINA)).toBe('you')
    expect(handlerOf(view({ handled_by: KARIM }), DINA)).toBe('other')
    expect(handlerOf(view(), DINA)).toBeNull()
  })
})

describe('problem mapping (R5)', () => {
  it('409 ALREADY_HANDLED_BY_OTHER → another dispatcher is handling this alert; reload', () => {
    expect(describeProblem(pb(409, 'ALREADY_HANDLED_BY_OTHER'))).toMatchObject({
      key: 'dispatcher.problem.ALREADY_HANDLED_BY_OTHER',
      reload: true,
      waitS: 0,
    })
  })

  it('409 EMERGENCY_INVALID_TRANSITION carries the current status; reload', () => {
    expect(describeProblem(pb(409, 'EMERGENCY_INVALID_TRANSITION', { current_status: 'DISPATCHED' }))).toMatchObject({
      key: 'dispatcher.problem.EMERGENCY_INVALID_TRANSITION',
      params: { status: 'DISPATCHED' },
      reload: true,
    })
  })

  it('403 NOT_HANDLER → reload and disable', () => {
    expect(describeProblem(pb(403, 'NOT_HANDLER'))).toMatchObject({ key: 'dispatcher.problem.NOT_HANDLER', reload: true })
  })

  it('409 CALL_IN_PROGRESS keeps its meaning', () => {
    expect(describeProblem(pb(409, 'CALL_IN_PROGRESS')).key).toBe('dispatcher.problem.CALL_IN_PROGRESS')
  })

  it('503 → wait max(back-off step, Retry-After), capped at 30 s', () => {
    expect(describeProblem(pb(503, 'SERVICE_UNAVAILABLE', {}, 5), 0)).toMatchObject({
      key: 'dispatcher.problem.unavailable',
      waitS: 5,
    })
    expect(retryWaitSeconds(pb(503, 'SERVICE_UNAVAILABLE', {}, 1), 3)).toBe(8)
    expect(retryWaitSeconds(pb(503, 'SERVICE_UNAVAILABLE', {}, 90), 0)).toBe(30)
    expect(retryWaitSeconds(pb(503, 'SERVICE_UNAVAILABLE'), 10)).toBe(30)
  })

  it('unknown codes fall back to the server detail, then the title', () => {
    const p = new ProblemError({ type: 't', title: 'Odd', status: 422, code: 'X', detail: 'Plain detail' })
    expect(describeProblem(p)).toMatchObject({ key: null, text: 'Plain detail' })
    expect(describeProblem(new Error('boom'))).toMatchObject({ key: 'dispatcher.problem.generic' })
  })
})
