import { http } from '@/shared/api/http'
import type { components } from '@/shared/api/generated/openapi-identity'
import { refreshTokens } from './refresh'
import { getRefreshToken, type SessionUser, useSession } from './session'

type Me = components['schemas']['MeResponse']
type UserSummary = components['schemas']['UserSummary']

/** API `user` / `GET /me` body → the session's user. */
export function toSessionUser(user: UserSummary | Me): SessionUser {
  return { id: user.id, fullName: user.full_name, role: user.role, kycStatus: user.kyc_status }
}

let restoring: Promise<void> | null = null

/**
 * After a reload only the refresh token (sessionStorage) is left: get a new access token, then
 * the profile (`GET /me`; the refresh response has no user). Single-flight, so React StrictMode
 * running the effect twice still sends one refresh.
 */
export function restoreSession(): Promise<void> {
  if (useSession.getState().status !== 'restoring') return Promise.resolve()
  restoring ??= doRestore().finally(() => {
    restoring = null
  })
  return restoring
}

async function doRestore(): Promise<void> {
  const result = await refreshTokens()
  if (result !== 'refreshed') {
    useSession.getState().clear()
    return
  }
  try {
    useSession.getState().setUser(toSessionUser(await http<Me>('/identity/me')))
  } catch {
    useSession.getState().clear()
  }
}

/** POST /auth/logout (revokes the refresh token server-side), then clear the local session. */
export async function logout(): Promise<void> {
  const refreshToken = getRefreshToken()
  try {
    if (refreshToken) await http<void>('/identity/auth/logout', { method: 'POST', body: { refresh_token: refreshToken } })
  } catch {
    // Already signed out server-side or offline: the local session is cleared either way.
  } finally {
    useSession.getState().clear()
  }
}
