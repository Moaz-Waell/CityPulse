import { toAsciiDigits } from '@/shared/lib/digits'
import { normalisePhone, PHONE_PATTERN } from './digits'

/** Client checks; the server stays authoritative. Return an i18n key or null. */
export function validatePhone(phone: string): string | null {
  return PHONE_PATTERN.test(normalisePhone(phone)) ? null : 'setPassword.errors.phoneFormat'
}

export const normaliseCode = (code: string) => toAsciiDigits(code).replace(/\s/g, '')

export function validateCode(code: string): string | null {
  return /^\d{6}$/.test(normaliseCode(code)) ? null : 'setPassword.errors.codeFormat'
}

/** PasswordResetRequest.new_password: 8–128 characters with at least one letter and one digit. */
export function validatePassword(password: string): string | null {
  const ok = password.length >= 8 && password.length <= 128 && /\p{L}/u.test(password) && /\d/.test(password)
  return ok ? null : 'setPassword.errors.passwordPolicy'
}

export function validateConfirm(password: string, confirm: string): string | null {
  return password === confirm ? null : 'setPassword.errors.mismatch'
}
