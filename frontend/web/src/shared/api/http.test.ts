import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { REFRESH_TOKEN_KEY, type SessionUser, useSession } from '@/shared/auth/session'
import { buildUrl, http } from './http'
import { ProblemError } from './problem'

const fetchMock = vi.fn<typeof fetch>()
const MANAGER: SessionUser = { id: 'u1', fullName: 'Mona Manager', role: 'MANAGER', kycStatus: 'VERIFIED' }

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

const json = (body: unknown, status = 200, type = 'application/json') =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': type } })

const problem = (status: number, code: string) =>
  json({ type: `https://citypulse.local/problems/${code}`, title: code, status, code }, status, 'application/problem+json')

const signIn = (accessToken = 'tok-123', refreshToken = 'ref-1') =>
  useSession.getState().setSession({ accessToken, refreshToken, user: MANAGER })

const authOf = (call: number) => new Headers(fetchMock.mock.calls[call]![1]?.headers).get('Authorization')
const urlOf = (call: number) => String(fetchMock.mock.calls[call]![0])

describe('http', () => {
  it('builds URLs under the API base with a query string', () => {
    expect(buildUrl('/civic/tickets', { status: 'SUBMITTED', page: 2, skip: undefined })).toBe(
      '/api/civic/tickets?status=SUBMITTED&page=2',
    )
  })

  it('sends JSON and the bearer token from the session store', async () => {
    signIn()
    fetchMock.mockResolvedValue(json({ ok: true }))
    const result = await http<{ ok: boolean }>('/civic/tickets', { method: 'POST', body: { a: 1 } })
    expect(result).toEqual({ ok: true })
    const [url, init] = fetchMock.mock.calls[0]!
    const headers = new Headers(init?.headers)
    expect(url).toBe('/api/civic/tickets')
    expect(headers.get('Authorization')).toBe('Bearer tok-123')
    expect(headers.get('Content-Type')).toBe('application/json')
    expect(init?.body).toBe('{"a":1}')
  })

  it('omits Authorization without a session', async () => {
    fetchMock.mockResolvedValue(json({}))
    await http('/civic/categories')
    expect(authOf(0)).toBeNull()
  })

  it('throws ProblemError for application/problem+json errors', async () => {
    fetchMock.mockResolvedValue(
      json({ type: 'https://citypulse.local/problems/crew-inactive', title: 'Crew inactive', status: 422, code: 'CREW_INACTIVE' }, 422, 'application/problem+json'),
    )
    await expect(http('/civic/tickets/x/assignments', { method: 'POST', body: {} })).rejects.toMatchObject({
      name: 'ProblemError',
      status: 422,
      code: 'CREW_INACTIVE',
    })
  })

  it('carries Retry-After (seconds) on the ProblemError (§18 wait rule)', async () => {
    signIn()
    const headers = { 'Content-Type': 'application/problem+json', 'Retry-After': '5' }
    const body = { type: 't', title: 'Unavailable', status: 503, code: 'SERVICE_UNAVAILABLE', retryable: true }
    fetchMock.mockResolvedValue(new Response(JSON.stringify(body), { status: 503, headers }))
    const error = await http('/emergency/active').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ProblemError)
    expect((error as ProblemError).retryAfterS).toBe(5)
  })

  it('ignores a missing or non-numeric Retry-After', async () => {
    signIn()
    fetchMock.mockResolvedValueOnce(problem(503, 'SERVICE_UNAVAILABLE'))
    expect(((await http('/x').catch((e: unknown) => e)) as ProblemError).retryAfterS).toBeUndefined()
    fetchMock.mockResolvedValueOnce(
      new Response('{}', { status: 503, headers: { 'Content-Type': 'application/problem+json', 'Retry-After': 'soon' } }),
    )
    expect(((await http('/x').catch((e: unknown) => e)) as ProblemError).retryAfterS).toBeUndefined()
  })

  it('maps network failures to a retryable ProblemError', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const err = await http('/civic/tickets').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ProblemError)
    expect((err as ProblemError).retryable).toBe(true)
  })

  it('returns undefined for 204', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    await expect(http('/x', { method: 'DELETE' })).resolves.toBeUndefined()
  })
})

describe('http: 401 → refresh once → retry (SAD Table 4.9)', () => {
  it('refreshes once with the stored refresh token and retries with the new access token', async () => {
    signIn('old-access', 'ref-1')
    fetchMock
      .mockResolvedValueOnce(problem(401, 'TOKEN_EXPIRED'))
      .mockResolvedValueOnce(json({ access_token: 'new-access', refresh_token: 'ref-2' }))
      .mockResolvedValueOnce(json({ id: 'u1' }))

    await expect(http('/identity/me')).resolves.toEqual({ id: 'u1' })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(urlOf(1)).toBe('/api/identity/auth/refresh')
    expect(fetchMock.mock.calls[1]![1]?.body).toBe('{"refresh_token":"ref-1"}')
    expect(authOf(2)).toBe('Bearer new-access')
    expect(useSession.getState().accessToken).toBe('new-access')
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_KEY)).toBe('ref-2')
    expect(useSession.getState().status).toBe('authenticated')
  })

  it('retries only once: a second 401 is thrown, not refreshed again', async () => {
    signIn()
    fetchMock
      .mockResolvedValueOnce(problem(401, 'TOKEN_INVALID'))
      .mockResolvedValueOnce(json({ access_token: 'a2', refresh_token: 'r2' }))
      .mockResolvedValueOnce(problem(401, 'TOKEN_INVALID'))
    await expect(http('/civic/tickets')).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('parallel 401s share one refresh request (no refresh-token reuse)', async () => {
    signIn('old', 'ref-1')
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/auth/refresh')) return json({ access_token: 'new', refresh_token: 'ref-2' })
      const auth = new Headers(init?.headers).get('Authorization')
      return auth === 'Bearer new' ? json({ ok: url }) : problem(401, 'TOKEN_EXPIRED')
    })
    await Promise.all([http('/civic/a'), http('/civic/b'), http('/emergency/c')])
    const refreshes = fetchMock.mock.calls.filter(([u]) => String(u).endsWith('/auth/refresh'))
    expect(refreshes).toHaveLength(1)
  })

  it('a rejected refresh clears the session (guards then show /login)', async () => {
    signIn()
    fetchMock.mockResolvedValueOnce(problem(401, 'TOKEN_EXPIRED')).mockResolvedValueOnce(problem(401, 'TOKEN_REVOKED'))
    await expect(http('/civic/tickets')).rejects.toMatchObject({ status: 401 })
    const state = useSession.getState()
    expect(state.status).toBe('anonymous')
    expect(state.user).toBeNull()
    expect(state.accessToken).toBeNull()
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
  })

  it('a 401 without any refresh token clears the session without calling refresh', async () => {
    useSession.setState({ status: 'authenticated', accessToken: 'a', user: MANAGER })
    fetchMock.mockResolvedValueOnce(problem(401, 'TOKEN_EXPIRED'))
    await expect(http('/civic/tickets')).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(useSession.getState().user).toBeNull()
  })

  it('never refreshes for public auth calls (login 401 reaches the form)', async () => {
    signIn()
    fetchMock.mockResolvedValueOnce(problem(401, 'INVALID_CREDENTIALS'))
    await expect(
      http('/identity/auth/login', { method: 'POST', body: { phone_number: 'x', password: 'y' }, auth: false }),
    ).rejects.toMatchObject({ code: 'INVALID_CREDENTIALS' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(authOf(0)).toBeNull()
    expect(useSession.getState().user).toEqual(MANAGER)
  })

  it('keeps the session when the gateway is unreachable during refresh', async () => {
    signIn()
    fetchMock.mockResolvedValueOnce(problem(401, 'TOKEN_EXPIRED')).mockRejectedValueOnce(new TypeError('offline'))
    await expect(http('/civic/tickets')).rejects.toMatchObject({ status: 401 })
    expect(useSession.getState().user).toEqual(MANAGER)
  })
})
