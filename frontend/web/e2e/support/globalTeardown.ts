import { readdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { AUTH_DIR, BASE_URL } from './env.ts'

/**
 * Signs every saved session out and deletes its file, so no token stays on disk after a run (the
 * login ledger holds times and roles only and stays for the next run).
 */
export default async function globalTeardown(): Promise<void> {
  for (const name of readdirSync(AUTH_DIR).filter((f) => /\.(api|browser)\.json$/.test(f))) {
    const file = join(AUTH_DIR, name)
    const { refresh_token } = JSON.parse(readFileSync(file, 'utf8')) as { refresh_token: string }
    rmSync(file)
    await fetch(`${BASE_URL}/api/identity/auth/logout`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token }),
    }).catch(() => undefined) // the stack may be gone; the file is deleted either way
  }
}
