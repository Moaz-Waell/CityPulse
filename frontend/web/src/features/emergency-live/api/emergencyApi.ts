import type { components, operations } from '@/shared/api/generated/openapi-emergency'
import { http } from '@/shared/api/http'

/** Generated types only (SAD Table 4.5, architecture §19.5). Never `reporter_phone` / `reporter_id`. */
export type AlertView = components['schemas']['AlertViewOut']
export type ActiveAlert = components['schemas']['ActiveAlertOut']
export type AlertDetail = components['schemas']['AlertDetailOut']
export type AlertPage = components['schemas']['AlertPageOut']
export type HistoryEntry = components['schemas']['HistoryEntryOut']
export type CallRecord = components['schemas']['CallRecordOut']
export type CallStarted = components['schemas']['CallStartedOut']
export type AcknowledgeBody = components['schemas']['AcknowledgeIn']
export type NoteBody = components['schemas']['NoteIn']
export type FalseAlarmBody = components['schemas']['FalseAlarmIn']
export type Branch = components['schemas']['Branch']
export type Priority = components['schemas']['Priority']
export type AlertStatus = components['schemas']['AlertStatus']
export type HistoryQuery = NonNullable<operations['history_api_emergency_history_get']['parameters']['query']>

const alertPath = (id: string, action = '') => `/emergency/${encodeURIComponent(id)}${action ? `/${action}` : ''}`

/** GET /api/emergency/active — DISPATCHER; newest first, from Redis. */
export const getActive = (signal?: AbortSignal) => http<ActiveAlert[]>('/emergency/active', { signal })

/** GET /api/emergency/{id} — DISPATCHER, MANAGER; history/calls from PostgreSQL (may lag ~1 s). */
export const getAlert = (id: string, signal?: AbortSignal) => http<AlertDetail>(alertPath(id), { signal })

/** GET /api/emergency/history — DISPATCHER, MANAGER; cursor paging, newest first. */
export const getHistory = (query: HistoryQuery, signal?: AbortSignal) =>
  http<AlertPage>('/emergency/history', { query, signal })

export type LifecycleAction = 'acknowledge' | 'dispatch' | 'on-scene' | 'close' | 'false-alarm'

export type LifecycleBody = AcknowledgeBody | NoteBody | FalseAlarmBody

/** POST /api/emergency/{id}/{action} → `200 AlertView` (§19.5). */
export const postLifecycle = (id: string, action: LifecycleAction, body: LifecycleBody = {}) =>
  http<AlertView>(alertPath(id, action), { method: 'POST', body })

/** POST /api/emergency/{id}/call → `202 {call_id, status: "QUEUED", ice_servers}` (§19.8). */
export const startCall = (id: string) => http<CallStarted>(alertPath(id, 'call'), { method: 'POST' })
