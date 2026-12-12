/**
 * Arabic-Indic (U+0660–0669) and Persian (U+06F0–06F9) digits → ASCII (CLAUDE.md §7.2, P1-06:
 * the server accepts ASCII digits only). Copied per feature: features never import each other.
 */
export function toAsciiDigits(value: string): string {
  return value.replace(/[٠-٩۰-۹]/g, (d) => {
    const code = d.charCodeAt(0)
    return String(code - (code >= 0x06f0 ? 0x06f0 : 0x0660))
  })
}

/** Phone as typed → what the API gets: ASCII digits, no spaces, dashes, brackets or direction marks. */
export function normalisePhone(value: string): string {
  return toAsciiDigits(value).replace(/[\s\-().‎‏‪-‮]/g, '')
}

/** `01xxxxxxxxx` or `+201xxxxxxxxx` (the identity rule, StaffCreateRequest.phone_number). */
export const PHONE_PATTERN = /^(?:\+201|01)\d{9}$/
