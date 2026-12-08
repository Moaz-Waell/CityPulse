import { describe, expect, it } from 'vitest'
import { shouldRetry } from './queryClient'
import { isProblemContentType, parseProblem, parseRetryAfter, ProblemError } from './problem'

/** Exact example body from CLAUDE.md §5 (AC7). */
const CLAUDE_MD_EXAMPLE = {
  type: 'https://citypulse.local/problems/outside-geofence',
  title: 'Photo taken outside the work site',
  status: 422,
  detail: 'The completion photo was taken 63.4 m from the ticket location (limit 50 m).',
  instance: '/api/civic/work-orders/7b1c…/completion',
  code: 'OUTSIDE_GEOFENCE',
  trace_id: '4f9e2c…',
  retryable: false,
  distance_m: 63.4,
}

describe('parseProblem', () => {
  it('parses the CLAUDE.md §5 example into a typed ProblemError', () => {
    const err = parseProblem(CLAUDE_MD_EXAMPLE, 422)
    expect(err).toBeInstanceOf(ProblemError)
    expect(err).toMatchObject({
      type: 'https://citypulse.local/problems/outside-geofence',
      title: 'Photo taken outside the work site',
      status: 422,
      detail: 'The completion photo was taken 63.4 m from the ticket location (limit 50 m).',
      instance: '/api/civic/work-orders/7b1c…/completion',
      code: 'OUTSIDE_GEOFENCE',
      traceId: '4f9e2c…',
      retryable: false,
    })
    expect(err.extras).toEqual({ distance_m: 63.4 })
    expect(err.message).toBe(CLAUDE_MD_EXAMPLE.detail)
  })

  it('falls back to about:blank and the HTTP status for non-problem bodies', () => {
    const err = parseProblem(undefined, 503, 'Service Unavailable')
    expect(err).toMatchObject({ type: 'about:blank', title: 'Service Unavailable', status: 503, retryable: false })
    expect(err.code).toBeUndefined()
  })

  it('parses Retry-After as whole seconds or ignores it', () => {
    expect(parseRetryAfter('7')).toBe(7)
    expect(parseRetryAfter(' 0 ')).toBe(0)
    expect(parseRetryAfter(null)).toBeUndefined()
    expect(parseRetryAfter('-1')).toBeUndefined()
    expect(parseRetryAfter('Wed, 21 Oct 2026 07:28:00 GMT')).toBeUndefined()
    expect(parseProblem({}, 503, '', 4).retryAfterS).toBe(4)
  })

  it('treats only retryable: true as retryable', () => {
    expect(parseProblem({ ...CLAUDE_MD_EXAMPLE, retryable: 'yes' }, 422).retryable).toBe(false)
    expect(parseProblem({ title: 'Busy', status: 503, retryable: true }, 503).retryable).toBe(true)
  })

  it('recognises the problem+json content type', () => {
    expect(isProblemContentType('application/problem+json; charset=utf-8')).toBe(true)
    expect(isProblemContentType('application/json')).toBe(false)
    expect(isProblemContentType(null)).toBe(false)
  })
})

describe('query retry policy', () => {
  it('retries only retryable problems, at most 3 times', () => {
    const retryable = parseProblem({ title: 'Busy', status: 503, retryable: true }, 503)
    expect(shouldRetry(0, retryable)).toBe(true)
    expect(shouldRetry(3, retryable)).toBe(false)
    expect(shouldRetry(0, parseProblem(CLAUDE_MD_EXAMPLE, 422))).toBe(false)
    expect(shouldRetry(0, new Error('boom'))).toBe(false)
  })
})
