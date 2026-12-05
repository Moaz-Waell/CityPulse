import type { Icon } from '@phosphor-icons/react'
import {
  ArrowCounterClockwise,
  ArrowFatUp,
  BellSlash,
  Check,
  CheckCircle,
  Clock,
  Eye,
  FirstAid,
  Fire,
  Funnel,
  Gavel,
  HourglassMedium,
  MapPin,
  NavigationArrow,
  PaperPlaneTilt,
  Prohibit,
  SealCheck,
  ShieldStar,
  Siren,
  Truck,
  UserCheck,
  WarningCircle,
  WarningDiamond,
  Wrench,
  XCircle,
} from '@phosphor-icons/react'

/**
 * Shared status vocabulary (DESIGN_SYSTEM §3). Colours are CSS variable names from tokens.css,
 * never hex. Labels are i18n keys (shared/i18n/en.json → `status.*`).
 * The state names mirror entities/ticket.ts and entities/emergency.ts (checked by entities.test.ts).
 */
export interface StatusStyle {
  /** i18n key for the label. */
  labelKey: string
  icon: Icon
  /** CSS custom property names (without `var()`). */
  fg: string
  bg: string
  /** RECEIVED emergency pulses until acknowledged (§3.2). */
  pulse?: boolean
}

const tokenPair = (group: string, state: string) => {
  const slug = state.toLowerCase().replaceAll('_', '-')
  return { fg: `--cp-status-${group}-${slug}-fg`, bg: `--cp-status-${group}-${slug}-bg` }
}

export const TICKET_STATUS_STYLES = {
  SUBMITTED: { labelKey: 'status.ticket.SUBMITTED', icon: PaperPlaneTilt, ...tokenPair('ticket', 'SUBMITTED') },
  TRIAGED: { labelKey: 'status.ticket.TRIAGED', icon: Funnel, ...tokenPair('ticket', 'TRIAGED') },
  ASSIGNED: { labelKey: 'status.ticket.ASSIGNED', icon: UserCheck, ...tokenPair('ticket', 'ASSIGNED') },
  EN_ROUTE: { labelKey: 'status.ticket.EN_ROUTE', icon: Truck, ...tokenPair('ticket', 'EN_ROUTE') },
  IN_PROGRESS: { labelKey: 'status.ticket.IN_PROGRESS', icon: Wrench, ...tokenPair('ticket', 'IN_PROGRESS') },
  RESOLVED: { labelKey: 'status.ticket.RESOLVED', icon: CheckCircle, ...tokenPair('ticket', 'RESOLVED') },
  CLOSED_VERIFIED: {
    labelKey: 'status.ticket.CLOSED_VERIFIED',
    icon: SealCheck,
    ...tokenPair('ticket', 'CLOSED_VERIFIED'),
  },
  CLOSED_AUTO: { labelKey: 'status.ticket.CLOSED_AUTO', icon: Clock, ...tokenPair('ticket', 'CLOSED_AUTO') },
  CLOSED_BY_MANAGER: {
    labelKey: 'status.ticket.CLOSED_BY_MANAGER',
    icon: Gavel,
    ...tokenPair('ticket', 'CLOSED_BY_MANAGER'),
  },
  DISPUTED_ESCALATED: {
    labelKey: 'status.ticket.DISPUTED_ESCALATED',
    icon: WarningDiamond,
    ...tokenPair('ticket', 'DISPUTED_ESCALATED'),
  },
  REOPENED: {
    labelKey: 'status.ticket.REOPENED',
    icon: ArrowCounterClockwise,
    ...tokenPair('ticket', 'REOPENED'),
  },
  REJECTED: { labelKey: 'status.ticket.REJECTED', icon: XCircle, ...tokenPair('ticket', 'REJECTED') },
} as const satisfies Record<string, StatusStyle>

export const EMERGENCY_STATUS_STYLES = {
  RECEIVED: {
    labelKey: 'status.emergency.RECEIVED',
    icon: Siren,
    ...tokenPair('emergency', 'RECEIVED'),
    pulse: true,
  },
  ACKNOWLEDGED: { labelKey: 'status.emergency.ACKNOWLEDGED', icon: Eye, ...tokenPair('emergency', 'ACKNOWLEDGED') },
  DISPATCHED: {
    labelKey: 'status.emergency.DISPATCHED',
    icon: NavigationArrow,
    ...tokenPair('emergency', 'DISPATCHED'),
  },
  ON_SCENE: { labelKey: 'status.emergency.ON_SCENE', icon: MapPin, ...tokenPair('emergency', 'ON_SCENE') },
  CLOSED: { labelKey: 'status.emergency.CLOSED', icon: Check, ...tokenPair('emergency', 'CLOSED') },
  CANCELLED: { labelKey: 'status.emergency.CANCELLED', icon: Prohibit, ...tokenPair('emergency', 'CANCELLED') },
  FALSE_ALARM: {
    labelKey: 'status.emergency.FALSE_ALARM',
    icon: BellSlash,
    ...tokenPair('emergency', 'FALSE_ALARM'),
  },
} as const satisfies Record<string, StatusStyle>

/** Intake receipt (Redis only): Sending… / Received / Added as upvote / Not sent. */
export const RECEIPT_STATUS_STYLES = {
  QUEUED: { labelKey: 'status.receipt.QUEUED', icon: HourglassMedium, ...tokenPair('receipt', 'QUEUED') },
  ACCEPTED: { labelKey: 'status.receipt.ACCEPTED', icon: CheckCircle, ...tokenPair('receipt', 'ACCEPTED') },
  MERGED: { labelKey: 'status.receipt.MERGED', icon: ArrowFatUp, ...tokenPair('receipt', 'MERGED') },
  FAILED: { labelKey: 'status.receipt.FAILED', icon: WarningCircle, ...tokenPair('receipt', 'FAILED') },
} as const satisfies Record<string, StatusStyle>

export type TicketStatusKey = keyof typeof TICKET_STATUS_STYLES
export type EmergencyStatusKey = keyof typeof EMERGENCY_STATUS_STYLES
export type ReceiptStatusKey = keyof typeof RECEIPT_STATUS_STYLES

export const PRIORITY_STYLES = {
  P1: { labelKey: 'priority.P1', fg: '--cp-status-priority-p1-fg', bg: '--cp-status-priority-p1-bg' },
  P2: { labelKey: 'priority.P2', fg: '--cp-status-priority-p2-fg', bg: '--cp-status-priority-p2-bg' },
  P3: { labelKey: 'priority.P3', fg: '--cp-status-priority-p3-fg', bg: '--cp-status-priority-p3-bg' },
} as const
export type PriorityKey = keyof typeof PRIORITY_STYLES

/** Branch tags: solid branch colour, white text (§3.2). */
export const BRANCH_STYLES = {
  POLICE: { labelKey: 'branch.POLICE', icon: ShieldStar, bg: '--cp-branch-police', fg: '--cp-branch-police-on' },
  AMBULANCE: {
    labelKey: 'branch.AMBULANCE',
    icon: FirstAid,
    bg: '--cp-branch-ambulance',
    fg: '--cp-branch-ambulance-on',
  },
  FIRE: { labelKey: 'branch.FIRE', icon: Fire, bg: '--cp-branch-fire', fg: '--cp-branch-fire-on' },
  UNCLASSIFIED: {
    labelKey: 'branch.UNCLASSIFIED',
    icon: Siren,
    bg: '--cp-branch-unclassified',
    fg: '--cp-branch-unclassified-on',
  },
} as const satisfies Record<string, Omit<StatusStyle, 'pulse'>>
export type BranchKey = keyof typeof BRANCH_STYLES

export const cssVar = (name: string): string => `var(${name})`
