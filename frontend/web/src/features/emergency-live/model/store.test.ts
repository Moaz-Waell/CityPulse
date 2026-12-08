import { beforeEach, describe, expect, it } from 'vitest'
import { A1, A2, A3, active, alertNewFrame, CALL, view } from '../test/fixtures'
import { createLiveStore, FINAL_FADE_MS, type LiveStore, queueOf, recentOf, TRACK_LIMIT } from './store'

let store: LiveStore
const T0 = Date.parse('2026-12-08T10:00:30Z')
const get = (id = A1) => store.getState().alerts[id]!

beforeEach(() => {
  store = createLiveStore()
})

describe('alert store — seq rule (R2)', () => {
  it('applies alert.updated only when its seq is newer', () => {
    store.getState().applySnapshot([active()], T0)
    const update = (status: string, seq: number) =>
      store.getState().applyFrame(
        { type: 'alert.updated', id: A1, status, branch: 'AMBULANCE', sub_type: 'HEART_BREATHING', priority: 'P1', handled_by: 'd', seq },
        T0,
      )
    update('ACKNOWLEDGED', 2)
    update('DISPATCHED', 3)
    update('ACKNOWLEDGED', 2) // late frame after a reconnect
    expect(get().view.status).toBe('DISPATCHED')
    expect(get().seq).toBe(3)
  })

  it('alert.updated copies branch, sub_type, priority and handled_by', () => {
    store.getState().applySnapshot([active({ branch: 'UNCLASSIFIED', sub_type: null })], T0)
    store.getState().applyFrame(
      { type: 'alert.updated', id: A1, status: 'ACKNOWLEDGED', branch: 'FIRE', sub_type: 'GAS_LEAK', priority: 'P2', handled_by: 'd1', seq: 2 },
      T0,
    )
    expect(get().view).toMatchObject({ branch: 'FIRE', sub_type: 'GAS_LEAK', priority: 'P2', handled_by: 'd1' })
  })

  it('a lifecycle 200 (AlertView) follows the same seq rule', () => {
    store.getState().applySnapshot([active({ seq: 4, status: 'DISPATCHED' })], T0)
    store.getState().applyView(view({ seq: 3, status: 'ACKNOWLEDGED' }), T0)
    expect(get().view.status).toBe('DISPATCHED')
    store.getState().applyView(view({ seq: 5, status: 'ON_SCENE' }), T0)
    expect(get().view.status).toBe('ON_SCENE')
  })
})

describe('alert store — frames (R1)', () => {
  it('alert.new adds the alert at seq 1, and never overwrites a known alert', () => {
    store.getState().applyFrame(alertNewFrame(), T0)
    expect(get()).toMatchObject({ seq: 1, signalLost: false, call: null })
    expect(get().track).toEqual([[31.2357, 30.0444]])
    store.getState().applySnapshot([active({ seq: 2, status: 'ACKNOWLEDGED' })], T0)
    store.getState().applyFrame(alertNewFrame(), T0)
    expect(get().view.status).toBe('ACKNOWLEDGED')
  })

  it('position moves the marker and extends the track, capped at 200 points; older ts are ignored', () => {
    store.getState().applySnapshot([active()], T0)
    for (let i = 1; i <= TRACK_LIMIT + 20; i++) {
      const ts = new Date(Date.parse('2026-12-08T10:00:00Z') + i * 3000).toISOString()
      store.getState().applyFrame({ type: 'position', id: A1, lat: 30 + i / 1e4, lng: 31, acc: 5, ts }, T0)
    }
    expect(get().track).toHaveLength(TRACK_LIMIT)
    const last = get().lastPosition!
    store.getState().applyFrame({ type: 'position', id: A1, lat: 1, lng: 1, acc: null, ts: '2026-12-08T10:00:01Z' }, T0)
    expect(get().lastPosition).toEqual(last)
  })

  it('position for an unknown alert is ignored', () => {
    store.getState().applyFrame({ type: 'position', id: A2, lat: 1, lng: 1, acc: 1, ts: '2026-12-08T10:00:01Z' }, T0)
    expect(store.getState().alerts[A2]).toBeUndefined()
  })

  it('signal.lost / signal.back toggle the overlay', () => {
    store.getState().applySnapshot([active()], T0)
    store.getState().applyFrame({ type: 'signal.lost', id: A1, last_ts: '2026-12-08T10:00:12Z' }, T0)
    expect(get()).toMatchObject({ signalLost: true, signalLostSince: '2026-12-08T10:00:12Z' })
    store.getState().applyFrame({ type: 'signal.back', id: A1 }, T0)
    expect(get().signalLost).toBe(false)
    // last_ts may be null: fall back to the last known point, then to the time the frame arrived.
    store.getState().applyFrame({ type: 'signal.lost', id: A1, last_ts: null }, T0)
    expect(get().signalLostSince).toBe('2026-12-08T10:00:00Z')
    store.getState().applyFrame(alertNewFrame({ id: A2 }), T0)
    store.getState().applyFrame({ type: 'signal.lost', id: A2, last_ts: null }, T0)
    expect(get(A2).signalLostSince).toBe(new Date(T0).toISOString())
  })

  it('call.updated sets the call; IN_PROGRESS starts the in-call clock once; a null call id is ignored', () => {
    store.getState().applySnapshot([active()], T0)
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: CALL, status: 'QUEUED' }, T0)
    expect(get().call).toMatchObject({ callId: CALL, status: 'QUEUED', inProgressAt: null })
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: CALL, status: 'IN_PROGRESS' }, T0 + 3000)
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: CALL, status: 'IN_PROGRESS' }, T0 + 9000)
    expect(get().call).toMatchObject({ status: 'IN_PROGRESS', inProgressAt: T0 + 3000 })
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: null, status: null }, T0)
    expect(get().call?.status).toBe('IN_PROGRESS')
  })

  it('a terminal call status is not rolled back by a late frame of the same call', () => {
    store.getState().applySnapshot([active()], T0)
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: CALL, status: 'COMPLETED' }, T0)
    store.getState().applyFrame({ type: 'call.updated', id: A1, call_id: CALL, status: 'RINGING' }, T0)
    expect(get().call?.status).toBe('COMPLETED')
  })
})

describe('alert store — GET /active snapshot after every (re)connect', () => {
  it('a snapshot entry overwrites only when its seq ≥ the stored seq (3a)', () => {
    store.getState().applySnapshot([active({ seq: 3, status: 'DISPATCHED' })], T0)
    store.getState().applySnapshot([active({ seq: 2, status: 'ACKNOWLEDGED' })], T0)
    expect(get().view.status).toBe('DISPATCHED')
    store.getState().applySnapshot([active({ seq: 3, status: 'DISPATCHED', audio_available: true })], T0)
    expect(get().view.audio_available).toBe(true)
  })

  it('a live alert missing from the snapshot went final while offline → Recent, out of the queue (3b)', () => {
    store.getState().applySnapshot([active({ id: A1 }), active({ id: A2 })], T0)
    store.getState().applySnapshot([active({ id: A2 })], T0 + 1000)
    expect(get(A1).goneFromActive).toBe(true)
    expect(queueOf(store.getState().alerts, T0 + 1000).map((a) => a.view.id)).toEqual([A2])
    expect(recentOf(store.getState().alerts).map((a) => a.view.id)).toEqual([A1])
  })

  it('frames that arrive while GET /active is in flight are replayed on top of the snapshot', () => {
    store.getState().beginSync()
    store.getState().applyFrame(alertNewFrame({ id: A3, created_at: '2026-12-08T10:00:20Z' }), T0)
    store.getState().applyFrame(
      { type: 'alert.updated', id: A1, status: 'ACKNOWLEDGED', branch: 'AMBULANCE', sub_type: null, priority: 'P1', handled_by: 'd', seq: 2 },
      T0,
    )
    // The snapshot was read before both frames happened.
    store.getState().applySnapshot([active({ id: A1, seq: 1 })], T0)
    expect(get(A1).view.status).toBe('ACKNOWLEDGED')
    expect(get(A3)).toBeDefined()
    expect(get(A3).goneFromActive).toBe(false)
  })

  it('keeps Recent (final) alerts across snapshots and keeps the drawn track', () => {
    store.getState().applySnapshot([active({ id: A1 }), active({ id: A2 })], T0)
    store.getState().applyFrame({ type: 'position', id: A2, lat: 30.1, lng: 31.1, acc: 5, ts: '2026-12-08T10:00:03Z' }, T0)
    store.getState().applyView(view({ id: A1, seq: 2, status: 'FALSE_ALARM' }), T0)
    store.getState().applySnapshot([active({ id: A2 })], T0 + 1000)
    expect(get(A1).view.status).toBe('FALSE_ALARM')
    expect(get(A2).track).toHaveLength(2)
  })
})

describe('queue order and Recent', () => {
  it('RECEIVED first, then P1 → P3, then oldest first', () => {
    store.getState().applySnapshot(
      [
        active({ id: 'ack-p1', status: 'ACKNOWLEDGED', priority: 'P1', created_at: '2026-12-08T09:00:00Z' }),
        active({ id: 'rec-p3-old', priority: 'P3', created_at: '2026-12-08T09:30:00Z' }),
        active({ id: 'rec-p1-new', priority: 'P1', created_at: '2026-12-08T09:50:00Z' }),
        active({ id: 'rec-p1-old', priority: 'P1', created_at: '2026-12-08T09:40:00Z' }),
        active({ id: 'disp-p2', status: 'DISPATCHED', priority: 'P2', created_at: '2026-12-08T08:00:00Z' }),
      ],
      T0,
    )
    expect(queueOf(store.getState().alerts, T0).map((a) => a.view.id)).toEqual([
      'rec-p1-old',
      'rec-p1-new',
      'rec-p3-old',
      'ack-p1',
      'disp-p2',
    ])
  })

  it('final alerts stay in the queue for 10 s (fading), then only in Recent', () => {
    store.getState().applySnapshot([active()], T0)
    store.getState().applyView(view({ seq: 5, status: 'CLOSED', closed_at: '2026-12-08T10:00:30Z' }), T0)
    expect(queueOf(store.getState().alerts, T0 + FINAL_FADE_MS - 1)).toHaveLength(1)
    expect(queueOf(store.getState().alerts, T0 + FINAL_FADE_MS)).toHaveLength(0)
    expect(recentOf(store.getState().alerts).map((a) => a.view.id)).toEqual([A1])
  })
})
