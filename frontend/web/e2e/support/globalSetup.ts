import { execFileSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { clearActiveAlert } from './api.ts'
import { AUTH_DIR, BASE_URL, REPO, type ConsoleUser, type Who } from './env.ts'
import globalTeardown from './globalTeardown.ts'
import { login, newApiSession, saveBrowserToken } from './session.ts'

const API_USERS: readonly Who[] = ['dina', 'mona', 'omar', 'sara', 'ali']
const BROWSER_USERS: readonly ConsoleUser[] = ['dina', 'mona']

/**
 * Once per run: checks the stack, signs every role in (one chain per API user, one separate chain
 * per browser user: 7 logins, paced by `takeLoginSlot`), and clears Ali's leftover alert.
 *
 * First of all it refuses a stack that is not a local one (the P7-08 guard, which asks the running
 * worker): on the demo stack this suite would send a real SOS, write test data and ask an SMS code
 * for a staff number. `make e2e-web` runs the same guard; this one also covers `npm run test:e2e`.
 */
function requireLocalStack(): void {
  try {
    execFileSync('sh', [join(REPO, 'infra/scripts/require-local-stack.sh')], { cwd: REPO, stdio: ['ignore', 'pipe', 'pipe'] })
  } catch (error) {
    const said = String((error as { stderr?: unknown }).stderr ?? '').trim()
    throw new Error(said || 'refused: could not check that the stack is a local one (needs sh and docker)')
  }
}

export default async function globalSetup(): Promise<void> {
  requireLocalStack()
  process.env.CP_E2E_RUN_ID = new Date().toISOString().replace(/[-:]|\.\d+/g, '')
  const health = await fetch(`${BASE_URL}/healthz`).catch(() => null)
  if (health?.status !== 200) throw new Error(`no gateway at ${BASE_URL} (docker compose up -d, make smoke)`)

  mkdirSync(AUTH_DIR, { recursive: true })
  await globalTeardown() // tokens an interrupted run left are revoked, never presented again
  for (const who of API_USERS) await newApiSession(who)
  for (const who of BROWSER_USERS) saveBrowserToken(who, (await login(who, 'browser')).refresh_token)
  await clearActiveAlert()
}
