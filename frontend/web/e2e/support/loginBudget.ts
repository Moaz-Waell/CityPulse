import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { AUTH_DIR, runId } from './env.ts'

/**
 * Every sign-in of the suite (API or UI) takes a slot here first. The gateway allows 10 logins a
 * minute per IP with a burst of 5; the suite stays below both: at most 4 at once, 6 within 30 s and
 * 9 within 60 s (nginx forgives one login every 6 s, so 4 + 4 within 12 s would already be refused). The ledger is a file because consecutive runs and restarted workers share the same IP.
 */
const LIMITS = [
  { max: 4, windowMs: 10_000 },
  { max: 6, windowMs: 30_000 },
  { max: 9, windowMs: 60_000 },
]
const FILE = join(AUTH_DIR, 'logins.json')

export interface LoginEntry {
  at: number
  run: string
  kind: string
}

export function loginLedger(): LoginEntry[] {
  try {
    return JSON.parse(readFileSync(FILE, 'utf8')) as LoginEntry[]
  } catch {
    return []
  }
}

/** Milliseconds until one more login fits every window. */
function waitMs(times: readonly number[], now: number): number {
  return Math.max(
    0,
    ...LIMITS.map(({ max, windowMs }) => {
      const recent = times.filter((at) => now - at < windowMs)
      return recent.length < max ? 0 : recent[recent.length - max]! + windowMs - now
    }),
  )
}

/** Waits until a login is allowed, records it, and returns. Call right before the request. */
export async function takeLoginSlot(kind: string): Promise<void> {
  for (;;) {
    const ledger = loginLedger()
    const wait = waitMs(
      ledger.map((e) => e.at),
      Date.now(),
    )
    if (wait === 0) {
      mkdirSync(AUTH_DIR, { recursive: true })
      const kept = ledger.filter((e) => Date.now() - e.at < 3_600_000)
      writeFileSync(FILE, JSON.stringify([...kept, { at: Date.now(), run: runId(), kind }]))
      return
    }
    await sleep(wait + 50)
  }
}

/** The largest number of entries inside any window of `windowMs`. */
export function peak(times: readonly number[], windowMs: number): number {
  return Math.max(0, ...times.map((from) => times.filter((at) => at >= from && at - from < windowMs).length))
}
