// Public API of the `emergency-live` feature (P4-04). Other layers import from this file only.
// The page composes these parts; see the P4-04 report §10 for the store shape and test hooks.
export { useEmergencyLive, CONSOLE_WS_PATH, type EmergencyLive, type EmergencyLiveOptions } from './model/useEmergencyLive'
export { AlertQueue, type AlertQueueProps } from './ui/AlertQueue'
export { AlertMap, type AlertMapProps } from './ui/AlertMap'
export { AlertDrawer, type AlertDrawerProps } from './ui/AlertDrawer'
export { SoundToggle } from './ui/SoundToggle'
export { ConnectionBanner } from './ui/ConnectionBanner'
export { HistoryDrawer, type HistoryDrawerProps } from './ui/HistoryDrawer'
export { HistoryList } from './ui/HistoryList'
export { queueOf, recentOf, type LiveAlert, type LiveState, type LiveStore } from './model/store'
export type { ActiveAlert, AlertDetail, AlertView } from './api/emergencyApi'
