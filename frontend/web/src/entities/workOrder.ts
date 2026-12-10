/** Work orders — SAD Table 3.16 `work_orders` (Civic). Types only. */
import type { components } from '@/shared/api/generated/openapi-civic'

/** `ACTIVE` (one per ticket, partial unique index) → `COMPLETED` or `CANCELLED` (reassign). */
export type WorkOrderStatus = components['schemas']['WorkOrderStatus']

/** Crew actions for POST /work-orders/{id}/status (SAD Table 4.4). */
export const WORK_ORDER_ACTIONS = ['START_TRAVEL', 'START_WORK'] as const
export type WorkOrderAction = (typeof WORK_ORDER_ACTIONS)[number]

/** Ticket state that each crew action leads to (SAD Table 4.4). */
export const WORK_ORDER_ACTION_TARGET = {
  START_TRAVEL: 'EN_ROUTE',
  START_WORK: 'IN_PROGRESS',
} as const satisfies Record<WorkOrderAction, 'EN_ROUTE' | 'IN_PROGRESS'>

/** The ticket's crew counts as "Current" (not re-pickable) only while its work order is ACTIVE. */
export function currentCrewId(workOrder: { crew_id: number; status: WorkOrderStatus } | null | undefined): number | null {
  return workOrder && workOrder.status === 'ACTIVE' ? workOrder.crew_id : null
}
