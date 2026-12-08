import { Microphone, MicrophoneSlash, Phone, PhoneDisconnect } from '@phosphor-icons/react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from 'zustand'
import { isCallActive, isEmergencyFinal, isEmergencyState } from '@/entities/emergency'
import { CpButton } from '@/shared/design-system'
import type { AlertView } from '../api/emergencyApi'
import { describeProblem } from '../model/actions'
import { callStatusKey, clock } from '../model/labels'
import { useCountdown } from '../model/useCountdown'
import type { EmergencyLive } from '../model/useEmergencyLive'
import { useNow } from '../model/useNow'

export interface CallPanelProps {
  live: EmergencyLive
  view: AlertView
}

const ERROR_KEYS = {
  mic_denied: 'call.micDenied',
  send_failed: 'call.sendFailed',
  ice_failed: 'call.iceFailed',
  setup_failed: 'call.setupFailed',
} as const

/**
 * CpCallPanel (web, DESIGN_SYSTEM §6, R7): Call button (disabled with a reason while a call is
 * active or the alert is final), status line from `call.updated` only (Calling… / Ringing /
 * In call mm:ss / No answer / Failed), Mute, Hang up, and a one-line help on mic errors.
 */
export function CallPanel({ live, view }: CallPanelProps) {
  const { t } = useTranslation()
  const now = useNow()
  const storeCall = useStore(live.store, (s) => s.alerts[view.id]?.call ?? null)
  const session = live.call.state
  const own = session && session.alertId === view.id ? session : null
  const ownActive = own !== null && own.phase !== 'ended'
  const busyElsewhere = session !== null && session.alertId !== view.id && session.phase !== 'ended'
  const final = isEmergencyState(view.status) && isEmergencyFinal(view.status)
  const serverActive = isCallActive(storeCall?.status)

  // §18 wait rule on a 503 from POST /call: the Call button stays disabled while "wait N s" shows.
  const countdown = useCountdown()
  const attempts = useRef(0)
  const requestError = own?.error === 'request_failed' ? own.requestError : null
  const startWait = countdown.start
  useEffect(() => {
    if (!requestError) return
    const m = describeProblem(requestError, attempts.current)
    if (m.waitS > 0) {
      attempts.current += 1
      startWait(m.waitS)
    } else {
      attempts.current = 0
    }
  }, [requestError, startWait])
  const waiting = countdown.remaining > 0

  const disabledReason = final
    ? 'call.disabled.final'
    : ownActive || serverActive
      ? 'call.disabled.active'
      : busyElsewhere
        ? 'call.disabled.busy'
        : null

  // Status from call.updated; while our own POST is in flight there is none yet → "Calling…".
  // A previous call's final status is ignored once Call is pressed again.
  const previousCall = ownActive && storeCall !== null && !serverActive && storeCall.callId !== own.callId
  const status = (previousCall ? null : storeCall?.status) ?? (ownActive ? 'QUEUED' : null)
  const inCallS = storeCall?.inProgressAt ? Math.max(0, Math.floor((now - storeCall.inProgressAt) / 1000)) : 0

  let errorText: string | null = null
  if (own?.error === 'request_failed') {
    const m = describeProblem(own.requestError)
    errorText = m.key ? t(m.key, { ...m.params, seconds: countdown.remaining || m.waitS }) : (m.text ?? null)
  } else if (own?.error) {
    errorText = t(ERROR_KEYS[own.error])
  }

  return (
    <section className="flex flex-col gap-2 rounded-md border border-border p-3" aria-label={t('call.call')} data-testid="call-panel">
      <div className="flex flex-wrap items-center gap-2">
        {ownActive ? (
          <>
            <CpButton
              size="dense"
              variant="secondary"
              icon={own.muted ? MicrophoneSlash : Microphone}
              aria-pressed={own.muted}
              onClick={() => live.call.setMuted(!own.muted)}
              data-testid="call-mute"
            >
              {own.muted ? t('call.unmute') : t('call.mute')}
            </CpButton>
            <CpButton size="dense" variant="danger" filled icon={PhoneDisconnect} onClick={live.call.hangup} data-testid="call-hangup">
              {t('call.hangup')}
            </CpButton>
          </>
        ) : (
          <CpButton
            size="dense"
            icon={Phone}
            disabled={disabledReason !== null || waiting}
            title={disabledReason ? t(disabledReason) : undefined}
            aria-describedby={disabledReason ? 'call-disabled-reason' : undefined}
            onClick={() => void live.call.start(view.id)}
            data-testid="call-start"
          >
            {waiting ? t('dispatcher.actions.waiting', { seconds: countdown.remaining }) : t('call.call')}
          </CpButton>
        )}
        {status ? (
          <span className="tnum text-label text-text" role="status" data-testid="call-status" data-call-status={status}>
            {t(callStatusKey(status), { time: clock(inCallS) })}
          </span>
        ) : null}
      </div>
      {disabledReason && !ownActive ? (
        <p id="call-disabled-reason" className="text-caption text-text-muted">
          {t(disabledReason)}
        </p>
      ) : null}
      {errorText ? (
        <p role="alert" className="text-caption text-danger" data-testid="call-error">
          {errorText}
        </p>
      ) : null}
    </section>
  )
}
