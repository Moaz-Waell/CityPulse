import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { buildUrl, http } from './http'
import { ProblemError } from './problem'

const fetchMock = vi.fn<typeof fetch>()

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

describe('http', () => {
  it('builds URLs under the API base with a query string', () => {
    expect(buildUrl('/civic/tickets', { status: 'SUBMITTED', page: 2, skip: undefined })).toBe(
      '/api/civic/tickets?status=SUBMITTED&page=2',
    )
  })

  it('sends JSON and the bearer token from the session store', async () => {
    useSession.getState().setSession('tok-123', { id: 'u1', role: 'MANAGER', kycStatus: 'VERIFIED' })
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
    expect(new Headers(fetchMock.mock.calls[0]![1]?.headers).has('Authorization')).toBe(false)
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
