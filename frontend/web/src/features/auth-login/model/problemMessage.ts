import { isProblemError } from '@/shared/api/problem'

/** Problem `code` (SAD Table 4.3 / 4.10) → plain-language i18n key for the login form. */
const LOGIN_MESSAGES: Readonly<Record<string, string>> = {
  INVALID_CREDENTIALS: 'auth.errors.invalidCredentials',
  ACCOUNT_DISABLED: 'auth.errors.accountDisabled',
  VALIDATION_FAILED: 'auth.errors.validation',
  RATE_LIMITED: 'auth.errors.rateLimited',
}

export function loginErrorKey(error: unknown): string {
  if (!isProblemError(error)) return 'auth.errors.generic'
  if (error.code && LOGIN_MESSAGES[error.code]) return LOGIN_MESSAGES[error.code]!
  if (error.status === 0) return 'auth.errors.network'
  if (error.status === 429) return 'auth.errors.rateLimited'
  return 'auth.errors.generic'
}
