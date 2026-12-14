import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { account, AUTH_DIR, BASE_URL, type ConsoleUser, PASSWORD, type Who } from './env.ts'
import { takeLoginSlot } from './loginBudget.ts'

/**
 * Refresh tokens are single-use: presenting one twice revokes every session of the user (D6-2).
 * - The API client and the browser never share a login: `<who>.api.json` and `<who>.browser.json`
 *   are two separate chains.
 * - A browser token is *claimed*: its file is deleted before the page gets it and written again
 *   with the rotated token in the fixture teardown. If a worker dies in between, the file is
 *   missing and the next test signs in again instead of presenting the old token.
 */
export interface TokenPair {
  access_token: string
  refresh_token: string
  expires_in: number
}

/** One login through the gateway, paced to its limit. Errors carry status and code only. */
export async function login(who: Who, kind: string): Promise<TokenPair> {
  for (let attempt = 0; attempt < 3; attempt++) {
    await takeLoginSlot(`${kind}:${who}`)
    const response = await fetch(`${BASE_URL}/api/identity/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone_number: account(who).phone_number, password: PASSWORD }),
    })
    const body = (await response.json().catch(() => ({}))) as TokenPair & { code?: string }
    if (response.ok) return body
    // Another program on this laptop used the budget: wait as told, then take a new slot.
    if (response.status !== 429) throw new Error(`login as ${who} -> ${response.status} ${body.code ?? ''}`)
    await sleep(Number(response.headers.get('Retry-After') ?? 6) * 1000)
  }
  throw new Error(`login as ${who} -> still 429 after three paced attempts`)
}

const browserFile = (who: ConsoleUser) => join(AUTH_DIR, `${who}.browser.json`)

export function saveBrowserToken(who: ConsoleUser, refreshToken: string): void {
  mkdirSync(AUTH_DIR, { recursive: true })
  const file = browserFile(who)
  writeFileSync(`${file}.tmp`, JSON.stringify({ refresh_token: refreshToken }))
  renameSync(`${file}.tmp`, file)
}

/** The saved token (its file is gone afterwards), or the token of one fresh login. */
export async function claimBrowserToken(who: ConsoleUser): Promise<string> {
  const file = browserFile(who)
  if (existsSync(file)) {
    const { refresh_token } = JSON.parse(readFileSync(file, 'utf8')) as { refresh_token: string }
    rmSync(file)
    return refresh_token
  }
  return (await login(who, 'browser')).refresh_token
}

interface ApiSession extends TokenPair {
  expires_at: number
}
const apiFile = (who: Who) => join(AUTH_DIR, `${who}.api.json`)

export async function newApiSession(who: Who): Promise<string> {
  return storeApi(who, await login(who, 'api'))
}

function storeApi(who: Who, pair: TokenPair): string {
  const session: ApiSession = { ...pair, expires_at: Date.now() + pair.expires_in * 1000 }
  mkdirSync(AUTH_DIR, { recursive: true })
  writeFileSync(apiFile(who), JSON.stringify(session))
  return pair.access_token
}

/** A valid access token of the API chain: rotated two minutes early, one fresh login if rejected. */
export async function apiToken(who: Who): Promise<string> {
  if (!existsSync(apiFile(who))) return newApiSession(who)
  const session = JSON.parse(readFileSync(apiFile(who), 'utf8')) as ApiSession
  if (session.expires_at - Date.now() > 120_000) return session.access_token
  rmSync(apiFile(who)) // claimed: never presented twice
  const response = await fetch(`${BASE_URL}/api/identity/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: session.refresh_token }),
  })
  return response.ok ? storeApi(who, (await response.json()) as TokenPair) : newApiSession(who)
}
