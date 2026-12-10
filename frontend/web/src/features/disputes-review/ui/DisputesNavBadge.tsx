import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { ticketRef } from '@/entities/ticket'
import { cssVar, TICKET_STATUS_STYLES, toast } from '@/shared/design-system'
import { useOpenDisputesPoll } from '../api/queries'
import { badgeText, takeNewDisputes } from '../model/badge'

const DISPUTED = TICKET_STATUS_STYLES.DISPUTED_ESCALATED

/**
 * Count of OPEN disputes on the "Disputes" nav item (R7, D-M3-31) and a toast when a new dispute
 * id appears after the first load. Mount it only for a MANAGER; remount (key) per user so the
 * "seen" ids start fresh after a sign-in.
 */
export function DisputesNavBadge({ enabled }: { enabled: boolean }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const poll = useOpenDisputesPoll(enabled)
  const seen = useRef<Set<string> | null>(null)
  const items = poll.data?.items

  useEffect(() => {
    if (!items) return
    const [newest] = takeNewDisputes(seen, items)
    if (!newest) return
    toast({
      tone: 'info',
      title: t('disputes.badge.newDispute', { ref: ticketRef(newest.ticket_id) }),
      action: { label: t('disputes.badge.review'), onClick: () => void navigate('/disputes') },
    })
  }, [items, navigate, t])

  const count = items?.length ?? 0
  const text = badgeText(count)
  if (!enabled || text === null) return null
  return (
    <span
      data-testid="nav-disputes-badge"
      role="status"
      aria-label={count === 1 ? t('disputes.badge.labelOne') : t('disputes.badge.label', { count })}
      className="inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-caption tnum"
      // Disputed is orange (DESIGN_SYSTEM §3.1): the badge uses the DISPUTED_ESCALATED token pair.
      style={{ color: cssVar(DISPUTED.fg), backgroundColor: cssVar(DISPUTED.bg) }}
    >
      {text}
    </span>
  )
}
