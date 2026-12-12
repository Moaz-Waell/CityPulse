import { describe, expect, it } from 'vitest'
import i18n from '@/shared/i18n'
import { categories, cell, crewRatings, crews, emptyRatings, emptyTimes, heatmapView, responseTimesCategory, responseTimesCrew } from '../test/fixtures'
import { DEFAULT_PERIOD, parseFilters, toBbox, windowFor, writeFilters } from './filters'
import { barRows, categoryColor, crewName, disputesCountText, kpiValues, openDefectsTotal, sortRatings, topCells } from './mappers'

const t = i18n.t.bind(i18n)

describe('URL filters (R1)', () => {
  it('defaults: period 30, all categories, group by crew, map "open now"', () => {
    expect(parseFilters(new URLSearchParams())).toEqual({ period: 30, categoryId: null, group: 'crew', map: 'now' })
  })

  it('reads valid values and ignores junk', () => {
    expect(parseFilters(new URLSearchParams('period=7&category=2&group=category&map=period'))).toEqual({
      period: 7,
      categoryId: 2,
      group: 'category',
      map: 'period',
    })
    expect(parseFilters(new URLSearchParams('period=45&category=-1&group=zone&map=x'))).toEqual({
      period: DEFAULT_PERIOD,
      categoryId: null,
      group: 'crew',
      map: 'now',
    })
    expect(parseFilters(new URLSearchParams('category=40000')).categoryId).toBeNull()
  })

  it('writes only non-default values and keeps unrelated params', () => {
    const base = new URLSearchParams('x=1&period=7')
    expect(writeFilters(base, { period: 30, categoryId: null, group: 'crew', map: 'now' }).toString()).toBe('x=1')
    expect(writeFilters(base, { period: 90, categoryId: 3, group: 'category', map: 'period' }).toString()).toBe(
      'x=1&period=90&category=3&group=category&map=period',
    )
  })

  it('window: to = now rounded down to the minute (Z), from = to − period days', () => {
    const now = Date.parse('2026-12-12T14:37:42.517Z')
    expect(windowFor(7, now)).toEqual({ from: '2026-12-05T14:37:00Z', to: '2026-12-12T14:37:00Z' })
    expect(windowFor(90, now + 10_000)).toEqual(windowFor(90, now))
  })

  it('bbox: clamped to valid ranges, 4 decimals, null when empty', () => {
    expect(toBbox([31.200012, 30.0, 31.3, 30.05])).toBe('31.2,30,31.3,30.05')
    expect(toBbox([-250, -95, 260, 95])).toBe('-180,-90,180,90')
    expect(toBbox([190, 10, 200, 20])).toBeNull()
  })
})

describe('KPI values (R2)', () => {
  it('sums open_count of the view call', () => {
    expect(openDefectsTotal(heatmapView)).toBe(6)
  })

  it('formats every tile from the API bodies', () => {
    expect(kpiValues({ heatmap: heatmapView, times: responseTimesCrew, ratings: crewRatings, openDisputes: 3 })).toEqual({
      openDefects: '6',
      median: '42.0',
      rating: '4.0',
      speed: '5.0',
      disputes: '3',
    })
  })

  it('overall: null → "—" and no speed line; loading → "—"', () => {
    expect(kpiValues({ times: emptyTimes, ratings: emptyRatings })).toEqual({
      openDefects: '—',
      median: '—',
      rating: '—',
      speed: null,
      disputes: '—',
    })
  })

  it('open disputes: 99+ beyond 99', () => {
    expect(disputesCountText(0)).toBe('0')
    expect(disputesCountText(99)).toBe('99')
    expect(disputesCountText(100)).toBe('99+')
  })
})

describe('bar rows (R4)', () => {
  it('crew: names from GET /crews, sorted by p50 descending, p90 as marker, "min" unit', () => {
    const rows = barRows(t, responseTimesCrew, 'crew', { crews })
    expect(rows.map((r) => r.label)).toEqual(['Downtown Roads Crew', 'Nasr City Lighting Crew'])
    expect(rows[0]).toMatchObject({ value: 68.5, marker: 89.7, valueText: '68.5 min', color: undefined })
    expect(rows[0]!.srLabel).toBe('Downtown Roads Crew: median 68.5 minutes, 90th percentile 89.7 minutes, 2 repairs')
  })

  it('category: label by code (i18n), category colour, sorted by p50', () => {
    const rows = barRows(t, responseTimesCategory, 'category', { categories })
    expect(rows.map((r) => r.label)).toEqual(['Street lighting', 'Roads & pavement'])
    expect(rows[0]!.id).toBe('category-2')
    expect(rows[0]!.color).toBe('var(--cp-cat-lighting)')
    expect(rows[1]!.color).toBe('var(--cp-cat-roads)')
  })

  it('falls back to "Crew #id" / "#id" and the API name for a code without a label', () => {
    expect(crewName(t, undefined, 9)).toBe('Crew #9')
    const rows = barRows(t, { rows: [{ group: 6, p50_minutes: 1, p90_minutes: 2, count: 1 }, { group: 7, p50_minutes: 0.5, p90_minutes: 1, count: 1 }], overall: null }, 'category', { categories })
    expect(rows.map((r) => r.label)).toEqual(['Broken bench', '#7'])
    expect(categoryColor(categories, 6)).toBeUndefined()
  })

  it('equal p50 keeps group id order', () => {
    const rows = barRows(t, { rows: [{ group: 2, p50_minutes: 5, p90_minutes: 5, count: 1 }, { group: 1, p50_minutes: 5, p90_minutes: 5, count: 1 }], overall: null }, 'crew', { crews })
    expect(rows.map((r) => r.id)).toEqual(['crew-1', 'crew-2'])
  })
})

describe('ratings table and map alternative (R5, R8)', () => {
  const nameOf = (id: number) => crewName(t, crews, id)
  it('sorts by each column, ties by crew id', () => {
    expect(sortRatings(crewRatings.rows, { key: 'quality', direction: 'desc' }, nameOf).map((r) => r.crew_id)).toEqual([2, 1])
    expect(sortRatings(crewRatings.rows, { key: 'speed', direction: 'desc' }, nameOf).map((r) => r.crew_id)).toEqual([1, 2])
    expect(sortRatings(crewRatings.rows, { key: 'count', direction: 'asc' }, nameOf).map((r) => r.crew_id)).toEqual([2, 1])
    expect(sortRatings(crewRatings.rows, { key: 'crew', direction: 'desc' }, nameOf).map((r) => r.name)).toEqual([
      'Nasr City Lighting Crew',
      'Downtown Roads Crew',
    ])
  })

  it('top cells: busiest first, at most n', () => {
    const many = { ...heatmapView, features: [cell(1, 1, 2), cell(2, 2, 9), cell(3, 3, 4)] }
    expect(topCells(many, 2)).toEqual([
      { lng: 2, lat: 2, count: 9 },
      { lng: 3, lat: 3, count: 4 },
    ])
  })
})
