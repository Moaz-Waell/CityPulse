import { describe, expect, it } from 'vitest'
import { ProblemError } from './problem'
import { MAX_RETRY_WAIT_S, retryWaitSeconds } from './retryWait'

const unavailable = (retryAfterS?: number) =>
  new ProblemError({ type: 'about:blank', title: 'Service unavailable', status: 503, retryable: true }, retryAfterS)

describe('retryWaitSeconds (§18 503 wait rule)', () => {
  it('uses the back-off step 1, 2, 4, 8 s without Retry-After', () => {
    expect([0, 1, 2, 3].map((n) => retryWaitSeconds(unavailable(), n))).toEqual([1, 2, 4, 8])
  })

  it('waits max(step, Retry-After)', () => {
    expect(retryWaitSeconds(unavailable(5), 0)).toBe(5)
    expect(retryWaitSeconds(unavailable(5), 3)).toBe(8)
  })

  it('caps the wait at 30 s', () => {
    expect(MAX_RETRY_WAIT_S).toBe(30)
    expect(retryWaitSeconds(unavailable(120), 0)).toBe(30)
    expect(retryWaitSeconds(unavailable(), 10)).toBe(30)
  })

  it('treats a non-problem error as no Retry-After', () => {
    expect(retryWaitSeconds(new Error('x'), 1)).toBe(2)
  })
})
