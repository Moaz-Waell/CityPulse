import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { describeResetProblem } from './problems'
import { normaliseCode, validateCode, validateConfirm, validatePassword, validatePhone } from './validators'

const problem = (status: number, code: string, extras: Record<string, unknown> = {}) =>
  new ProblemError({
    type: 't',
    title: code,
    status,
    code,
    retryable: status === 503,
    ...extras,
  })

describe('set-password validators', () => {
  it('accepts Arabic-Indic digits in the phone and the code', () => {
    expect(validatePhone('٠١٠٠٠٠٠٠١٩٩')).toBeNull()
    expect(validatePhone('12345')).toBe('setPassword.errors.phoneFormat')
    expect(normaliseCode('١٢٣ ٤٥٦')).toBe('123456')
    expect(validateCode('۱۲۳۴۵۶')).toBeNull()
    expect(validateCode('12345')).toBe('setPassword.errors.codeFormat')
  })
  it('password policy: 8–128, a letter and a digit; confirm must match', () => {
    expect(validatePassword('short1')).toBe('setPassword.errors.passwordPolicy')
    expect(validatePassword('allletters')).toBe('setPassword.errors.passwordPolicy')
    expect(validatePassword('12345678')).toBe('setPassword.errors.passwordPolicy')
    expect(validatePassword('roads2026')).toBeNull()
    expect(validateConfirm('roads2026', 'roads2027')).toBe('setPassword.errors.mismatch')
  })
})

describe('describeResetProblem (R5)', () => {
  it('410 and 429 OTP_ATTEMPTS_EXCEEDED restart at step 1', () => {
    expect(describeResetProblem(problem(410, 'OTP_EXPIRED'), 'reset')).toEqual({
      kind: 'restart',
      message: { key: 'setPassword.errors.expired' },
    })
    expect(describeResetProblem(problem(429, 'OTP_ATTEMPTS_EXCEEDED'), 'reset').kind).toBe('restart')
  })
  it('429 OTP_LIMIT and 503 wait', () => {
    expect(describeResetProblem(problem(429, 'OTP_LIMIT'), 'request').kind).toBe('wait')
    expect(describeResetProblem(problem(503, 'SERVICE_UNAVAILABLE'), 'reset').kind).toBe('wait')
  })
  it('OTP_INVALID → under the code; weak password → under new_password with the server text', () => {
    const invalid = describeResetProblem(problem(422, 'OTP_INVALID', { detail: 'The code is wrong.' }), 'reset')
    expect(invalid).toEqual({
      kind: 'field',
      field: 'code',
      message: { text: 'The code is wrong.' },
    })
    const weak = describeResetProblem(
      problem(422, 'VALIDATION_FAILED', {
        errors: [
          {
            field: 'new_password',
            code: 'weak_password',
            message: 'Password needs a digit.',
          },
        ],
      }),
      'reset',
    )
    expect(weak).toEqual({
      kind: 'field',
      field: 'new_password',
      message: { text: 'Password needs a digit.' },
    })
  })
})
