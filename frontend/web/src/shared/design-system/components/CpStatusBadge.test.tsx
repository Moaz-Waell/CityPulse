import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import en from '@/shared/i18n/en.json'
import { EMERGENCY_STATUS_STYLES, RECEIPT_STATUS_STYLES, TICKET_STATUS_STYLES } from '../statusVocabulary'
import { CpStatusBadge } from './CpStatusBadge'

const slug = (s: string) => s.toLowerCase().replaceAll('_', '-')

describe('CpStatusBadge', () => {
  it('covers 12 civic, 7 emergency and 4 receipt states', () => {
    expect(Object.keys(TICKET_STATUS_STYLES)).toHaveLength(12)
    expect(Object.keys(EMERGENCY_STATUS_STYLES)).toHaveLength(7)
    expect(Object.keys(RECEIPT_STATUS_STYLES)).toHaveLength(4)
  })

  it.each(Object.keys(TICKET_STATUS_STYLES) as (keyof typeof TICKET_STATUS_STYLES)[])(
    'ticket %s: icon + label + token colours',
    (status) => {
      render(<CpStatusBadge kind="ticket" status={status} />)
      const badge = screen.getByText(en.status.ticket[status])
      expect(badge.querySelector('svg')).not.toBeNull()
      expect(badge.style.color).toBe(`var(--cp-status-ticket-${slug(status)}-fg)`)
      expect(badge.style.backgroundColor).toBe(`var(--cp-status-ticket-${slug(status)}-bg)`)
    },
  )

  it.each(Object.keys(EMERGENCY_STATUS_STYLES) as (keyof typeof EMERGENCY_STATUS_STYLES)[])(
    'emergency %s: icon + label + token colours',
    (status) => {
      render(<CpStatusBadge kind="emergency" status={status} />)
      const badge = screen.getByText(en.status.emergency[status])
      expect(badge.querySelector('svg')).not.toBeNull()
      expect(badge.style.color).toBe(`var(--cp-status-emergency-${slug(status)}-fg)`)
    },
  )

  it.each(Object.keys(RECEIPT_STATUS_STYLES) as (keyof typeof RECEIPT_STATUS_STYLES)[])('receipt %s label', (status) => {
    render(<CpStatusBadge kind="receipt" status={status} />)
    expect(screen.getByText(en.status.receipt[status]).style.backgroundColor).toBe(
      `var(--cp-status-receipt-${slug(status)}-bg)`,
    )
  })

  it('pulses only for RECEIVED', () => {
    render(
      <>
        <CpStatusBadge kind="emergency" status="RECEIVED" />
        <CpStatusBadge kind="emergency" status="ACKNOWLEDGED" />
      </>,
    )
    expect(screen.getByText('New alert')).toHaveClass('animate-cp-pulse')
    expect(screen.getByText('Acknowledged')).not.toHaveClass('animate-cp-pulse')
  })

  it('shows "Disputed" (orange token, not emergency red)', () => {
    render(<CpStatusBadge kind="ticket" status="DISPUTED_ESCALATED" />)
    expect(screen.getByText('Disputed').style.color).toContain('disputed-escalated')
  })
})
