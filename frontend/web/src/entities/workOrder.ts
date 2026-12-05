/** Work orders — SAD Table 3.16 `work_orders` (Civic). Types only. */

/**
 * Work-order status. The SAD names only `ACTIVE` (partial unique index: one ACTIVE per ticket).
 * The full list is defined by the civic backend task; until then the crew's progress is
 * carried by the ticket states EN_ROUTE / IN_PROGRESS (see entities/ticket.ts).
 */
export type WorkOrderStatus = 'ACTIVE'

/** Crew actions for POST /work-orders/{id}/status (SAD Table 4.4). */
export const WORK_ORDER_ACTIONS = ['START_TRAVEL', 'START_WORK'] as const
export type WorkOrderAction = (typeof WORK_ORDER_ACTIONS)[number]

/** Ticket state that each crew action leads to (SAD Table 4.4). */
export const WORK_ORDER_ACTION_TARGET = {
  START_TRAVEL: 'EN_ROUTE',
  START_WORK: 'IN_PROGRESS',
} as const satisfies Record<WorkOrderAction, 'EN_ROUTE' | 'IN_PROGRESS'>
