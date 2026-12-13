/** Client checks that mirror architecture §21.1; the server stays authoritative. Return an i18n key or null. */

/** `code` of departments and categories: set on create, never changed. */
export const CODE_PATTERN = /^[A-Z][A-Z0-9_]{1,39}$/
export const NAME_MAX = 80
export const SLA_MIN = 1
export const SLA_MAX = 720
export const SORT_MIN = 0
export const SORT_MAX = 32_767

const WHOLE = /^\d+$/

export function validateCode(code: string): string | null {
  const value = code.trim()
  if (!value) return 'admin.common.errors.required'
  return CODE_PATTERN.test(value) ? null : 'admin.common.errors.codeFormat'
}

export function validateName(name: string): string | null {
  const value = name.trim()
  if (!value) return 'admin.common.errors.required'
  return value.length > NAME_MAX ? 'admin.common.errors.nameLength' : null
}

function wholeIn(value: string, min: number, max: number): boolean {
  if (!WHOLE.test(value)) return false
  const n = Number(value)
  return n >= min && n <= max
}

export function validateSlaHours(value: string): string | null {
  const v = value.trim()
  if (!v) return 'admin.common.errors.required'
  return wholeIn(v, SLA_MIN, SLA_MAX) ? null : 'admin.categories.errors.slaRange'
}

/** Optional: empty = the server picks the largest + 1. */
export function validateSortOrder(value: string): string | null {
  const v = value.trim()
  if (!v) return null
  return wholeIn(v, SORT_MIN, SORT_MAX) ? null : 'admin.categories.errors.sortRange'
}
