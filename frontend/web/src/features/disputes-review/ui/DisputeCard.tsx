import { Scales } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ageParts, categoryLabel, ticketRef } from '@/entities/ticket'
import { CpBeforeAfter, type CpBeforeAfterPhoto, CpButton, CpStatusBadge } from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import type { Category, CrewOut, DisputeItem, DisputePhoto } from '../api/disputesApi'
import { DecisionDialog } from './DecisionDialog'

export interface DisputeCardProps {
  dispute: DisputeItem
  categories: readonly Category[] | undefined
  crews: readonly CrewOut[] | undefined
  /** List-level "refetch once" for expired photo URLs; see `CpBeforeAfter.onImageError`. */
  onImageError: () => boolean
}

const toPhotos = (photos: readonly DisputePhoto[]): CpBeforeAfterPhoto[] =>
  photos.map((p) => ({ id: p.id, url: p.url, time: p.captured_at ?? p.created_at }))

/**
 * One dispute (R5): ref, category, crew, the citizen's reason (plain text), age, the ticket's
 * status badge and the 3 photo panes; "Decide" opens the decision dialog for an OPEN dispute.
 */
export function DisputeCard({ dispute, categories, crews, onImageError }: DisputeCardProps) {
  const { t, i18n } = useTranslation()
  const [deciding, setDeciding] = useState(false)
  const ref = ticketRef(dispute.ticket_id)
  const crew = crews?.find((c) => c.id === dispute.crew_id)?.name ?? t('disputes.card.unknownCrew', { id: dispute.crew_id })
  const age = ageParts(dispute.created_at)
  const titleId = `dispute-${dispute.id}-title`

  return (
    <article
      data-testid={`dispute-card-${dispute.id}`}
      aria-labelledby={titleId}
      className="flex flex-col gap-4 rounded-md border border-border bg-surface p-4"
    >
      <header className="flex flex-wrap items-center gap-3">
        <h2 id={titleId} className="text-h3 text-text">
          <span className="sr-only">{t('disputes.card.title', { ref })}</span>
          <span aria-hidden className="font-mono text-mono tnum">
            {ref}
          </span>
        </h2>
        <span className="text-body text-text">{categoryLabel(t, categories, dispute.ticket.category_id)}</span>
        <CpStatusBadge kind="ticket" status={dispute.ticket.status} />
        <span className="text-caption text-text-muted">
          {t('disputes.card.crew')}: <span className="text-text">{crew}</span>
        </span>
        <time
          dateTime={dispute.created_at}
          title={formatDateTime(dispute.created_at, i18n.language)}
          className="ms-auto text-caption text-text-muted tnum"
        >
          {t('disputes.card.disputed', { age: t(`triage.age.${age.unit}`, { n: age.n }) })}
        </time>
      </header>

      <figure className="flex flex-col gap-1">
        <figcaption className="text-caption text-text-muted">{t('disputes.card.reason')}</figcaption>
        {/* Citizen text: rendered as a text node only (never as HTML). */}
        <blockquote dir="auto" className="border-s-2 border-border-strong ps-3 text-body text-text">
          {dispute.reason}
        </blockquote>
      </figure>

      <CpBeforeAfter
        panes={[
          { key: 'before', label: t('disputes.panes.before'), photos: toPhotos(dispute.photos.before) },
          { key: 'after', label: t('disputes.panes.after'), photos: toPhotos(dispute.photos.after) },
          {
            key: 'dispute',
            label: t('disputes.panes.dispute'),
            photos: toPhotos(dispute.photos.dispute ? [dispute.photos.dispute] : []),
            disputed: true,
          },
        ]}
        missing={t('disputes.panes.missing')}
        alt={(pane, n) => t('disputes.panes.alt', { pane, n })}
        open={(pane, n) => t('disputes.panes.open', { pane, n })}
        onImageError={onImageError}
      />

      {dispute.status === 'OPEN' ? (
        <div className="flex justify-end">
          <CpButton icon={Scales} size="dense" data-testid={`dispute-decide-${dispute.id}`} onClick={() => setDeciding(true)}>
            {t('disputes.card.decide')}
          </CpButton>
        </div>
      ) : dispute.decision_reason ? (
        <p className="text-body text-text">
          <span className="text-caption text-text-muted">{t('disputes.card.decision')}: </span>
          <bdi dir="auto">{dispute.decision_reason}</bdi>
        </p>
      ) : null}

      {deciding ? <DecisionDialog dispute={dispute} open={deciding} onOpenChange={setDeciding} /> : null}
    </article>
  )
}
