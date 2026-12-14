import { mkdirSync } from 'node:fs'
import { clearActiveAlert } from './api.ts'
import { AUTH_DIR, BASE_URL, type ConsoleUser, type Who } from './env.ts'
import globalTeardown from './globalTeardown.ts'
import { login, newApiSession, saveBrowserToken } from './session.ts'

const API_USERS: readonly Who[] = ['dina', 'mona', 'omar', 'sara', 'ali']
const BROWSER_USERS: readonly ConsoleUser[] = ['dina', 'mona']

/**
 * Once per run: checks the stack, signs every role in (one chain per API user, one separate chain
 * per browser user: 7 logins, paced by `takeLoginSlot`), and clears Ali's leftover alert.
 */
export default async function globalSetup(): Promise<void> {
  process.env.CP_E2E_RUN_ID = new Date().toISOString().replace(/[-:]|\.\d+/g, '')
  const health = await fetch(`${BASE_URL}/healthz`).catch(() => null)
  if (health?.status !== 200) throw new Error(`no gateway at ${BASE_URL} (docker compose up -d, make smoke)`)

  mkdirSync(AUTH_DIR, { recursive: true })
  await globalTeardown() // tokens an interrupted run left are revoked, never presented again
  for (const who of API_USERS) await newApiSession(who)
  for (const who of BROWSER_USERS) saveBrowserToken(who, (await login(who, 'browser')).refresh_token)
  await clearActiveAlert()
}
