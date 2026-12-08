import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isCallActive, isCallStatus } from '@/entities/emergency'
import { queryKeys } from '@/shared/api/queryKeys'
import { getAccessToken, useSession } from '@/shared/auth/session'
import { CallSession, type CallSessionState } from '@/shared/call'
import { toast } from '@/shared/design-system'
import { logger } from '@/shared/lib/logger'
import {
  ConsoleSocket,
  type ConnectionState,
  type ServerFrame,
  type ServerFrameType,
} from '@/shared/realtime/consoleSocket'
import { wsUrl } from '@/shared/realtime/wsUrl'
import { type ActiveAlert, getActive, getAlert, startCall as postStartCall } from '../api/emergencyApi'
import { retryWaitSeconds } from './actions'
import { createTone, NewAlertNotifier, readMuted, type Tone, writeMuted } from './sound'
import { createLiveStore, type LiveStore } from './store'
import { subTypeKey } from './labels'

export const CONSOLE_WS_PATH = '/ws/emergency/console'

const STORE_FRAMES: ServerFrameType[] = ['alert.new', 'alert.updated', 'position', 'signal.lost', 'signal.back', 'call.updated']
const CALL_FRAMES = ['call.answer', 'call.reject', 'call.ice', 'call.hangup', 'call.updated'] as const
/** `GET /{id}` reads calls from PostgreSQL, and the archive may lag about a second (§19.5). */
export const CALL_ARCHIVE_LAG_MS = 1500

export interface LiveCallState extends CallSessionState {
  alertId: string
}

export interface EmergencyLive {
  store: LiveStore
  connection: ConnectionState
  userId: string | null
  sound: {
    muted: boolean
    unlocked: boolean
    setMuted: (muted: boolean) => void
    /** Call from a click: browsers allow audio only after a user gesture. */
    enable: () => Promise<void>
  }
  call: {
    /** This console's call (one at a time), or null. */
    state: LiveCallState | null
    start: (alertId: string) => Promise<void>
    hangup: () => void
    setMuted: (muted: boolean) => void
  }
  /** Re-read one alert after a 409/403 (or when it left GET /active while offline). */
  reloadAlert: (id: string) => Promise<void>
}

export interface EmergencyLiveOptions {
  /** Tests inject a socket built on a fake WebSocket. */
  createSocket?: (onState: (s: ConnectionState) => void) => ConsoleSocket
  createTone?: () => Tone
  /** Disable the socket (MANAGER history page). */
  enabled?: boolean
}

function defaultSocket(onState: (s: ConnectionState) => void) {
  return new ConsoleSocket({ url: wsUrl(CONSOLE_WS_PATH), getToken: getAccessToken, onStateChange: onState })
}

/**
 * The live console controller (R1, R6, R7): one socket, one store, one call at a time.
 * `GET /active` runs after every (re)connect — there is no `ready` frame on this channel.
 */
export function useEmergencyLive(options: EmergencyLiveOptions = {}): EmergencyLive {
  const { createSocket = defaultSocket, enabled = true } = options
  const { t } = useTranslation()
  const qc = useQueryClient()
  const userId = useSession((s) => s.user?.id ?? null)
  const [store] = useState(createLiveStore)
  const [connection, setConnection] = useState<ConnectionState>('idle')
  const [muted, setMutedState] = useState(readMuted)
  const [unlocked, setUnlocked] = useState(false)
  const [callState, setCallState] = useState<LiveCallState | null>(null)

  const toneRef = useRef<Tone | null>(null)
  const notifier = useRef(new NewAlertNotifier())
  const socketRef = useRef<ConsoleSocket | null>(null)
  const sessionRef = useRef<CallSession | null>(null)
  const remoteAudio = useRef<HTMLAudioElement | null>(null)
  const mutedRef = useRef(muted)
  useEffect(() => {
    mutedRef.current = muted
  }, [muted])
  const toneFactory = useRef(options.createTone ?? (() => createTone()))
  const tRef = useRef(t)
  useEffect(() => {
    tRef.current = t
  }, [t])

  const tone = () => (toneRef.current ??= toneFactory.current())

  const announce = useCallback((alert: Pick<ActiveAlert['alert'], 'id' | 'branch' | 'sub_type' | 'status'>) => {
    if (!notifier.current.shouldRing(alert.id, alert.status)) return
    tone().play(mutedRef.current)
    const tr = tRef.current
    toast({
      tone: 'emergency',
      title: tr('dispatcher.toast.newAlert'),
      description: `${tr(`branch.${alert.branch}`)} · ${tr(subTypeKey(alert.sub_type))}`,
    })
  }, [])

  const reloadAlert = useCallback(
    async (id: string) => {
      try {
        const detail = await getAlert(id)
        store.getState().applyView(detail.alert, Date.now())
        qc.setQueryData(queryKeys.emergency.alert(id), detail)
      } catch (error) {
        logger.warn('dispatcher: alert reload failed', { alert_id: id, error_name: (error as Error)?.name })
      }
    },
    [qc, store],
  )

  useEffect(() => {
    if (!enabled) return
    const socket = createSocket(setConnection)
    socketRef.current = socket
    let syncAttempt = 0
    let syncTimer: ReturnType<typeof setTimeout> | null = null
    const callTimers = new Set<ReturnType<typeof setTimeout>>()
    let disposed = false

    const sync = async () => {
      store.getState().beginSync()
      try {
        const items = await getActive()
        if (disposed) return
        syncAttempt = 0
        if (!notifier.current.isSeeded) notifier.current.seed(items.map((i) => i.alert.id))
        else items.forEach((i) => announce(i.alert))
        store.getState().applySnapshot(items, Date.now())
        // Went final while we were offline: learn the final status.
        for (const a of Object.values(store.getState().alerts)) {
          if (a.goneFromActive && !['CLOSED', 'CANCELLED', 'FALSE_ALARM'].includes(a.view.status)) void reloadAlert(a.view.id)
        }
      } catch (error) {
        store.getState().endSync()
        if (disposed || socket.state !== 'open') return
        const wait = retryWaitSeconds(error, syncAttempt++)
        logger.warn('dispatcher: GET /active failed, retrying', { wait_s: wait })
        syncTimer = setTimeout(() => void sync(), wait * 1000)
      }
    }

    const offs: (() => void)[] = [socket.onOpen(() => void sync())]
    for (const type of STORE_FRAMES) {
      offs.push(
        socket.on(type, (frame: ServerFrame) => {
          store.getState().applyFrame(frame, Date.now())
          if (frame.type === 'alert.new') announce(frame.alert as ActiveAlert['alert'])
          if (frame.type === 'alert.updated') {
            void qc.invalidateQueries({ queryKey: queryKeys.emergency.alert(frame.id) })
          }
          // A call that ended is in the drawer's Calls list only after the archive wrote it.
          if (frame.type === 'call.updated' && isCallStatus(frame.status) && !isCallActive(frame.status)) {
            const id = frame.id
            const timer = setTimeout(() => {
              callTimers.delete(timer)
              void qc.invalidateQueries({ queryKey: queryKeys.emergency.alert(id) })
            }, CALL_ARCHIVE_LAG_MS)
            callTimers.add(timer)
          }
        }),
      )
    }
    for (const type of CALL_FRAMES) offs.push(socket.on(type, (frame) => sessionRef.current?.handleFrame(frame)))
    socket.connect()

    return () => {
      disposed = true
      if (syncTimer) clearTimeout(syncTimer)
      callTimers.forEach(clearTimeout)
      offs.forEach((off) => off())
      sessionRef.current?.dispose()
      sessionRef.current = null
      socket.close()
      socketRef.current = null
    }
    // createSocket is a factory chosen once per mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, store, announce, reloadAlert, qc])

  // Browsers allow audio only after a gesture: unlock on the first click or key press anywhere.
  useEffect(() => {
    if (!enabled || unlocked) return
    const unlock = () => {
      void tone()
        .unlock()
        .then((ok) => ok && setUnlocked(true))
    }
    document.addEventListener('pointerdown', unlock, { once: true })
    document.addEventListener('keydown', unlock, { once: true })
    return () => {
      document.removeEventListener('pointerdown', unlock)
      document.removeEventListener('keydown', unlock)
    }
  }, [enabled, unlocked])

  const setMuted = useCallback((next: boolean) => {
    writeMuted(next)
    setMutedState(next)
  }, [])

  const enableSound = useCallback(async () => {
    if (await tone().unlock()) setUnlocked(true)
  }, [])

  const startCall = useCallback(
    async (alertId: string) => {
      const current = sessionRef.current
      if (current && !current.isOver) return // one call at a time per console
      const socket = socketRef.current
      if (!socket) return
      remoteAudio.current ??= typeof Audio === 'undefined' ? null : new Audio()
      if (remoteAudio.current) remoteAudio.current.autoplay = true
      const session = new CallSession({
        alertId,
        send: (frame) => socket.send(frame),
        onChange: (s) => setCallState({ ...s, alertId }),
        onRemoteStream: (stream) => {
          if (remoteAudio.current) remoteAudio.current.srcObject = stream
        },
      })
      sessionRef.current = session
      await session.start(async () => {
        const accepted = await postStartCall(alertId)
        // Show "Calling…" at once; the server's call.updated QUEUED follows.
        store.getState().applyFrame(
          { type: 'call.updated', id: alertId, call_id: accepted.call_id, status: accepted.status },
          Date.now(),
        )
        return accepted
      })
    },
    [store],
  )

  const hangup = useCallback(() => sessionRef.current?.hangup(), [])
  const setCallMuted = useCallback((m: boolean) => sessionRef.current?.setMuted(m), [])

  return useMemo(
    () => ({
      store,
      connection,
      userId,
      sound: { muted, unlocked, setMuted, enable: enableSound },
      call: { state: callState, start: startCall, hangup, setMuted: setCallMuted },
      reloadAlert,
    }),
    [store, connection, userId, muted, unlocked, setMuted, enableSound, callState, startCall, hangup, setCallMuted, reloadAlert],
  )
}
