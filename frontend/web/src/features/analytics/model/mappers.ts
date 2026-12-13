import type { TFunction } from 'i18next'
import { categoryLabel } from '@/entities/ticket'
import type { CpBarRow } from '@/shared/design-system'
import type { Category, Crew, CrewRatings, GroupBy, Heatmap, RatingRow, ResponseTimes } from '../api/analyticsApi'

type Translate = TFunction

/** Placeholder for a missing number (loading, error or `overall: null`). */
export const NO_VALUE = '—'

/** The open-disputes KPI asks for 100 and shows "99+" beyond 99 (R2). */
export const DISPUTES_KPI_LIMIT = 100

/** Minutes with one decimal ("42.5"); the API already rounds to 1 decimal. */
export const formatMinutes = (n: number) => n.toFixed(1)
/** Stars with two decimals ("4.25"). */
export const formatStars = (n: number) => n.toFixed(2)
/** Stars in a KPI tile with one decimal ("4.2"). */
export const formatStarsShort = (n: number) => n.toFixed(1)

/** Sum of `open_count` over every cell (the KPI uses the view call: no window, no category, no bbox). */
export function openDefectsTotal(heatmap: Heatmap): number {
  return heatmap.features.reduce((sum, f) => sum + f.properties.open_count, 0)
}

export function disputesCountText(count: number): string {
  return count > 99 ? '99+' : String(count)
}

export interface KpiValues {
  openDefects: string
  median: string
  rating: string
  /** Speed for the secondary line, or null (no line). */
  speed: string | null
  disputes: string
}

/** The four KPI values (R2); `undefined` inputs (still loading or failed) read "—". */
export function kpiValues(input: {
  heatmap?: Heatmap
  times?: ResponseTimes
  ratings?: CrewRatings
  openDisputes?: number
}): KpiValues {
  const { heatmap, times, ratings, openDisputes } = input
  return {
    openDefects: heatmap ? String(openDefectsTotal(heatmap)) : NO_VALUE,
    median: times?.overall ? formatMinutes(times.overall.p50_minutes) : NO_VALUE,
    rating: ratings?.overall ? formatStarsShort(ratings.overall.avg_quality) : NO_VALUE,
    speed: ratings?.overall ? formatStarsShort(ratings.overall.avg_speed) : null,
    disputes: openDisputes === undefined ? NO_VALUE : disputesCountText(openDisputes),
  }
}

/** Crew name from `GET /crews`, else "Crew #id". */
export function crewName(t: Translate, crews: readonly Crew[] | undefined, id: number): string {
  return crews?.find((c) => c.id === id)?.name ?? t('analytics.crewFallback', { id })
}

/** DESIGN_SYSTEM §7 category colours, by seeded code; other categories use `primary`. */
const CATEGORY_COLOR_TOKEN: Readonly<Record<string, string>> = {
  ROADS_PAVEMENT: '--cp-cat-roads',
  STREET_LIGHTING: '--cp-cat-lighting',
  WATER_SEWAGE: '--cp-cat-water',
  WASTE_MANAGEMENT: '--cp-cat-waste',
  PARKS_PUBLIC: '--cp-cat-parks',
}

export function categoryColor(categories: readonly Category[] | undefined, id: number): string | undefined {
  const code = categories?.find((c) => c.id === id)?.code
  const token = code ? CATEGORY_COLOR_TOKEN[code] : undefined
  return token ? `var(${token})` : undefined
}

/**
 * Response-time rows → `CpBarChart` rows (R4): p50 bar, p90 tick, "42.5 min", sorted by p50
 * descending (ties: group id ascending). Names from crews or the category label by `code`.
 */
export function barRows(
  t: Translate,
  times: ResponseTimes,
  group: GroupBy,
  lookups: { crews?: readonly Crew[]; categories?: readonly Category[] },
): CpBarRow[] {
  const unit = t('analytics.bars.unit')
  return [...times.rows]
    .sort((a, b) => b.p50_minutes - a.p50_minutes || a.group - b.group)
    .map((row) => {
      const name =
        group === 'crew'
          ? crewName(t, lookups.crews, row.group)
          : categoryLabel((key) => t(key), lookups.categories, row.group)
      const p50 = formatMinutes(row.p50_minutes)
      const p90 = formatMinutes(row.p90_minutes)
      return {
        id: `${group}-${row.group}`,
        label: name,
        value: row.p50_minutes,
        marker: row.p90_minutes,
        valueText: `${p50} ${unit}`,
        color: group === 'category' ? categoryColor(lookups.categories, row.group) : undefined,
        srLabel: t('analytics.bars.row', { name, p50, p90, count: row.count }),
      }
    })
}

export type RatingSortKey = 'crew' | 'speed' | 'quality' | 'count'
export interface RatingSort {
  key: RatingSortKey
  direction: 'asc' | 'desc'
}

export interface RatingTableRow extends RatingRow {
  name: string
}

/** Ratings rows with crew names, sorted by the chosen column (ties: crew id). */
export function sortRatings(
  rows: readonly RatingRow[],
  sort: RatingSort,
  nameOf: (crewId: number) => string,
): RatingTableRow[] {
  const sign = sort.direction === 'asc' ? 1 : -1
  const value = (r: RatingTableRow): number | string =>
    sort.key === 'crew' ? r.name : sort.key === 'speed' ? r.avg_speed : sort.key === 'quality' ? r.avg_quality : r.count
  return rows
    .map((r) => ({ ...r, name: nameOf(r.crew_id) }))
    .sort((a, b) => {
      const va = value(a)
      const vb = value(b)
      const cmp = typeof va === 'string' ? va.localeCompare(vb as string) : va - (vb as number)
      return sign * cmp || a.crew_id - b.crew_id
    })
}

export interface TopCell {
  lng: number
  lat: number
  count: number
}

/** The busiest cells for the screen-reader alternative of the map (R8). */
export function topCells(heatmap: Heatmap, n = 5): TopCell[] {
  return [...heatmap.features]
    .sort((a, b) => b.properties.open_count - a.properties.open_count)
    .slice(0, n)
    .map((f) => ({ lng: f.geometry.coordinates[0]!, lat: f.geometry.coordinates[1]!, count: f.properties.open_count }))
}
