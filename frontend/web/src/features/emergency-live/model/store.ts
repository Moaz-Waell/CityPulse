import { createStore, type StoreApi } from 'zustand/vanilla'
import { isEmergencyFinal, isEmergencyState, isNewerSeq } from '@/entities/emergency'
import type { ServerFrame, ServerFrames } from '@/shared/realtime/consoleSocket'
import type { ActiveAlert, AlertView } from '../api/emergencyApi'

/**
 * Live alert store fed by `GET /active` and `/ws/emergency/console` (R1, R2, architecture §19.11).
 *
 * - `alert.updated` and lifecycle `200`s apply only when their `seq` is newer.
 * - `alert.new` carries no `seq`: it is inserted at seq 1 (intake writes seq 1, §19.4) and only
 *   when the id is unknown, so a late frame never overwrites a fresher `GET /active` row.
 * - Snapshot (`GET /active` after every (re)connect): an entry overwrites only when its seq ≥ the
 *   stored one; a live alert missing from it went final while the socket was down → Recent.
 *   Frames that arrive while the request is in flight are applied at once and replayed after it.
 * - Final alerts stay in the queue for 10 s (fading), then only in Recent until reload.
 */
export const TRACK_LIMIT = 200
export const FINAL_FADE_MS = 10_000

export type LngLat = [number, number]

export interface LivePosition {
  lat: number
  lng: number
  acc: number | null
  ts: string
}

export interface LiveCall {
  callId: string
  /** From `call.updated` / `GET /active` only (QUEUED, RINGING, IN_PROGRESS, COMPLETED, NO_ANSWER, FAILED). */
  status: string
  /** Local time (ms) the first IN_PROGRESS was seen: drives "In call mm:ss". */
  inProgressAt: number | null
}

export interface LiveAlert {
  view: AlertView
  seq: number
  lastPosition: LivePosition | null
  /** Drawn track, oldest first, at most 200 points. */
  track: LngLat[]
  signalLost: boolean
  /** ISO time of the last point before the signal was lost. */
  signalLostSince: string | null
  call: LiveCall | null
  /** Local time (ms) the alert was first seen final (or found gone); null while live. */
  finalAt: number | null
  /** Missing from a `GET /active` snapshot: it went final while the socket was down. */
  goneFromActive: boolean
  /** Local time (ms) the alert first reached this console (QA 5.1 hook). */
  seenAt: number
}

export interface LiveState {
  alerts: Record<string, LiveAlert>
  syncing: boolean
  buffer: ServerFrame[]
  beginSync: () => void
  /** Ends a sync that failed: keep what we have and drop the replay buffer. */
  endSync: () => void
  applySnapshot: (items: readonly ActiveAlert[], now: number) => void
  applyFrame: (frame: ServerFrame, now: number) => void
  /** A lifecycle `200` or a `GET /{id}` alert. */
  applyView: (view: AlertView, now: number) => void
}

export type LiveStore = StoreApi<LiveState>

const TERMINAL_CALL = new Set(['COMPLETED', 'NO_ANSWER', 'FAILED'])

const isFinalStatus = (status: string) => isEmergencyState(status) && isEmergencyFinal(status)

function pushTrack(track: LngLat[], point: LngLat): LngLat[] {
  const last = track.at(-1)
  if (last && last[0] === point[0] && last[1] === point[1]) return track
  const next = [...track, point]
  return next.length > TRACK_LIMIT ? next.slice(next.length - TRACK_LIMIT) : next
}

function withView(alert: LiveAlert, view: AlertView, now: number): LiveAlert {
  const final = isFinalStatus(view.status)
  return {
    ...alert,
    view,
    seq: view.seq,
    finalAt: final ? (alert.finalAt ?? now) : null,
    goneFromActive: final ? alert.goneFromActive : false,
    signalLost: final ? false : alert.signalLost,
  }
}

function fresh(view: AlertView, now: number): LiveAlert {
  return withView(
    {
      view,
      seq: view.seq,
      lastPosition: null,
      track: [[view.location.lng, view.location.lat]],
      signalLost: false,
      signalLostSince: null,
      call: null,
      finalAt: null,
      goneFromActive: false,
      seenAt: now,
    },
    view,
    now,
  )
}

function nextCall(current: LiveCall | null, callId: string, status: string, now: number): LiveCall {
  if (current && current.callId === callId) {
    // A late frame of the same call never reopens it.
    if (TERMINAL_CALL.has(current.status) && !TERMINAL_CALL.has(status)) return current
    return {
      callId,
      status,
      inProgressAt: current.inProgressAt ?? (status === 'IN_PROGRESS' ? now : null),
    }
  }
  return { callId, status, inProgressAt: status === 'IN_PROGRESS' ? now : null }
}

type Alerts = Record<string, LiveAlert>

function reduceFrame(alerts: Alerts, frame: ServerFrame, now: number): Alerts {
  switch (frame.type) {
    case 'alert.new': {
      if (alerts[frame.alert.id]) return alerts
      const a = frame.alert
      const v: AlertView = {
        id: a.id,
        branch: a.branch as AlertView['branch'],
        sub_type: a.sub_type,
        priority: a.priority as AlertView['priority'],
        status: a.status as AlertView['status'],
        location: a.location,
        accuracy_m: null,
        reporter_kyc_status: a.reporter_kyc_status,
        handled_by: null,
        audio_available: false,
        seq: 1,
        created_at: a.created_at,
        acknowledged_at: null,
        dispatched_at: null,
        on_scene_at: null,
        closed_at: null,
      }
      return { ...alerts, [a.id]: fresh(v, now) }
    }
    case 'alert.updated': {
      const cur = alerts[frame.id]
      if (!cur || !isNewerSeq(cur.seq, frame.seq)) return alerts
      const v: AlertView = {
        ...cur.view,
        status: frame.status as AlertView['status'],
        branch: frame.branch as AlertView['branch'],
        sub_type: frame.sub_type ?? null,
        priority: frame.priority as AlertView['priority'],
        handled_by: frame.handled_by,
        seq: frame.seq,
      }
      return { ...alerts, [frame.id]: withView(cur, v, now) }
    }
    case 'position': {
      const cur = alerts[frame.id]
      if (!cur) return alerts
      if (cur.lastPosition && Date.parse(frame.ts) <= Date.parse(cur.lastPosition.ts)) return alerts
      const lastPosition = { lat: frame.lat, lng: frame.lng, acc: frame.acc, ts: frame.ts }
      return { ...alerts, [frame.id]: { ...cur, lastPosition, track: pushTrack(cur.track, [frame.lng, frame.lat]) } }
    }
    case 'signal.lost': {
      const cur = alerts[frame.id]
      if (!cur) return alerts
      const since = frame.last_ts ?? cur.lastPosition?.ts ?? new Date(now).toISOString()
      return { ...alerts, [frame.id]: { ...cur, signalLost: true, signalLostSince: since } }
    }
    case 'signal.back': {
      const cur = alerts[frame.id]
      if (!cur) return alerts
      return { ...alerts, [frame.id]: { ...cur, signalLost: false, signalLostSince: null } }
    }
    case 'call.updated': {
      const cur = alerts[frame.id]
      if (!cur || !frame.call_id || !frame.status) return alerts
      return { ...alerts, [frame.id]: { ...cur, call: nextCall(cur.call, frame.call_id, frame.status, now) } }
    }
    default:
      return alerts
  }
}

const STORED_FRAMES = new Set<ServerFrame['type']>([
  'alert.new',
  'alert.updated',
  'position',
  'signal.lost',
  'signal.back',
  'call.updated',
])

export function createLiveStore(): LiveStore {
  return createStore<LiveState>()((set) => ({
    alerts: {},
    syncing: false,
    buffer: [],
    beginSync: () => set({ syncing: true, buffer: [] }),
    endSync: () => set({ syncing: false, buffer: [] }),
    applyFrame: (frame, now) => {
      if (!STORED_FRAMES.has(frame.type)) return
      set((s) => ({
        alerts: reduceFrame(s.alerts, frame, now),
        buffer: s.syncing ? [...s.buffer, frame] : s.buffer,
      }))
    },
    applyView: (v, now) =>
      set((s) => {
        const cur = s.alerts[v.id]
        if (!cur) return { alerts: { ...s.alerts, [v.id]: fresh(v, now) } }
        if (!isNewerSeq(cur.seq, v.seq)) return s
        return { alerts: { ...s.alerts, [v.id]: withView(cur, v, now) } }
      }),
    applySnapshot: (items, now) =>
      set((s) => {
        let alerts: Alerts = { ...s.alerts }
        const inSnapshot = new Set<string>()
        for (const item of items) {
          const v = item.alert
          inSnapshot.add(v.id)
          const cur = alerts[v.id]
          let next = cur ? (v.seq >= cur.seq ? withView(cur, v, now) : cur) : fresh(v, now)
          const p = item.last_position
          if (p && (!next.lastPosition || Date.parse(p.ts) > Date.parse(next.lastPosition.ts))) {
            next = { ...next, lastPosition: p, track: pushTrack(next.track, [p.lng, p.lat]) }
          }
          next = {
            ...next,
            signalLost: item.signal_lost,
            signalLostSince: item.signal_lost ? (next.signalLostSince ?? p?.ts ?? null) : null,
            call: item.call ? nextCall(next.call, item.call.call_id, item.call.status, now) : next.call,
          }
          alerts[v.id] = next
        }
        // Alerts announced by a frame during the request may be newer than the snapshot.
        const announced = new Set(
          s.buffer.flatMap((f) => (f.type === 'alert.new' ? [(f as ServerFrames['alert.new']).alert.id] : [])),
        )
        for (const [id, a] of Object.entries(alerts)) {
          if (inSnapshot.has(id) || announced.has(id) || a.finalAt !== null) continue
          alerts[id] = { ...a, goneFromActive: true, finalAt: now - FINAL_FADE_MS, signalLost: false }
        }
        for (const frame of s.buffer) alerts = reduceFrame(alerts, frame, now)
        return { alerts, syncing: false, buffer: [] }
      }),
  }))
}

const PRIORITY_RANK: Record<string, number> = { P1: 0, P2: 1, P3: 2 }

/** R2 order: RECEIVED first, then P1 → P3, then oldest first. */
export function compareQueue(a: LiveAlert, b: LiveAlert): number {
  const rec = Number(b.view.status === 'RECEIVED') - Number(a.view.status === 'RECEIVED')
  if (rec !== 0) return rec
  const pri = (PRIORITY_RANK[a.view.priority] ?? 9) - (PRIORITY_RANK[b.view.priority] ?? 9)
  if (pri !== 0) return pri
  return Date.parse(a.view.created_at) - Date.parse(b.view.created_at)
}

/** Live alerts plus finals still inside their 10 s fade. */
export function queueOf(alerts: Alerts, now: number): LiveAlert[] {
  return Object.values(alerts)
    .filter((a) => a.finalAt === null || now - a.finalAt < FINAL_FADE_MS)
    .sort(compareQueue)
}

/** Final (or gone) alerts, most recently ended first. */
export function recentOf(alerts: Alerts): LiveAlert[] {
  return Object.values(alerts)
    .filter((a) => a.finalAt !== null)
    .sort((a, b) => (b.finalAt ?? 0) - (a.finalAt ?? 0))
}

export function isFading(alert: LiveAlert, now: number): boolean {
  return alert.finalAt !== null && now - alert.finalAt < FINAL_FADE_MS
}
