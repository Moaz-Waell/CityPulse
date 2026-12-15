import { toAsciiDigits } from '@/shared/lib/digits'

/** Phone as typed → what the API gets: ASCII digits, no spaces, dashes, brackets or direction marks. */
export function normalisePhone(value: string): string {
  return toAsciiDigits(value).replace(/[\s\-().‎‏‪-‮]/g, '')
}

/** `01xxxxxxxxx` or `+201xxxxxxxxx` (the identity rule, StaffCreateRequest.phone_number). */
export const PHONE_PATTERN = /^(?:\+201|01)\d{9}$/
