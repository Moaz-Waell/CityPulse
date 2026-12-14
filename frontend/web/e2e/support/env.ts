import { readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))

export const REPO = resolve(HERE, '../../../..')
/** Tokens and the login ledger of this laptop: gitignored, never attached or printed. */
export const AUTH_DIR = resolve(HERE, '../.auth')
export const EVIDENCE_DIR = join(REPO, 'docs/m3/qa/web-e2e')
export const SCREENSHOT_DIR = join(EVIDENCE_DIR, 'screenshots')
export const PHOTO = join(REPO, 'tests/load/fixtures/report.jpg')

/** The gateway, never the Vite dev server (P7-04 R1). */
export const BASE_URL = (process.env.CP_BASE_URL || 'http://localhost:8080').replace(/\/+$/, '')
export const STORAGE_URL = (process.env.CP_STORAGE_URL || 'http://localhost:9000').replace(/\/+$/, '')
export const PASSWORD = process.env.SEED_USER_PASSWORD || 'CityPulse-dev-2026' // documented local default

interface Manifest {
  users: { id: string; full_name: string; phone_number: string; role: string }[]
  zones: { name: string; bbox: { min_lng: number; min_lat: number; max_lng: number; max_lat: number } }[]
}
export const manifest = JSON.parse(readFileSync(join(REPO, 'infra/seed/seed_manifest.json'), 'utf8')) as Manifest

/** Seeded demo accounts by id. Phone numbers are read from the manifest into memory only. */
const IDS = {
  mona: '7c1a0000-0000-4000-8000-000000000001',
  dina: '7c1a0000-0000-4000-8000-000000000002',
  omar: '7c1a0000-0000-4000-8000-000000000004',
  sara: '7c1a0000-0000-4000-8000-000000000009',
  ali: '7c1a0000-0000-4000-8000-000000000010',
} as const

export type Who = keyof typeof IDS
/** The two roles that open the console in a browser. */
export type ConsoleUser = 'dina' | 'mona'

export function account(who: Who) {
  const user = manifest.users.find((u) => u.id === IDS[who])
  if (!user) throw new Error(`seed manifest has no user ${who}`)
  return user
}

/** Set by the global setup; workers inherit it. Codes and texts of one run carry it. */
export const runId = (): string => process.env.CP_E2E_RUN_ID ?? 'LOCAL'
