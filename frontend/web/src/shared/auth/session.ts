import { create } from 'zustand'

/** JWT roles (CLAUDE.md §5). The web console serves DISPATCHER and MANAGER. */
export type Role = 'CITIZEN' | 'DISPATCHER' | 'WORKER' | 'MANAGER'
export type KycStatus = 'UNVERIFIED' | 'PENDING' | 'VERIFIED' | 'REJECTED'

export interface SessionUser {
  /** JWT `sub`. */
  id: string
  role: Role
  kycStatus: KycStatus
}

interface SessionState {
  accessToken: string | null
  user: SessionUser | null
  setSession: (accessToken: string, user: SessionUser) => void
  clear: () => void
}

/**
 * Session store skeleton. Tokens live in memory only (never localStorage, never logged).
 * Real sign-in, refresh rotation and JWT parsing come with task P1-03.
 */
export const useSession = create<SessionState>()((set) => ({
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ accessToken, user }),
  clear: () => set({ accessToken: null, user: null }),
}))

export const getAccessToken = (): string | null => useSession.getState().accessToken

export function hasRole(user: SessionUser | null, allowed: readonly Role[]): boolean {
  return user !== null && allowed.includes(user.role)
}
