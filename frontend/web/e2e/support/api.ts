import { randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { setTimeout as sleep } from 'node:timers/promises'
import type { components } from '../../src/shared/api/generated/openapi-civic'
import { BASE_URL, manifest, PHOTO, runId, STORAGE_URL, type Who } from './env.ts'
import { apiToken } from './session.ts'

/**
 * Black-box client through the gateway: the steps of `backend/tests/e2e/client.py` in TypeScript.
 * Errors name method, path, status, problem code and trace id; never a token, a phone number, a
 * request body or a presigned URL.
 */
type Schemas = components['schemas']
export type Ticket = Schemas['TicketDetailOut']
export type Dispute = Schemas['DisputeOut']

export const ROADS = { category: 1, crew: 1, crewName: 'Downtown Roads Crew', label: 'Roads & pavement' } as const

interface Reply<T> {
  status: number
  body: T
  /** `Date.now()` when the answer arrived. */
  at: number
}

export async function call<T = unknown>(
  who: Who,
  method: string,
  path: string,
  options: { json?: unknown; headers?: Record<string, string>; ok?: readonly number[] } = {},
): Promise<Reply<T>> {
  const { json, headers, ok = [200, 201, 202, 204] } = options
  const token = await apiToken(who)
  const response = await fetch(`${BASE_URL}/api${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(json === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...headers,
    },
    body: json === undefined ? undefined : JSON.stringify(json),
  })
  const at = Date.now()
  const body = (await response.json().catch(() => null)) as T & { code?: string; trace_id?: string }
  if (!ok.includes(response.status)) {
    throw new Error(
      `${method} ${path.split('?')[0]} as ${who} -> ${response.status} ${body?.code ?? ''} (trace ${body?.trace_id ?? '-'})`,
    )
  }
  return { status: response.status, body, at }
}

/** Repeats `check` until it returns a value; a named error after `timeoutMs`. */
export async function until<T>(what: string, check: () => Promise<T | null>, timeoutMs: number, everyMs = 250): Promise<T> {
  const deadline = Date.now() + timeoutMs
  for (;;) {
    const value = await check()
    if (value !== null) return value
    if (Date.now() > deadline) throw new Error(`${what}: not within ${timeoutMs / 1000} s`)
    await sleep(everyMs)
  }
}

// ---------------------------------------------------------------- places
export interface Point {
  lat: number
  lng: number
}

/** WGS 84 radii (m), as in client.py: PostGIS distances are geodesic. */
function radii(lat: number): [number, number] {
  const a = 6_378_137
  const e2 = 6.694_379_990_14e-3
  const w = 1 - e2 * Math.sin((lat * Math.PI) / 180) ** 2
  return [(a * (1 - e2)) / w ** 1.5, a / Math.sqrt(w)]
}
const deg = (rad: number) => (rad * 180) / Math.PI
const rad = (d: number) => (d * Math.PI) / 180

function distanceM(a: Point, b: Point): number {
  const lat = (a.lat + b.lat) / 2
  const [meridional, vertical] = radii(lat)
  return Math.hypot(rad(b.lat - a.lat) * meridional, rad(b.lng - a.lng) * vertical * Math.cos(rad(lat)))
}

function randomDowntown(): Point {
  const box = manifest.zones.find((z) => z.name === 'Downtown')!.bbox
  const m = 0.001 // about 100 m inside the border
  const between = (lo: number, hi: number) => Number((lo + m + Math.random() * (hi - lo - 2 * m)).toFixed(7))
  return { lat: between(box.min_lat, box.max_lat), lng: between(box.min_lng, box.max_lng) }
}

const used: Point[] = []

/**
 * A Downtown point with no ticket of any kind within 40 m (so the dedup never merges it and its
 * pin is alone at street zoom), whatever earlier runs left in the database.
 */
async function freePoint(categoryId: number): Promise<Point> {
  for (let i = 0; i < 200; i++) {
    const point = randomDowntown()
    if (used.some((p) => distanceM(p, point) < 40)) continue
    // Asked per point, not from one list: after a load test there are thousands of tickets.
    const [meridional, vertical] = radii(point.lat)
    const dLat = deg(40 / meridional)
    const dLng = deg(40 / (vertical * Math.cos(rad(point.lat))))
    const box = [point.lng - dLng, point.lat - dLat, point.lng + dLng, point.lat + dLat].map((v) => v.toFixed(7))
    const around = await call<{ items: unknown[] }>('mona', 'GET', `/civic/tickets?limit=1&bbox=${box.join(',')}`)
    if (around.body.items.length > 0) continue
    const near = await call<{ match: unknown }>(
      'sara',
      'GET',
      `/civic/tickets/nearby?lat=${point.lat}&lng=${point.lng}&category_id=${categoryId}`,
    )
    if (near.body.match === null) {
      used.push(point)
      return point
    }
  }
  throw new Error('no free point left in Downtown')
}

// ---------------------------------------------------------------- civic flow
export async function uploadPhoto(who: Who, mediaType: 'INITIAL' | 'COMPLETION' | 'DISPUTE', ticketId?: string): Promise<string> {
  const { body } = await call<{ items: { key: string; url: string; headers: Record<string, string> }[] }>(
    who,
    'POST',
    '/civic/media/upload-urls',
    { json: { media_type: mediaType, count: 1, ...(ticketId ? { ticket_id: ticketId } : {}) } },
  )
  const item = body.items[0]!
  if (!item.url.startsWith(`${STORAGE_URL}/`)) throw new Error('a presigned URL does not point at CP_STORAGE_URL')
  const put = await fetch(item.url, { method: 'PUT', headers: item.headers, body: readFileSync(PHOTO) })
  if (put.status !== 200) throw new Error(`PUT ${mediaType} photo to storage -> ${put.status}`)
  return item.key
}

export interface Report {
  id: string
  ref: string
  point: Point
  landmark: string
}

/** Photo → `POST /tickets` → receipt `ACCEPTED`, as Sara. */
export async function reportDefect(name: string, categoryId: number = ROADS.category): Promise<Report> {
  const key = await uploadPhoto('sara', 'INITIAL')
  const point = await freePoint(categoryId)
  const landmark = `E2E_${runId()} ${name}`
  const sent = await call<{ receipt_id: string }>('sara', 'POST', '/civic/tickets', {
    json: { category_id: categoryId, location: point, landmark_text: landmark, media_keys: [key] },
    headers: { 'Idempotency-Key': randomUUID() },
    ok: [202],
  })
  const receipt = await until(
    'final receipt',
    async () => {
      const { body } = await call<{ status: string; ticket_id: string | null }>(
        'sara',
        'GET',
        `/civic/receipts/${sent.body.receipt_id}`,
      )
      return ['ACCEPTED', 'MERGED', 'FAILED'].includes(body.status) ? body : null
    },
    30_000,
  )
  if (receipt.status !== 'ACCEPTED' || !receipt.ticket_id) throw new Error(`receipt ended in ${receipt.status}`)
  const ref = `CP-${receipt.ticket_id.replaceAll('-', '').slice(0, 8).toUpperCase()}`
  return { id: receipt.ticket_id, ref, point, landmark }
}

export const ticket = async (id: string): Promise<Ticket> => (await call<Ticket>('mona', 'GET', `/civic/tickets/${id}`)).body

/** Triage, assign, travel, work and a completion photo 10 m from the pin: the ticket is RESOLVED. */
export async function repair(report: Report): Promise<string> {
  await call('mona', 'POST', `/civic/tickets/${report.id}/triage`, { json: { severity: 'HIGH' } })
  const order = await call<{ id: string }>('mona', 'POST', `/civic/tickets/${report.id}/assignments`, {
    json: { crew_id: ROADS.crew },
    ok: [201],
  })
  const path = `/civic/work-orders/${order.body.id}`
  for (const action of ['START_TRAVEL', 'START_WORK']) await call('omar', 'POST', `${path}/status`, { json: { action } })
  const key = await uploadPhoto('omar', 'COMPLETION', report.id)
  const lat = report.point.lat + deg(10 / radii(report.point.lat)[0])
  const done = await call<{ ticket_status: string }>('omar', 'POST', `${path}/completion`, {
    json: {
      media_key: key,
      capture_location: { lat, lng: report.point.lng, accuracy_m: 5 },
      captured_at: new Date().toISOString(),
    },
  })
  if (done.body.ticket_status !== 'RESOLVED') throw new Error(`completion ended in ${done.body.ticket_status}`)
  return order.body.id
}

/** Sara disputes the repair with a photo. */
export async function dispute(report: Report, reason: string): Promise<Dispute> {
  const key = await uploadPhoto('sara', 'DISPUTE', report.id)
  return (
    await call<Dispute>('sara', 'POST', `/civic/tickets/${report.id}/disputes`, {
      json: { reason, media_key: key },
      ok: [201],
    })
  ).body
}

export const confirmRepair = (report: Report) =>
  call('sara', 'POST', `/civic/tickets/${report.id}/confirmation`, {
    json: { speed_rating: 5, quality_rating: 4, comment: 'E2E check' },
    ok: [201],
  })

// ---------------------------------------------------------------- emergency flow
/** The panic button as Ali: UNCLASSIFIED. `sentAt` / `answeredAt` are `Date.now()` in Node. */
export async function panicSos(): Promise<{ id: string; sentAt: number; answeredAt: number }> {
  await apiToken('ali') // outside the measurement
  const sentAt = Date.now()
  const reply = await call<{ emergency_id: string }>('ali', 'POST', '/emergency/sos', {
    json: {
      branch: 'UNCLASSIFIED',
      sub_type: null,
      location: { ...randomDowntown(), accuracy_m: 8 },
      client_time: new Date().toISOString(),
    },
    headers: { 'Idempotency-Key': randomUUID() },
    ok: [201],
  })
  return { id: reply.body.emergency_id, sentAt, answeredAt: reply.at }
}

/** A citizen has one active alert; a leftover would turn the next `201` into a `200` re-attach. */
export async function clearActiveAlert(): Promise<void> {
  const active = await call<{ alert: { id: string; status: string } } | null>('ali', 'GET', '/emergency/mine/active')
  if (active.status === 204 || !active.body) return
  const { id, status } = active.body.alert
  if (status === 'RECEIVED' || status === 'ACKNOWLEDGED') {
    await call('ali', 'POST', `/emergency/${id}/cancel`, { json: { reason: 'E2E clean-up' } })
    return
  }
  for (const action of status === 'DISPATCHED' ? ['on-scene', 'close'] : ['close']) {
    await call('dina', 'POST', `/emergency/${id}/${action}`, { json: {} })
  }
}
