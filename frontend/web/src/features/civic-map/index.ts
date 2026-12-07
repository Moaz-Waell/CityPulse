// Public API of the `civic-map` feature (P3-04). Other layers import from this file only.
// P5-05 (triage) passes its buttons through `TicketDrawer`'s `actions` slot; P6-02 (heatmap)
// adds a layer next to the ones in model/mapData.ts.
export { useCivicMap } from './model/useCivicMap'
export { FilterBar, type FilterBarProps } from './ui/FilterBar'
export { TicketMap, type TicketMapProps } from './ui/TicketMap'
export { TicketTable, type TicketTableProps } from './ui/TicketTable'
export { TicketDrawer, type TicketDrawerProps } from './ui/TicketDrawer'
export { useTicketDetail, useTickets, useCategories, useZones } from './api/queries'
export type { Category, TicketDetail, TicketListItem, Zone } from './api/civicApi'
export { CIVIC_LAYER, CIVIC_SOURCE_ID } from './model/mapData'
