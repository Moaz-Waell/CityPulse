import { create } from 'zustand'

/** JWT roles (CLAUDE.md §5). The web console serves DISPATCHER and MANAGER. */
export type Role = 'CITIZEN' | 'DISPATCHER' | 'WORKER' | 'MANAGER'
export type KycStatus = 'UNVERIFIED' | 'PENDING' | 'VERIFIED' | 'REJECTED'

export interface SessionUser {
  /** JWT `sub`. */
  id: string
  fullName: string
  role: Role
  kycStatus: KycStatus
}

/**
 * `restoring`: a refresh token survived a reload; the app is exchanging it for a new access
 * token (guards wait instead of redirecting). `anonymous`: no session. `authenticated`: signed in.
 */
export type SessionStatus = 'restoring' | 'authenticated' | 'anonymous'

/**
 * Where the refresh token lives (P1-03 R5): `sessionStorage`, so a reload keeps the session but
 * closing the tab ends it. The access token stays in memory only. Neither is ever logged.
 */
export const REFRESH_TOKEN_KEY = 'citypulse.refresh_token'

function storage(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.sessionStorage
  } catch {
    return null // storage disabled by the browser
  }
}

export function getRefreshToken(): string | null {
  return storage()?.getItem(REFRESH_TOKEN_KEY) ?? null
}

function writeRefreshToken(token: string | null): void {
  const s = storage()
  if (!s) return
  if (token) s.setItem(REFRESH_TOKEN_KEY, token)
  else s.removeItem(REFRESH_TOKEN_KEY)
}

interface SessionState {
  status: SessionStatus
  accessToken: string | null
  user: SessionUser | null
  /** After login: both tokens + the user. */
  setSession: (session: { accessToken: string; refreshToken: string; user: SessionUser }) => void
  /** After a refresh: new tokens, same user (status unchanged while restoring). */
  setTokens: (accessToken: string, refreshToken: string) => void
  /** After GET /me while restoring. */
  setUser: (user: SessionUser) => void
  clear: () => void
}

export const useSession = create<SessionState>()((set) => ({
  status: getRefreshToken() ? 'restoring' : 'anonymous',
  accessToken: null,
  user: null,
  setSession: ({ accessToken, refreshToken, user }) => {
    writeRefreshToken(refreshToken)
    set({ status: 'authenticated', accessToken, user })
  },
  setTokens: (accessToken, refreshToken) => {
    writeRefreshToken(refreshToken)
    set({ accessToken })
  },
  setUser: (user) => set({ status: 'authenticated', user }),
  clear: () => {
    writeRefreshToken(null)
    set({ status: 'anonymous', accessToken: null, user: null })
  },
}))

export const getAccessToken = (): string | null => useSession.getState().accessToken

export function hasRole(user: SessionUser | null, allowed: readonly Role[]): boolean {
  return user !== null && allowed.includes(user.role)
}
