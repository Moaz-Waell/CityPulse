import { getAccessToken } from '@/shared/auth/session'
import { isProblemContentType, parseProblem, ProblemError } from './problem'

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? '/api'

type Query = Record<string, string | number | boolean | null | undefined>

export interface HttpOptions extends Omit<RequestInit, 'body'> {
  /** Serialised as JSON. */
  body?: unknown
  query?: Query
  /** Override the API base (tests). */
  baseUrl?: string
}

export function buildUrl(path: string, query?: Query, baseUrl: string = API_BASE): string {
  const url = `${baseUrl.replace(/\/$/, '')}/${path.replace(/^\//, '')}`
  if (!query) return url
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null) params.append(k, String(v))
  const qs = params.toString()
  return qs ? `${url}?${qs}` : url
}

/**
 * fetch wrapper: base URL, JSON in/out, `Authorization: Bearer` from the session store,
 * and `application/problem+json` → ProblemError. Token refresh is added in P1-03.
 */
export async function http<T>(path: string, options: HttpOptions = {}): Promise<T> {
  const { body, query, baseUrl, headers: initHeaders, ...init } = options
  const headers = new Headers(initHeaders)
  headers.set('Accept', 'application/json, application/problem+json')
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  const token = getAccessToken()
  if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(buildUrl(path, query, baseUrl), {
      ...init,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    // Network failure (gateway unreachable): no HTTP status; safe to retry.
    throw new ProblemError({ type: 'about:blank', title: 'Network error', status: 0, retryable: true })
  }

  if (!response.ok) {
    const contentType = response.headers.get('Content-Type')
    let parsed: unknown = undefined
    if (isProblemContentType(contentType) || contentType?.includes('json')) {
      parsed = await response.json().catch(() => undefined)
    }
    throw parseProblem(parsed, response.status, response.statusText)
  }

  if (response.status === 204 || response.headers.get('Content-Length') === '0') return undefined as T
  return (await response.json()) as T
}
