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
 * CpAlertQueueRow (web): two-line 48 px row (architect decision, P4-04 live check) — line 1 priority
 * chip, branch tag, elapsed timer, status badge; line 2 sub-type, KYC hint, call / signal icons. RECEIVED rows pulse until acknowledged.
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
        'cp-row-in flex h-12 cursor-pointer flex-col justify-center gap-0.5 border-b border-border px-3 text-label',
        selected ? 'bg-primary-subtle' : 'hover:bg-surface',
        received && 'cp-row-pulse cp-pulse-ring',
        isFading(alert, now) && 'cp-row-fading',
      )}
    >
      {/* Line 1: what and how urgent. The status badge never shrinks; only the branch label may
          ellipsize (e.g. "Firefighters" + "Unit dispatched" in the 320 px rail). */}
      <div className="flex min-w-0 items-center gap-2" data-testid="row-line-1">
        <CpPriorityChip priority={view.priority as PriorityKey} className="shrink-0" />
        <CpBranchTag branch={view.branch as BranchKey} className="min-w-0" />
        <span
          className={cn('ms-auto shrink-0 tnum font-mono text-mono', stale ? 'text-warning' : 'text-text-muted')}
          data-testid="elapsed"
          data-stale={stale}
          title={t('dispatcher.queue.elapsed', { time: clock(elapsedS) })}
        >
          {clock(elapsedS)}
        </span>
        <CpStatusBadge kind="emergency" status={view.status as EmergencyStatusKey} className="shrink-0" />
      </div>
      {/* Line 2: sub-type (ellipsis if long), KYC hint, signal-lost and call icons. */}
      <div className="flex min-w-0 items-center gap-2" data-testid="row-line-2">
        <span className="min-w-0 flex-1 truncate text-text">{t(subTypeKey(view.sub_type))}</span>
        {view.reporter_kyc_status !== 'VERIFIED' ? (
          <span
            className="shrink-0 whitespace-nowrap rounded-xs bg-surface-sunken px-1 text-caption text-text-muted"
            data-testid="kyc-hint"
          >
            {t('dispatcher.queue.kycUnverified')}
          </span>
        ) : null}
        {alert.signalLost ? (
          <WifiSlash
            size={14}
            className="shrink-0 text-warning"
            data-testid="row-signal-lost"
            aria-label={t('dispatcher.map.signalLost', {
              seconds: alert.signalLostSince ? secondsSince(alert.signalLostSince, now) : 0,
            })}
          />
        ) : null}
        {isCallActive(alert.call?.status) ? (
          <PhoneCall
            size={14}
            weight="fill"
            className="shrink-0 text-primary"
            aria-label={t('dispatcher.queue.callActive')}
          />
        ) : null}
      </div>
    </li>
  )
}
