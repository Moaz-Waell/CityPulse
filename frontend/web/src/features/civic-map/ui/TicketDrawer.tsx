import { ArrowRight, Copy, ImageBroken } from '@phosphor-icons/react'
import { type ReactNode, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ticketRef } from '@/entities/ticket'
import { isProblemError } from '@/shared/api/problem'
import {
  CpDialog,
  CpDrawer,
  CpErrorState,
  CpSkeleton,
  CpStatusBadge,
} from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import { formatLatLng } from '@/shared/lib/geo'
import type { TicketDetail, TicketHistoryEntry, TicketPhoto } from '../api/civicApi'
import { useTicketDetail } from '../api/queries'

export interface TicketDrawerProps {
  /** The `ticket=` URL param; null = closed. */
  ticketId: string | null
  /** Esc, the close button and the overlay call this with null (removes `ticket=`). */
  onClose: () => void
  categoryName: (id: number) => string
  zoneLabel: (id: number | null) => string
  /** Slot for the triage actions (P5-05); rendered in the drawer footer when given. */
  actions?: (ticket: TicketDetail) => ReactNode
}

/**
 * Ticket detail (R6): facts, presigned photos (refetched once if an image fails, e.g. expired
 * after 15 min), status history. Shows no phone number or reporter id.
 */
export function TicketDrawer({ ticketId, onClose, categoryName, zoneLabel, actions }: TicketDrawerProps) {
  const { t } = useTranslation()
  const query = useTicketDetail(ticketId)
  const ticket = query.data
  const footer = ticket && actions ? actions(ticket) : undefined

  return (
    <CpDrawer
      open={ticketId !== null}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title={ticketId ? ticketRef(ticketId) : ''}
      footer={footer}
    >
      {query.isPending ? (
        <div className="flex flex-col gap-3" aria-busy="true">
          <span className="sr-only">{t('civic.drawer.loading')}</span>
          <CpSkeleton className="h-6 w-32" />
          <CpSkeleton className="h-40 w-full" />
        </div>
      ) : query.isError ? (
        <CpErrorState
          title={isProblemError(query.error) ? query.error.title : t('common.tryAgain')}
          description={isProblemError(query.error) ? query.error.detail : undefined}
          onRetry={isProblemError(query.error) && query.error.retryable ? () => void query.refetch() : undefined}
        />
      ) : ticket ? (
        <TicketDetailBody
          // Remount per ticket so the "refetched once" guard starts fresh for every ticket.
          key={ticket.id}
          ticket={ticket}
          categoryName={categoryName}
          zoneLabel={zoneLabel}
          refetch={() => void query.refetch()}
        />
      ) : null}
    </CpDrawer>
  )
}

interface BodyProps {
  ticket: TicketDetail
  categoryName: (id: number) => string
  zoneLabel: (id: number | null) => string
  refetch: () => void
}

function TicketDetailBody({ ticket, categoryName, zoneLabel, refetch }: BodyProps) {
  const { t, i18n } = useTranslation()
  const [copied, setCopied] = useState(false)
  const when = (iso: string | null) => (iso ? formatDateTime(iso, i18n.language) : t('civic.drawer.notYet'))
  const coords = formatLatLng(ticket.location)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(coords)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  const facts: [string, ReactNode][] = [
    [t('civic.drawer.category'), categoryName(ticket.category_id)],
    [t('civic.drawer.severity'), t(`civic.severity.${ticket.severity}`, { defaultValue: ticket.severity })],
    [t('civic.drawer.upvotes'), <span className="tnum">{ticket.upvote_count}</span>],
    [t('civic.drawer.zone'), ticket.zone_id === null ? t('civic.drawer.noZone') : zoneLabel(ticket.zone_id)],
    [
      t('civic.drawer.coordinates'),
      <span className="inline-flex items-center gap-2">
        <span dir="ltr" className="font-mono text-mono tnum">{coords}</span>
        <button
          type="button"
          onClick={() => void copy()}
          aria-label={t('civic.drawer.copy')}
          className="inline-flex h-6 w-6 items-center justify-center rounded-xs text-text-muted hover:bg-surface-sunken"
        >
          <Copy size={14} aria-hidden />
        </button>
        <span role="status" className="text-caption text-text-muted">
          {copied ? t('civic.drawer.copied') : ''}
        </span>
      </span>,
    ],
    [t('civic.drawer.landmark'), ticket.landmark_text ?? t('civic.drawer.noLandmark')],
    [t('civic.drawer.created'), when(ticket.created_at)],
    [t('civic.drawer.updated'), when(ticket.updated_at)],
    [t('civic.drawer.resolved'), when(ticket.resolved_at)],
    [t('civic.drawer.closed'), when(ticket.closed_at)],
  ]

  return (
    <div className="flex flex-col gap-6">
      <div>
        <CpStatusBadge kind="ticket" status={ticket.status} />
      </div>

      <section aria-labelledby="civic-drawer-details">
        <h3 id="civic-drawer-details" className="sr-only">
          {t('civic.drawer.details')}
        </h3>
        <dl className="grid grid-cols-3 gap-x-3 gap-y-2 text-body">
          {facts.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-caption text-text-muted">{label}</dt>
              <dd className="col-span-2 text-text">{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <PhotoGrid ticket={ticket} onImageError={refetch} />

      <HistoryTimeline history={ticket.history} />
    </div>
  )
}

/** Photos load straight from storage (presigned GET, 15 min). One refetch per ticket on error. */
export function PhotoGrid({ ticket, onImageError }: { ticket: TicketDetail; onImageError: () => void }) {
  const { t } = useTranslation()
  const refetched = useRef(false)
  // Failures are keyed by URL, so the fresh URLs from the refetch get a new try automatically.
  const [failed, setFailed] = useState<ReadonlySet<string>>(new Set())
  const [open, setOpen] = useState<number | null>(null)
  const ref = ticketRef(ticket.id)

  const handleError = (photo: TicketPhoto) => {
    if (!refetched.current) {
      refetched.current = true
      onImageError()
      return
    }
    setFailed((s) => new Set(s).add(photo.url))
  }

  const alt = (photo: TicketPhoto, n: number) =>
    t('civic.drawer.photoAlt', { type: t(`civic.mediaType.${photo.media_type}`), n, ref })

  const current = open === null ? undefined : ticket.photos[open]

  return (
    <section aria-labelledby="civic-drawer-photos" className="flex flex-col gap-2">
      <h3 id="civic-drawer-photos" className="text-h3 text-text">
        {t('civic.drawer.photos')}
      </h3>
      {ticket.photos.length === 0 ? (
        <p className="text-body text-text-muted">{t('civic.drawer.noPhotos')}</p>
      ) : (
        <ul className="grid grid-cols-3 gap-2">
          {ticket.photos.map((photo, i) => (
            <li key={photo.id}>
              {failed.has(photo.url) ? (
                <div
                  className="flex aspect-square flex-col items-center justify-center gap-1 rounded-sm bg-surface-sunken p-2 text-center text-caption text-text-muted"
                  title={t('civic.drawer.photoFailed')}
                >
                  <ImageBroken size={24} aria-hidden />
                  <span className="sr-only">{t('civic.drawer.photoFailed')}</span>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setOpen(i)}
                  aria-label={t('civic.drawer.openPhoto', { n: i + 1 })}
                  className="block w-full overflow-hidden rounded-sm border border-border"
                >
                  <img
                    src={photo.url}
                    alt={alt(photo, i + 1)}
                    loading="lazy"
                    onError={() => handleError(photo)}
                    className="aspect-square w-full object-cover"
                  />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <CpDialog
        open={current !== undefined}
        onOpenChange={(o) => {
          if (!o) setOpen(null)
        }}
        title={t('civic.drawer.photoTitle', { n: (open ?? 0) + 1, count: ticket.photos.length })}
        className="max-w-console"
      >
        {current ? (
          <img
            src={current.url}
            alt={alt(current, (open ?? 0) + 1)}
            onError={() => handleError(current)}
            className="max-h-screen w-full rounded-sm object-contain"
          />
        ) : null}
      </CpDialog>
    </section>
  )
}

/** Status history, oldest first: from → to, actor role, reason, time. */
export function HistoryTimeline({ history }: { history: readonly TicketHistoryEntry[] }) {
  const { t, i18n } = useTranslation()
  return (
    <section aria-labelledby="civic-drawer-history" className="flex flex-col gap-2">
      <h3 id="civic-drawer-history" className="text-h3 text-text">
        {t('civic.drawer.history')}
      </h3>
      <ol className="flex flex-col gap-3 border-s border-border ps-4">
        {history.map((h, i) => (
          <li key={`${h.changed_at}-${i}`} className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              {h.from_status ? (
                <>
                  <CpStatusBadge kind="ticket" status={h.from_status} />
                  <ArrowRight size={12} className="text-text-muted rtl:rotate-180" aria-hidden />
                </>
              ) : (
                <span className="text-label text-text-muted">{t('civic.drawer.created_event')}</span>
              )}
              <CpStatusBadge kind="ticket" status={h.to_status} />
            </div>
            <p className="text-caption text-text-muted">
              <time dateTime={h.changed_at}>{formatDateTime(h.changed_at, i18n.language)}</time>
              {' · '}
              {t('civic.drawer.by', { role: t(`civic.roles.${h.actor_role}`, { defaultValue: h.actor_role }) })}
            </p>
            {h.reason ? <p className="text-body text-text">{h.reason}</p> : null}
          </li>
        ))}
      </ol>
    </section>
  )
}
