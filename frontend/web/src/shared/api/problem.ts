/**
 * RFC 9457 problem details (CLAUDE.md §5, SAD Tables 4.10–4.11).
 * Every non-2xx response from the gateway and services is `application/problem+json`.
 */
export interface ProblemBody {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  code?: string
  trace_id?: string
  retryable?: boolean
  [extension: string]: unknown
}

const KNOWN = new Set(['type', 'title', 'status', 'detail', 'instance', 'code', 'trace_id', 'retryable'])

export const PROBLEM_CONTENT_TYPE = 'application/problem+json'

export class ProblemError extends Error {
  readonly type: string
  readonly title: string
  readonly status: number
  readonly detail: string | undefined
  readonly instance: string | undefined
  /** Machine-readable code from SAD Tables 4.10–4.11, e.g. `OUTSIDE_GEOFENCE`. */
  readonly code: string | undefined
  readonly traceId: string | undefined
  /** Offer "Try again" (and let TanStack Query retry) only when true. */
  readonly retryable: boolean
  /** Extension members, e.g. `distance_m` for OUTSIDE_GEOFENCE. */
  readonly extras: Readonly<Record<string, unknown>>
  /** `Retry-After` in seconds (429/503) when the response sent a numeric one (CLAUDE.md §7.1, §18). */
  readonly retryAfterS: number | undefined

  constructor(body: ProblemBody, retryAfterS?: number) {
    super(body.detail ?? body.title)
    this.name = 'ProblemError'
    this.type = body.type
    this.title = body.title
    this.status = body.status
    this.detail = body.detail
    this.instance = body.instance
    this.code = body.code
    this.traceId = body.trace_id
    this.retryable = body.retryable === true
    const extras: Record<string, unknown> = {}
    for (const [k, v] of Object.entries(body)) if (!KNOWN.has(k)) extras[k] = v
    this.extras = extras
    this.retryAfterS = retryAfterS
  }
}

export function isProblemError(error: unknown): error is ProblemError {
  return error instanceof ProblemError
}

const str = (v: unknown): string | undefined => (typeof v === 'string' ? v : undefined)

/**
 * Builds a ProblemError from any parsed JSON body. Missing members fall back to the HTTP status
 * (RFC 9457 §4.2.1: `type` defaults to "about:blank").
 */
export function parseProblem(
  body: unknown,
  httpStatus: number,
  statusText = '',
  retryAfterS?: number,
): ProblemError {
  const obj = body && typeof body === 'object' && !Array.isArray(body) ? (body as Record<string, unknown>) : {}
  const status = typeof obj.status === 'number' ? obj.status : httpStatus
  return new ProblemError({
    ...obj,
    type: str(obj.type) ?? 'about:blank',
    title: str(obj.title) ?? (statusText || `HTTP ${status}`),
    status,
    detail: str(obj.detail),
    instance: str(obj.instance),
    code: str(obj.code),
    trace_id: str(obj.trace_id),
    retryable: obj.retryable === true,
  }, retryAfterS)
}

/** `Retry-After` as delay-seconds (the form our services send); an HTTP date or junk → undefined. */
export function parseRetryAfter(value: string | null | undefined): number | undefined {
  const trimmed = value?.trim()
  if (!trimmed || !/^\d+$/.test(trimmed)) return undefined
  return Number(trimmed)
}

export function isProblemContentType(contentType: string | null): boolean {
  return contentType?.toLowerCase().includes(PROBLEM_CONTENT_TYPE) ?? false
}
