import type { Role } from './session'

/** Roles that use the web console; CITIZEN and WORKER use the mobile app. */
export const CONSOLE_ROLES: readonly Role[] = ['DISPATCHER', 'MANAGER']

/** Who may open each console page (P1-03 R5). */
export const PAGE_ROLES = {
  '/dispatcher': ['DISPATCHER'],
  '/dispatcher/history': ['DISPATCHER', 'MANAGER'], // P4-04 R8: SOS history for both console roles
  '/civic': ['DISPATCHER', 'MANAGER'], // P3-04 R1: the civic map is for both console roles
  '/triage': ['MANAGER'],
  '/disputes': ['MANAGER'],
  '/analytics': ['MANAGER'],
  '/admin': ['MANAGER'],
  '/_kit': ['DISPATCHER', 'MANAGER'],
} as const satisfies Record<string, readonly Role[]>

export type ConsolePath = keyof typeof PAGE_ROLES

export const USE_MOBILE_APP_PATH = '/use-mobile-app'

/** Landing page after sign-in: DISPATCHER → /dispatcher, MANAGER → /civic, others → mobile app. */
export function homePathFor(role: Role): string {
  if (role === 'DISPATCHER') return '/dispatcher'
  if (role === 'MANAGER') return '/civic'
  return USE_MOBILE_APP_PATH
}

export function canOpen(role: Role, path: string): boolean {
  const allowed = (PAGE_ROLES as Record<string, readonly Role[]>)[path]
  return allowed !== undefined && allowed.includes(role)
}
