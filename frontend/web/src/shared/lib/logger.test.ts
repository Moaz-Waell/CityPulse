import { afterEach, describe, expect, it, vi } from 'vitest'
import { distanceMeters, CAIRO } from './geo'
import { formatElapsed } from './format'
import { logger, REDACTED, redact, redactString } from './logger'

afterEach(() => vi.restoreAllMocks())

const JWT = 'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ1MSJ9.c2lnbmF0dXJl'

describe('logger redaction', () => {
  it('never prints JWTs, bearer tokens, phones or presigned signatures', () => {
    expect(redactString(`token ${JWT}`)).toBe(`token ${REDACTED}`)
    expect(redactString('Authorization: Bearer abc.def')).toBe(`Authorization: Bearer ${REDACTED}`)
    expect(redactString('call +201001234567 now')).toBe(`call ${REDACTED} now`)
    expect(redactString('https://minio/x.jpg?X-Amz-Signature=deadbeef&a=1')).toBe(
      `https://minio/x.jpg?X-Amz-Signature=${REDACTED}&a=1`,
    )
  })

  it('keeps timestamps and ids readable', () => {
    expect(redactString('at 2026-12-03T10:00:00Z id 7b1c2e94')).toBe('at 2026-12-03T10:00:00Z id 7b1c2e94')
  })

  it('redacts sensitive keys in context objects, recursively', () => {
    expect(redact({ token: 'x', nested: { phone_number: '01001234567', sdp: 'v=0', ok: 1 } })).toEqual({
      token: REDACTED,
      nested: { phone_number: REDACTED, sdp: REDACTED, ok: 1 },
    })
  })

  it('writes redacted output to the console', () => {
    const spy = vi.spyOn(console, 'warn').mockImplementation(() => {})
    logger.warn(`auth failed for ${JWT}`, { access_token: JWT })
    const printed = JSON.stringify(spy.mock.calls)
    expect(printed).not.toContain(JWT)
  })
})

describe('format & geo helpers', () => {
  it('formats elapsed timers', () => {
    const now = new Date('2026-12-03T10:01:05Z')
    expect(formatElapsed('2026-12-03T10:00:00Z', now)).toBe('1:05')
    expect(formatElapsed('2026-12-03T08:59:00Z', now)).toBe('1:02:05')
  })

  it('measures distance in metres', () => {
    expect(distanceMeters(CAIRO, CAIRO)).toBe(0)
    expect(distanceMeters(CAIRO, { lat: 30.0444, lng: 31.2362 })).toBeCloseTo(48.1, 0)
  })
})
