/** Client checks mirroring architecture §21.1 (name 1–80). Return an i18n key or null. */
export const NAME_MAX = 80

export function validateName(name: string): string | null {
  const value = name.trim()
  if (!value) return 'admin.common.errors.required'
  return value.length > NAME_MAX ? 'admin.common.errors.nameLength' : null
}

export function validateRequired(value: number | null): string | null {
  return value === null ? 'admin.common.errors.required' : null
}
