import { useTranslation } from 'react-i18next'
import {
  cssVar,
  EMERGENCY_STATUS_STYLES,
  type EmergencyStatusKey,
  RECEIPT_STATUS_STYLES,
  type ReceiptStatusKey,
  type StatusStyle,
  TICKET_STATUS_STYLES,
  type TicketStatusKey,
} from '../statusVocabulary'
import { cn } from './cn'

export type CpStatusBadgeProps =
  | { kind: 'ticket'; status: TicketStatusKey; className?: string }
  | { kind: 'emergency'; status: EmergencyStatusKey; className?: string }
  | { kind: 'receipt'; status: ReceiptStatusKey; className?: string }

export function statusStyle(props: Pick<CpStatusBadgeProps, 'kind' | 'status'>): StatusStyle {
  switch (props.kind) {
    case 'ticket':
      return TICKET_STATUS_STYLES[props.status as TicketStatusKey]
    case 'emergency':
      return EMERGENCY_STATUS_STYLES[props.status as EmergencyStatusKey]
    case 'receipt':
      return RECEIPT_STATUS_STYLES[props.status as ReceiptStatusKey]
  }
}

/** Status pill: icon + label + token colours, never colour-only (DESIGN_SYSTEM §1.3, §3). */
export function CpStatusBadge(props: CpStatusBadgeProps) {
  const { t } = useTranslation()
  const style = statusStyle(props)
  const IconCmp = style.icon
  return (
    <span
      data-status={props.status}
      data-kind={props.kind}
      className={cn(
        'inline-flex items-center gap-1 rounded-xs px-2 py-0.5 text-label whitespace-nowrap',
        style.pulse && 'animate-cp-pulse cp-pulse-ring',
        props.className,
      )}
      style={{ color: cssVar(style.fg), backgroundColor: cssVar(style.bg) }}
    >
      <IconCmp size={14} weight="fill" aria-hidden />
      {t(style.labelKey)}
    </span>
  )
}
