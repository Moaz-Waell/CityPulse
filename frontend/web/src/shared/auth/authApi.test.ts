import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { logout, restoreSession } from './authApi'
import { REFRESH_TOKEN_KEY, useSession } from './session'

const fetchMock = vi.fn<typeof fetch>()
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status < 400 ? 'application/json' : 'application/problem+json' },
  })

const ME = { id: 'u2', full_name: 'Dina Dispatcher', role: 'DISPATCHER', kyc_status: 'VERIFIED', address: null }

beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

/** What a reload looks like: only the refresh token survived in sessionStorage. */
function reloadedTab(refreshToken = 'ref-1') {
  window.sessionStorage.setItem(REFRESH_TOKEN_KEY, refreshToken)
  useSession.setState({ status: 'restoring', accessToken: null, user: null })
}

describe('restoreSession (reload keeps the session)', () => {
  it('refreshes, loads /me and becomes authenticated', async () => {
    reloadedTab()
    fetchMock
      .mockResolvedValueOnce(json({ access_token: 'a2', refresh_token: 'ref-2' }))
      .mockResolvedValueOnce(json(ME))
    await restoreSession()
    const state = useSession.getState()
    expect(state.status).toBe('authenticated')
    expect(state.user).toEqual({ id: 'u2', fullName: 'Dina Dispatcher', role: 'DISPATCHER', kycStatus: 'VERIFIED' })
    expect(state.accessToken).toBe('a2')
    expect(new Headers(fetchMock.mock.calls[1]![1]?.headers).get('Authorization')).toBe('Bearer a2')
  })

  it('sends one refresh when called twice at once (React StrictMode)', async () => {
    reloadedTab()
    fetchMock
      .mockResolvedValueOnce(json({ access_token: 'a2', refresh_token: 'ref-2' }))
      .mockResolvedValueOnce(json(ME))
    await Promise.all([restoreSession(), restoreSession()])
    expect(fetchMock.mock.calls.filter(([u]) => String(u).endsWith('/auth/refresh'))).toHaveLength(1)
  })

  it('ends anonymous when the refresh token is rejected', async () => {
    reloadedTab()
    fetchMock.mockResolvedValueOnce(json({ status: 401, code: 'TOKEN_REVOKED', title: 'x', type: 'x' }, 401))
    await restoreSession()
    expect(useSession.getState().status).toBe('anonymous')
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
  })

  it('does nothing without a stored session', async () => {
    await restoreSession()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('logout', () => {
  it('revokes the refresh token server-side and clears the session', async () => {
    useSession.getState().setSession({
      accessToken: 'a1',
      refreshToken: 'ref-9',
      user: { id: 'u2', fullName: 'Dina', role: 'DISPATCHER', kycStatus: 'VERIFIED' },
    })
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))
    await logout()
    const [url, init] = fetchMock.mock.calls[0]!
    expect(url).toBe('/api/identity/auth/logout')
    expect(init?.body).toBe('{"refresh_token":"ref-9"}')
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer a1')
    expect(useSession.getState().status).toBe('anonymous')
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
  })

  it('clears the session even when the server is unreachable', async () => {
    useSession.getState().setSession({
      accessToken: 'a1',
      refreshToken: 'ref-9',
      user: { id: 'u2', fullName: 'Dina', role: 'DISPATCHER', kycStatus: 'VERIFIED' },
    })
    fetchMock.mockRejectedValueOnce(new TypeError('offline'))
    await logout()
    expect(useSession.getState().user).toBeNull()
  })
})
