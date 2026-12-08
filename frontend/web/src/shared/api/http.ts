import { refreshTokens } from '@/shared/auth/refresh'
import { getAccessToken, getRefreshToken, useSession } from '@/shared/auth/session'
import { API_BASE, apiUrl } from './base'
import { isProblemContentType, parseProblem, parseRetryAfter, ProblemError } from './problem'

export { API_BASE }

type Query = Record<string, string | number | boolean | null | undefined>

export interface HttpOptions extends Omit<RequestInit, 'body'> {
  /** Serialised as JSON. */
  body?: unknown
  query?: Query
  /** Override the API base (tests). */
  baseUrl?: string
  /**
   * `true` (default): send `Authorization: Bearer`, and on 401 refresh once and retry.
   * `false` for the public auth calls (login), whose 401 must reach the form unchanged.
   */
  auth?: boolean
}

export function buildUrl(path: string, query?: Query, baseUrl: string = API_BASE): string {
  const url = apiUrl(path, baseUrl)
  if (!query) return url
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null) params.append(k, String(v))
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

async function send(url: string, init: RequestInit, headers: Headers, auth: boolean): Promise<Response> {
  const token = auth ? getAccessToken() : null
  const sent = new Headers(headers)
  if (token && !sent.has('Authorization')) sent.set('Authorization', `Bearer ${token}`)
  try {
    return await fetch(url, { ...init, headers: sent })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    // Network failure (gateway unreachable): no HTTP status; safe to retry.
    throw new ProblemError({ type: 'about:blank', title: 'Network error', status: 0, retryable: true })
  }
}

/**
 * fetch wrapper: base URL, JSON in/out, `Authorization: Bearer` from the session store,
 * `application/problem+json` → ProblemError.
 *
 * Auth (SAD Table 4.9): on 401, refresh the tokens **once** (shared single-flight request) and
 * retry; if the refresh is rejected the session is cleared and the route guards show /login.
 */
export async function http<T>(path: string, options: HttpOptions = {}): Promise<T> {
  const { body, query, baseUrl, auth = true, headers: initHeaders, ...rest } = options
  const headers = new Headers(initHeaders)
  headers.set('Accept', 'application/json, application/problem+json')
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  const url = buildUrl(path, query, baseUrl)
  const init: RequestInit = { ...rest, body: body === undefined ? undefined : JSON.stringify(body) }

  let response = await send(url, init, headers, auth)
  if (response.status === 401 && auth && !headers.has('Authorization')) {
    const result = getRefreshToken() ? await refreshTokens() : 'rejected'
    if (result === 'refreshed') response = await send(url, init, headers, auth)
    else if (result === 'rejected') useSession.getState().clear()
  }

  if (!response.ok) {
    const contentType = response.headers.get('Content-Type')
    let parsed: unknown = undefined
    if (isProblemContentType(contentType) || contentType?.includes('json')) {
      parsed = await response.json().catch(() => undefined)
    }
    throw parseProblem(parsed, response.status, response.statusText, parseRetryAfter(response.headers.get('Retry-After')))
  }

  if (response.status === 204 || response.headers.get('Content-Length') === '0') return undefined as T
  return (await response.json()) as T
}
