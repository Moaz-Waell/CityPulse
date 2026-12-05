/**
 * Console logger that never prints secrets or PII (CLAUDE.md §1.5):
 * JWTs, bearer tokens, OTP codes, phone numbers, presigned URL signatures, SDP/ICE payloads.
 */
type Level = 'debug' | 'info' | 'warn' | 'error'

const SENSITIVE_KEYS = /^(token|access_?token|refresh_?token|authorization|password|otp|code_?otp|phone|phone_?number|reporter_?phone|national_?id|sdp|candidate|ice)$/i
const JWT = /\beyJ[\w-]+\.[\w-]+\.[\w-]+/g
const BEARER = /\bBearer\s+[\w.~+/-]+=*/gi
const PHONE = /\+\d[\d\s]{7,14}\d|\b01[0125]\d{8}\b/g
const SIGNED_QUERY = /([?&](?:X-Amz-[\w-]+|Signature|signature|token)=)[^&\s"]+/g

export const REDACTED = '[redacted]'

export function redactString(value: string): string {
  return value
    .replace(JWT, REDACTED)
    .replace(BEARER, `Bearer ${REDACTED}`)
    .replace(SIGNED_QUERY, `$1${REDACTED}`)
    .replace(PHONE, REDACTED)
}

export function redact(value: unknown, depth = 0): unknown {
  if (depth > 6) return REDACTED
  if (typeof value === 'string') return redactString(value)
  if (Array.isArray(value)) return value.map((v) => redact(v, depth + 1))
  if (value instanceof Error) return { name: value.name, message: redactString(value.message) }
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {}
    for (const [k, v] of Object.entries(value)) {
      out[k] = SENSITIVE_KEYS.test(k) ? REDACTED : redact(v, depth + 1)
    }
    return out
  }
  return value
}

const enabled: Record<Level, boolean> = {
  debug: import.meta.env.DEV,
  info: true,
  warn: true,
  error: true,
}

function emit(level: Level, message: string, context?: Record<string, unknown>): void {
  if (!enabled[level]) return
  const args: unknown[] = [`[citypulse] ${redactString(message)}`]
  if (context) args.push(redact(context))
  console[level](...args)
}

export const logger = {
  debug: (message: string, context?: Record<string, unknown>) => emit('debug', message, context),
  info: (message: string, context?: Record<string, unknown>) => emit('info', message, context),
  warn: (message: string, context?: Record<string, unknown>) => emit('warn', message, context),
  error: (message: string, context?: Record<string, unknown>) => emit('error', message, context),
}
