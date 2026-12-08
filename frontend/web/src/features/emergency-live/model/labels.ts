/** i18n keys by code (architecture §19.2: client labels are l10n strings keyed by code). */
export const subTypeKey = (subType: string | null | undefined): string => `sos.subType.${subType ?? 'NONE'}`

const CALL_STATUS_KEYS: Record<string, string> = {
  QUEUED: 'call.status.QUEUED',
  RINGING: 'call.status.RINGING',
  IN_PROGRESS: 'call.status.IN_PROGRESS',
  COMPLETED: 'call.status.COMPLETED',
  NO_ANSWER: 'call.status.NO_ANSWER',
  FAILED: 'call.status.FAILED',
}

export const callStatusKey = (status: string): string => CALL_STATUS_KEYS[status] ?? 'call.status.UNKNOWN'

/** Elapsed seconds since an ISO time (never negative). */
export function secondsSince(iso: string, now: number): number {
  return Math.max(0, Math.floor((now - Date.parse(iso)) / 1000))
}

/** mm:ss (or h:mm:ss) for a number of seconds. */
export function clock(totalS: number): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  const h = Math.floor(totalS / 3600)
  const m = Math.floor((totalS % 3600) / 60)
  const s = totalS % 60
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`
}
