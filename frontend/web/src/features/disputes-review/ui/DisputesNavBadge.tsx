import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { ticketRef } from '@/entities/ticket'
import { cssVar, TICKET_STATUS_STYLES, toast } from '@/shared/design-system'
import { useOpenDisputesPoll } from '../api/queries'
import { badgeText, takeNewDisputes } from '../model/badge'

const DISPUTED = TICKET_STATUS_STYLES.DISPUTED_ESCALATED

const isListQuery = (q: { queryKey: readonly unknown[] }) => (q.queryKey[2] as { scope?: string } | undefined)?.scope === 'list'

/**
 * Count of OPEN disputes on the "Disputes" nav item (R7, D-M3-31) and a toast when a new dispute
 * id appears after the first load. Mount it only for a MANAGER; remount (key) per user so the
 * "seen" ids start fresh after a sign-in.
 */
export function DisputesNavBadge({ enabled }: { enabled: boolean }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const poll = useOpenDisputesPoll(enabled)
  const seen = useRef<Set<string> | null>(null)
  const items = poll.data?.items

  useEffect(() => {
    if (!items) return
    const [newest] = takeNewDisputes(seen, items)
    if (!newest) return
    // Bring the new card into an open disputes list (the list itself does not poll: every refetch
    // re-signs the photo URLs, so it refetches only when something new arrived).
    void queryClient.invalidateQueries({ queryKey: ['civic', 'disputes'], predicate: isListQuery })
    toast({
      tone: 'info',
      title: t('disputes.badge.newDispute', { ref: ticketRef(newest.ticket_id) }),
      action: { label: t('disputes.badge.review'), onClick: () => void navigate('/disputes') },
    })
  }, [items, navigate, queryClient, t])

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
