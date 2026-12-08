import type { ActiveAlert, AlertDetail, AlertView } from '../api/emergencyApi'

/** Synthetic alerts shaped like the P4-01/P4-02 report frames. No real names or phone numbers. */
export const DINA = 'd1d1d1d1-0000-4000-8000-000000000002'
export const KARIM = 'a7a7a7a7-0000-4000-8000-000000000003'
export const A1 = '0b6a2c55-0000-4000-8000-000000000001'
export const A2 = '0b6a2c55-0000-4000-8000-000000000002'
export const A3 = '0b6a2c55-0000-4000-8000-000000000003'
export const CALL = '9a8b0000-0000-4000-8000-0000000000c1'

export function view(overrides: Partial<AlertView> = {}): AlertView {
  return {
    id: A1,
    branch: 'AMBULANCE',
    sub_type: 'HEART_BREATHING',
    priority: 'P1',
    status: 'RECEIVED',
    location: { lat: 30.0444, lng: 31.2357 },
    accuracy_m: 8,
    reporter_kyc_status: 'VERIFIED',
    handled_by: null,
    audio_available: false,
    seq: 1,
    created_at: '2026-12-08T10:00:00Z',
    acknowledged_at: null,
    dispatched_at: null,
    on_scene_at: null,
    closed_at: null,
    ...overrides,
  }
}

export function active(overrides: Partial<AlertView> = {}, extra: Partial<Omit<ActiveAlert, 'alert'>> = {}): ActiveAlert {
  const alert = view(overrides)
  return {
    alert,
    last_position: { lat: alert.location.lat, lng: alert.location.lng, acc: 8, ts: alert.created_at },
    signal_lost: false,
    call: null,
    ...extra,
  }
}

export function detail(overrides: Partial<AlertView> = {}, extra: Partial<Omit<AlertDetail, 'alert'>> = {}): AlertDetail {
  return {
    alert: view(overrides),
    history: [{ from_status: null, to_status: 'RECEIVED', actor_id: null, changed_at: '2026-12-08T10:00:00Z' }],
    calls: [],
    audio_url: null,
    ...extra,
  }
}

export const alertNewFrame = (overrides: Partial<AlertView> = {}) => {
  const v = view(overrides)
  return {
    type: 'alert.new' as const,
    alert: {
      id: v.id,
      branch: v.branch,
      sub_type: v.sub_type,
      priority: v.priority,
      status: v.status,
      location: v.location,
      reporter_kyc_status: v.reporter_kyc_status,
      created_at: v.created_at,
    },
  }
}

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json', ...headers },
  })

export const problem = (status: number, code: string, extra: Record<string, unknown> = {}, headers = {}) =>
  json(
    { type: `https://citypulse.local/problems/${code}`, title: code, status, code, retryable: status === 503, ...extra },
    status,
    headers,
  )
