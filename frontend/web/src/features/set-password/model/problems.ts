import { isProblemError } from '@/shared/api/problem'

/** A message: an i18n key, or the server's plain-language text. */
export type Message = { key: string } | { text: string }

export type ResetField = 'phone_number' | 'code' | 'new_password'

/** What a failed step means for the page (R5). */
export type ResetProblem =
  /** Show under a field. */
  | { kind: 'field'; field: ResetField; message: Message }
  /** The code is dead (410 expired, 429 too many wrong codes): back to step 1 with this message. */
  | { kind: 'restart'; message: Message }
  /** 429 OTP_LIMIT / 503: the §18 wait with a countdown, then try again. */
  | { kind: 'wait'; message: Message }
  | { kind: 'notice'; message: Message }

interface FieldError {
  field?: unknown
  message?: unknown
}

const FIELDS: readonly ResetField[] = ['phone_number', 'code', 'new_password']

/**
 * Maps a problem of `POST /otp/request` (`step: 'request'`) or `POST /auth/password-reset`
 * (`step: 'reset'`). `429 OTP_ATTEMPTS_EXCEEDED` restarts instead of waiting: a countdown and
 * the same code can never succeed (approved deviation from R5, report §6).
 */
export function describeResetProblem(error: unknown, step: 'request' | 'reset'): ResetProblem {
  if (!isProblemError(error)) return { kind: 'notice', message: { key: 'setPassword.errors.generic' } }
  if (error.status === 0) return { kind: 'notice', message: { key: 'setPassword.errors.network' } }
  if (step === 'reset' && (error.status === 410 || error.code === 'OTP_EXPIRED')) {
    return { kind: 'restart', message: { key: 'setPassword.errors.expired' } }
  }
  if (step === 'reset' && error.code === 'OTP_ATTEMPTS_EXCEEDED') {
    return { kind: 'restart', message: { key: 'setPassword.errors.attempts' } }
  }
  if (error.status === 429) return { kind: 'wait', message: { key: 'setPassword.errors.limit' } }
  if (error.status === 503) return { kind: 'wait', message: { key: 'setPassword.errors.unavailable' } }
  // Neutral server text ("wrong, already used, or not sent for this request"): never says whether the number exists.
  if (error.code === 'OTP_INVALID')
    return {
      kind: 'field',
      field: 'code',
      message: { text: error.detail ?? error.title },
    }

  const list = Array.isArray(error.extras.errors) ? (error.extras.errors as FieldError[]) : []
  for (const item of list) {
    const field = typeof item.field === 'string' ? item.field : ''
    if ((FIELDS as readonly string[]).includes(field)) {
      const text = typeof item.message === 'string' ? item.message : (error.detail ?? error.title)
      return { kind: 'field', field: field as ResetField, message: { text } }
    }
  }
  return { kind: 'notice', message: { text: error.detail ?? error.title } }
}
