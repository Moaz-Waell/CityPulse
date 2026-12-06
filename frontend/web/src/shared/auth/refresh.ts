import { apiUrl } from '@/shared/api/base'
import type { components } from '@/shared/api/generated/openapi-identity'
import { getRefreshToken, useSession } from './session'

type TokenPair = components['schemas']['TokenPairResponse']

/** Result of one refresh attempt. `network`: gateway unreachable, the session is kept. */
export type RefreshResult = 'refreshed' | 'rejected' | 'network'

let inflight: Promise<RefreshResult> | null = null

/**
 * Exchanges the stored refresh token for a new pair (POST /api/identity/auth/refresh).
 *
 * Single-flight: concurrent callers (parallel 401s, React StrictMode's double effect) share one
 * request. Two refreshes with the same token would present a revoked token the second time, and
 * the server then revokes every session of the user (TOKEN_REVOKED, D6-2).
 * A rejected refresh (401/403) clears the session; the route guards then show /login.
 */
export function refreshTokens(): Promise<RefreshResult> {
  inflight ??= doRefresh().finally(() => {
    inflight = null
  })
  return inflight
}

async function doRefresh(): Promise<RefreshResult> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    useSession.getState().clear()
    return 'rejected'
  }
  let response: Response
  try {
    response = await fetch(apiUrl('/identity/auth/refresh'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json, application/problem+json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
  } catch {
    return 'network'
  }
  if (!response.ok) {
    if (response.status >= 500) return 'network'
    useSession.getState().clear()
    return 'rejected'
  }
  const pair = (await response.json()) as TokenPair
  useSession.getState().setTokens(pair.access_token, pair.refresh_token)
  return 'refreshed'
}
