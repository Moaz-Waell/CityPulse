import { normalisePhone, PHONE_PATTERN } from './digits'

/** Client checks mirroring StaffCreateRequest (full_name 2–100 after trim). i18n key or null. */
export function validateFullName(name: string): string | null {
  const v = name.trim()
  if (!v) return 'admin.common.errors.required'
  return v.length < 2 || v.length > 100 ? 'admin.staff.errors.nameLength' : null
}

export function validatePhone(phone: string): string | null {
  const v = normalisePhone(phone)
  if (!v) return 'admin.common.errors.required'
  return PHONE_PATTERN.test(v) ? null : 'admin.staff.errors.phoneFormat'
}
