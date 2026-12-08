import { PhoneCall, WifiSlash } from '@phosphor-icons/react'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { isCallActive } from '@/entities/emergency'
import {
  type BranchKey,
  cn,
  CpBranchTag,
  CpPriorityChip,
  CpStatusBadge,
  type EmergencyStatusKey,
  type PriorityKey,
} from '@/shared/design-system'
import { clock, secondsSince, subTypeKey } from '../model/labels'
import { isFading, type LiveAlert } from '../model/store'
import './emergencyLive.css'

/** Unacknowledged longer than this → the elapsed timer turns amber (DESIGN_SYSTEM §6). */
export const STALE_RECEIVED_S = 60

export interface AlertQueueRowProps {
  alert: LiveAlert
  now: number
  selected: boolean
  onOpen: (id: string) => void
  onFocusRow: (id: string) => void
}

/**
 * CpAlertQueueRow (web): 32 px dense row — priority chip, branch tag, sub-type, elapsed timer,
 * status badge, KYC hint, call / signal icons. RECEIVED rows pulse until acknowledged.
 * QA 5.1 hook: each row marks `cp:alert-visible:<id>` in the Performance timeline when it first renders.
 */
export function AlertQueueRow({ alert, now, selected, onOpen, onFocusRow }: AlertQueueRowProps) {
  const { t } = useTranslation()
  const { view } = alert
  const received = view.status === 'RECEIVED'
  const elapsedS = secondsSince(view.created_at, now)
  const stale = received && elapsedS > STALE_RECEIVED_S

  useEffect(() => {
    if (typeof performance !== 'undefined' && typeof performance.mark === 'function') {
      performance.mark(`cp:alert-visible:${view.id}`)
    }
  }, [view.id])

  return (
    <li
      id={`alert-row-${view.id}`}
      role="option"
      aria-selected={selected}
      tabIndex={-1}
      data-testid="alert-row"
      data-alert-id={view.id}
      data-status={view.status}
      onClick={() => onOpen(view.id)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') onOpen(view.id)
      }}
      onFocus={() => onFocusRow(view.id)}
      className={cn(
        'cp-row-in flex h-8 cursor-pointer items-center gap-2 border-b border-border px-3 text-label',
        selected ? 'bg-primary-subtle' : 'hover:bg-surface',
        received && 'cp-pulse-ring animate-cp-pulse',
        isFading(alert, now) && 'cp-row-fading',
      )}
    >
      <CpPriorityChip priority={view.priority as PriorityKey} />
      <CpBranchTag branch={view.branch as BranchKey} />
      <span className="min-w-0 flex-1 truncate text-text">{t(subTypeKey(view.sub_type))}</span>
      {view.reporter_kyc_status !== 'VERIFIED' ? (
        <span className="rounded-xs bg-surface-sunken px-1 text-caption text-text-muted" data-testid="kyc-hint">
          {t('dispatcher.queue.kycUnverified')}
        </span>
      ) : null}
      {alert.signalLost ? (
        <WifiSlash
          size={14}
          className="text-warning"
          data-testid="row-signal-lost"
          aria-label={t('dispatcher.map.signalLost', {
            seconds: alert.signalLostSince ? secondsSince(alert.signalLostSince, now) : 0,
          })}
        />
      ) : null}
      {isCallActive(alert.call?.status) ? (
        <PhoneCall size={14} weight="fill" className="text-primary" aria-label={t('dispatcher.queue.callActive')} />
      ) : null}
      <span
        className={cn('tnum font-mono text-mono', stale ? 'text-warning' : 'text-text-muted')}
        data-testid="elapsed"
        data-stale={stale}
        title={t('dispatcher.queue.elapsed', { time: clock(elapsedS) })}
      >
        {clock(elapsedS)}
      </span>
      <CpStatusBadge kind="emergency" status={view.status as EmergencyStatusKey} />
    </li>
  )
}
