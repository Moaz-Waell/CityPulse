import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from 'zustand'
import {
  type BranchKey,
  CpBranchTag,
  CpDrawer,
  CpErrorState,
  CpPriorityChip,
  CpSkeleton,
  CpStatusBadge,
  type EmergencyStatusKey,
  type PriorityKey,
} from '@/shared/design-system'
import { isProblemError } from '@/shared/api/problem'
import { formatDateTime, shortId } from '@/shared/lib/format'
import type { AlertDetail, AlertView } from '../api/emergencyApi'
import { useAlertDetail } from '../api/queries'
import { handlerOf } from '../model/actions'
import { callStatusKey, subTypeKey } from '../model/labels'
import { createLiveStore, type LivePosition } from '../model/store'
import type { EmergencyLive } from '../model/useEmergencyLive'
import { ActionBar } from './ActionBar'
import { CallPanel } from './CallPanel'

export interface AlertDrawerProps {
  alertId: string | null
  onClose: () => void
  /** Live console: actions + call. Omitted (history) → read-only. */
  live?: EmergencyLive
  userId: string | null
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border py-2 text-body">
      <dt className="text-text-muted">{label}</dt>
      <dd className="text-end text-text">{children}</dd>
    </div>
  )
}

/**
 * Panic audio player. The parent decides when it is unavailable: a 15-min presigned URL may have
 * expired, so the first error refetches `GET /{id}` once; a second error (a clip missing from
 * storage is allowed, D7-3) shows "Audio not available" for good.
 */
function AudioBlock({ url, unavailable, onError }: { url: string | null; unavailable: boolean; onError: () => void }) {
  const { t } = useTranslation()
  if (!url || unavailable) {
    return (
      <p className="text-body text-text-muted" data-testid="audio-unavailable">
        {t('dispatcher.drawer.audioUnavailable')}
      </p>
    )
  }
  return (
    <audio
      controls
      preload="none"
      src={url}
      className="w-full"
      data-testid="audio-player"
      onError={onError}
    >
      {/* Raw panic audio from the citizen's phone: no transcript exists (C-07). */}
      <track kind="captions" />
      {t('dispatcher.drawer.audioUnavailable')}
    </audio>
  )
}

function Body({
  view,
  detail,
  live,
  userId,
  lastPosition,
  audioUnavailable,
  onAudioError,
}: {
  view: AlertView
  detail: AlertDetail | undefined
  live?: EmergencyLive
  userId: string | null
  lastPosition: LivePosition | null
  audioUnavailable: boolean
  onAudioError: () => void
}) {
  const { t } = useTranslation()
  const handler = handlerOf(view, userId)
  return (
    <div className="flex flex-col gap-4" data-testid="alert-drawer-body" data-alert-id={view.id}>
      <div className="flex flex-wrap items-center gap-2">
        <CpPriorityChip priority={view.priority as PriorityKey} />
        <CpBranchTag branch={view.branch as BranchKey} />
        <CpStatusBadge kind="emergency" status={view.status as EmergencyStatusKey} />
        {view.reporter_kyc_status !== 'VERIFIED' ? (
          <span className="rounded-xs bg-surface-sunken px-1 text-caption text-text-muted">
            {t('dispatcher.queue.kycUnverified')}
          </span>
        ) : null}
      </div>
      <p className="text-h3 text-text">{t(subTypeKey(view.sub_type))}</p>
      {live ? (
        <ActionBar
          view={view}
          userId={userId}
          onView={(v) => live.store.getState().applyView(v, Date.now())}
          onReload={live.reloadAlert}
        />
      ) : (
        <p className="text-caption text-text-muted">{t('dispatcher.drawer.readOnly')}</p>
      )}
      {live ? <CallPanel live={live} view={view} /> : null}
      <dl>
        <Row label={t('dispatcher.drawer.handledBy')}>
          <span data-testid="handled-by">
            {handler === 'you'
              ? t('dispatcher.drawer.handledByYou')
              : handler === 'other'
                ? t('dispatcher.drawer.handledByOther')
                : t('dispatcher.drawer.unhandled')}
          </span>
        </Row>
        <Row label={t('dispatcher.drawer.location')}>
          <span dir="ltr" className="font-mono text-mono tnum">
            {view.location.lat.toFixed(5)}, {view.location.lng.toFixed(5)}
            {view.accuracy_m !== null ? ` ${t('dispatcher.drawer.accuracy', { meters: Math.round(view.accuracy_m) })}` : ''}
          </span>
        </Row>
        {lastPosition ? (
          <Row label={t('dispatcher.drawer.lastPosition', { time: '' }).trim()}>
            <span className="tnum">{formatDateTime(lastPosition.ts)}</span>
          </Row>
        ) : null}
        <Row label={t('dispatcher.history.created')}>
          <span className="tnum">{formatDateTime(view.created_at)}</span>
        </Row>
      </dl>
      <section aria-label={t('dispatcher.drawer.audio')}>
        <h3 className="mb-2 text-label text-text">{t('dispatcher.drawer.audio')}</h3>
        {detail ? (
          <AudioBlock url={detail.audio_url} unavailable={audioUnavailable} onError={onAudioError} />
        ) : (
          <CpSkeleton className="h-8 w-full" />
        )}
      </section>
      <section aria-label={t('dispatcher.drawer.timeline')}>
        <h3 className="mb-2 text-label text-text">{t('dispatcher.drawer.timeline')}</h3>
        {detail && detail.history.length > 0 ? (
          <ol className="flex flex-col gap-1" data-testid="timeline">
            {detail.history.map((h) => (
              <li key={`${h.to_status}-${h.changed_at}`} className="flex items-center justify-between gap-2 text-body">
                <CpStatusBadge kind="emergency" status={h.to_status as EmergencyStatusKey} />
                <span className="tnum text-caption text-text-muted">{formatDateTime(h.changed_at)}</span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-caption text-text-muted">{t('dispatcher.drawer.timelineEmpty')}</p>
        )}
      </section>
      <section aria-label={t('dispatcher.drawer.calls')}>
        <h3 className="mb-2 text-label text-text">{t('dispatcher.drawer.calls')}</h3>
        {detail && detail.calls.length > 0 ? (
          <ul className="flex flex-col gap-1" data-testid="calls">
            {detail.calls.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-2 text-body">
                <span>{t(callStatusKey(c.status), { time: '' }).trim()}</span>
                <span className="tnum text-caption text-text-muted">
                  {formatDateTime(c.requested_at)}
                  {c.duration_sec !== null ? ` · ${t('dispatcher.drawer.duration', { seconds: c.duration_sec })}` : ''}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-caption text-text-muted" data-testid="calls-empty">
            {t('dispatcher.drawer.callsEmpty')}
          </p>
        )}
      </section>
    </div>
  )
}

/**
 * Alert drawer (R5, R8): live view from the store when present (fresher than `GET /{id}`), with
 * history, calls and panic audio from `GET /{id}`. Read-only when opened from History.
 */
export function AlertDrawer({ alertId, onClose, live, userId }: AlertDrawerProps) {
  const { t } = useTranslation()
  const query = useAlertDetail(alertId)
  // History has no live store: read from an empty one so the hooks stay unconditional.
  const [emptyStore] = useState(createLiveStore)
  const liveAlert = useStore(live?.store ?? emptyStore, (s) => (alertId ? s.alerts[alertId] : undefined))
  const view = liveAlert?.view ?? query.data?.alert ?? null
  const retryable = isProblemError(query.error) && query.error.retryable
  // Audio errors per opened alert: one refetch for a fresh presigned URL, then give up.
  const [audio, setAudio] = useState({ id: null as string | null, refetched: false, failed: false })
  const audioNow = audio.id === alertId ? audio : { id: alertId, refetched: false, failed: false }
  const onAudioError = () => {
    if (!audioNow.refetched) {
      setAudio({ id: alertId, refetched: true, failed: false })
      void query.refetch()
    } else {
      setAudio({ id: alertId, refetched: true, failed: true })
    }
  }
  return (
    <CpDrawer
      open={alertId !== null}
      onOpenChange={(open) => !open && onClose()}
      title={t('dispatcher.drawer.title', { id: alertId ? shortId(alertId) : '' })}
    >
      {view ? (
        <Body
          view={view}
          detail={query.data}
          live={live}
          userId={userId}
          lastPosition={liveAlert?.lastPosition ?? null}
          audioUnavailable={audioNow.failed}
          onAudioError={onAudioError}
        />
      ) : query.isError ? (
        <CpErrorState
          title={t('dispatcher.problem.generic')}
          onRetry={retryable ? () => void query.refetch() : undefined}
        />
      ) : (
        <CpSkeleton className="h-20 w-full" />
      )}
    </CpDrawer>
  )
}
