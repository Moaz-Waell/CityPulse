import { ArrowRight, ArrowsClockwise, Funnel, ImageBroken, MapPin, UserPlus, XCircle } from '@phosphor-icons/react'
import { type ReactNode, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Marker } from 'react-map-gl/maplibre'
import { allowedTicketActions, type TicketAction, ticketRef } from '@/entities/ticket'
import { isProblemError } from '@/shared/api/problem'
import {
  CpButton,
  CpDialog,
  CpDrawer,
  CpErrorState,
  CpMapContainer,
  CpSkeleton,
  CpStatusBadge,
} from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import { useCrews, useTriageTicket } from '../api/queries'
import type { Category, TicketDetail, TicketHistoryEntry, TicketPhoto, Zone } from '../api/triageApi'
import { categoryLabel, zoneLabel } from '../model/labels'
import { AssignDialog } from './AssignDialog'
import { RejectDialog } from './RejectDialog'
import { TriageDialog } from './TriageDialog'

export interface TriageDrawerProps {
  ticketId: string | null
  onClose: () => void
  categories: readonly Category[] | undefined
  zones: readonly Zone[] | undefined
}

const ACTION_UI: Record<TicketAction, { key: string; icon: typeof Funnel; variant: 'primary' | 'secondary' | 'danger' }> = {
  TRIAGE: { key: 'triage.actions.triage', icon: Funnel, variant: 'secondary' },
  REJECT: { key: 'triage.actions.reject', icon: XCircle, variant: 'danger' },
  ASSIGN: { key: 'triage.actions.assign', icon: UserPlus, variant: 'primary' },
  REASSIGN: { key: 'triage.actions.reassign', icon: ArrowsClockwise, variant: 'primary' },
}

/**
 * Ticket detail for triage (R1): facts, a small map, photos (one refetch on an image error, then
 * "Photo not available"), history, and the actions its status allows (entities, SAD Table 1.3).
 */
export function TriageDrawer({ ticketId, onClose, categories, zones }: TriageDrawerProps) {
  const { t } = useTranslation()
  const query = useTriageTicket(ticketId)
  const ticket = query.data
  const [dialog, setDialog] = useState<TicketAction | null>(null)
  const actions = ticket ? allowedTicketActions(ticket.status) : []

  const footer =
    ticket && actions.length > 0 ? (
      <>
        {actions.map((action) => {
          const ui = ACTION_UI[action]
          return (
            <CpButton
              key={action}
              variant={ui.variant}
              size="dense"
              icon={ui.icon}
              data-testid={`triage-action-${action.toLowerCase()}`}
              onClick={() => setDialog(action)}
            >
              {t(ui.key)}
            </CpButton>
          )
        })}
      </>
    ) : undefined

  const dialogProps = (action: TicketAction) => ({
    open: dialog === action,
    onOpenChange: (open: boolean) => setDialog(open ? action : null),
  })

  return (
    <CpDrawer
      open={ticketId !== null}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title={ticketId ? ticketRef(ticketId) : ''}
      footer={footer}
    >
      <div data-testid="triage-drawer">
        {query.isPending ? (
          <div className="flex flex-col gap-3" aria-busy="true">
            <span className="sr-only">{t('triage.drawer.loading')}</span>
            <CpSkeleton className="h-6 w-20" />
            <CpSkeleton className="aspect-video w-full" />
          </div>
        ) : query.isError ? (
          <CpErrorState
            title={isProblemError(query.error) ? query.error.title : t('triage.problems.generic')}
            description={isProblemError(query.error) ? query.error.detail : undefined}
            onRetry={isProblemError(query.error) && query.error.retryable ? () => void query.refetch() : undefined}
          />
        ) : ticket ? (
          <DrawerBody
            key={ticket.id}
            ticket={ticket}
            categories={categories}
            zones={zones}
            refetch={() => void query.refetch()}
            noActions={actions.length === 0}
          />
        ) : null}
        {/* Mounted only while open, so every dialog starts from the ticket's current values. */}
        {ticket && dialog === 'TRIAGE' ? <TriageDialog ticket={ticket} {...dialogProps('TRIAGE')} /> : null}
        {ticket && dialog === 'REJECT' ? <RejectDialog ticket={ticket} {...dialogProps('REJECT')} /> : null}
        {ticket && (dialog === 'ASSIGN' || dialog === 'REASSIGN') ? (
          <AssignDialog ticket={ticket} categories={categories} zones={zones} {...dialogProps(dialog)} />
        ) : null}
      </div>
    </CpDrawer>
  )
}

interface BodyProps {
  ticket: TicketDetail
  categories: readonly Category[] | undefined
  zones: readonly Zone[] | undefined
  refetch: () => void
  noActions: boolean
}

function DrawerBody({ ticket, categories, zones, refetch, noActions }: BodyProps) {
  const { t, i18n } = useTranslation()
  const current = ticket.work_order?.status === 'ACTIVE' ? ticket.work_order : null
  const crews = useCrews(current !== null)
  const crewName = current ? (crews.data?.find((c) => c.id === current.crew_id)?.name ?? `#${current.crew_id}`) : null

  // Third item: free text typed by a person, shown in its own direction (RTL-safe).
  const facts: [string, ReactNode, 'auto'?][] = [
    [t('triage.drawer.category'), categoryLabel(t, categories, ticket.category_id)],
    [t('triage.drawer.severity'), t(`civic.severity.${ticket.severity}`, { defaultValue: ticket.severity })],
    [t('triage.drawer.upvotes'), <span className="tnum">{ticket.upvote_count}</span>],
    [t('triage.drawer.zone'), zoneLabel(t, zones, ticket.zone_id)],
    [t('triage.drawer.landmark'), ticket.landmark_text ?? t('triage.drawer.noLandmark'), 'auto'],
    [t('triage.drawer.created'), formatDateTime(ticket.created_at, i18n.language)],
    [t('triage.drawer.currentCrew'), crewName ?? t('triage.drawer.noCrew')],
  ]

  return (
    <div className="flex flex-col gap-6">
      <div>
        <CpStatusBadge kind="ticket" status={ticket.status} />
      </div>
      <dl className="grid grid-cols-3 gap-x-3 gap-y-2 text-body">
        {facts.map(([label, value, dir]) => (
          <div key={label} className="contents">
            <dt className="text-caption text-text-muted">{label}</dt>
            <dd dir={dir} className="col-span-2 text-text">
              {value}
            </dd>
          </div>
        ))}
      </dl>
      <section aria-label={t('triage.drawer.location')} className="aspect-video overflow-hidden rounded-md border border-border">
        <CpMapContainer
          initialViewState={{ latitude: ticket.location.lat, longitude: ticket.location.lng, zoom: 15 }}
        >
          <Marker latitude={ticket.location.lat} longitude={ticket.location.lng} anchor="bottom">
            <MapPin size={32} weight="fill" className="text-primary" aria-hidden />
          </Marker>
        </CpMapContainer>
      </section>
      <PhotoGrid ticket={ticket} onImageError={refetch} />
      <History history={ticket.history} />
      {noActions ? <p className="text-caption text-text-muted">{t('triage.drawer.noActions')}</p> : null}
    </div>
  )
}

/** Presigned photos; one refetch per ticket on the first error, then "Photo not available". */
function PhotoGrid({ ticket, onImageError }: { ticket: TicketDetail; onImageError: () => void }) {
  const { t } = useTranslation()
  const refetched = useRef(false)
  const [failed, setFailed] = useState<ReadonlySet<string>>(new Set())
  const [open, setOpen] = useState<number | null>(null)
  const ref = ticketRef(ticket.id)
  const current = open === null ? undefined : ticket.photos[open]

  const handleError = (photo: TicketPhoto) => {
    if (!refetched.current) {
      refetched.current = true
      onImageError()
      return
    }
    setFailed((s) => new Set(s).add(photo.url))
  }

  return (
    <section aria-labelledby="triage-drawer-photos" className="flex flex-col gap-2">
      <h3 id="triage-drawer-photos" className="text-h3 text-text">
        {t('triage.drawer.photos')}
      </h3>
      {ticket.photos.length === 0 ? (
        <p className="text-body text-text-muted">{t('triage.drawer.noPhotos')}</p>
      ) : (
        <ul className="grid grid-cols-3 gap-2">
          {ticket.photos.map((photo, i) => (
            <li key={photo.id}>
              {failed.has(photo.url) ? (
                <div className="flex aspect-square flex-col items-center justify-center gap-1 rounded-sm bg-surface-sunken p-2 text-center text-caption text-text-muted">
                  <ImageBroken size={24} aria-hidden />
                  <span>{t('triage.drawer.photoMissing')}</span>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setOpen(i)}
                  aria-label={t('triage.drawer.openPhoto', { n: i + 1 })}
                  className="block w-full overflow-hidden rounded-sm border border-border"
                >
                  <img
                    src={photo.url}
                    alt={t('triage.drawer.photoAlt', { n: i + 1, ref })}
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
        title={t('triage.drawer.photoTitle', { n: (open ?? 0) + 1, count: ticket.photos.length })}
        className="max-w-console"
      >
        {current ? (
          <img
            src={current.url}
            alt={t('triage.drawer.photoAlt', { n: (open ?? 0) + 1, ref })}
            onError={() => handleError(current)}
            className="max-h-screen w-full rounded-sm object-contain"
          />
        ) : null}
      </CpDialog>
    </section>
  )
}

function History({ history }: { history: readonly TicketHistoryEntry[] }) {
  const { t, i18n } = useTranslation()
  return (
    <section aria-labelledby="triage-drawer-history" className="flex flex-col gap-2">
      <h3 id="triage-drawer-history" className="text-h3 text-text">
        {t('triage.drawer.history')}
      </h3>
      <ol className="flex flex-col gap-3 border-s border-border ps-4">
        {history.map((h, i) => (
          <li key={`${h.changed_at}-${i}`} className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              {h.from_status ? (
                <>
                  <CpStatusBadge kind="ticket" status={h.from_status} />
                  <ArrowRight size={12} className="text-text-muted" aria-hidden />
                </>
              ) : (
                <span className="text-label text-text-muted">{t('triage.drawer.reported')}</span>
              )}
              <CpStatusBadge kind="ticket" status={h.to_status} />
            </div>
            <p className="text-caption text-text-muted">
              <time dateTime={h.changed_at}>{formatDateTime(h.changed_at, i18n.language)}</time>
              {' · '}
              {t('triage.drawer.by', { role: t(`civic.roles.${h.actor_role}`, { defaultValue: h.actor_role }) })}
            </p>
            {h.reason ? (
              <p dir="auto" className="text-body text-text">
                {h.reason}
              </p>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  )
}
