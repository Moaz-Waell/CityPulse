import { describe, expect, it, vi } from 'vitest'
import { categories, page, ticketA, ticketB, ticketC } from '../test/fixtures'
import { civicLayers, selectedFilter, ticketsToGeoJson, zoneToGeoJson } from './mapData'
import { fetchAllPages, MAX_PAGES } from './pagination'
import { relativeTime, sortTickets } from './sortTickets'

type Spec = { paint: Record<string, unknown>; filter?: unknown }
const spec = (layer: unknown) => layer as Spec

const ctx = {
  categoryName: (id: number) => categories.find((c) => c.id === id)?.name ?? String(id),
  zoneLabel: (id: number | null) => (id === null ? '' : String(id)),
}

describe('pagination (R2)', () => {
  it('follows next_cursor and stops when it is null', async () => {
    const fetchPage = vi.fn().mockResolvedValueOnce(page([ticketA], 'c1')).mockResolvedValueOnce(page([ticketB]))
    const result = await fetchAllPages(fetchPage)
    expect(fetchPage.mock.calls).toEqual([[null], ['c1']])
    expect(result).toEqual({ items: [ticketA, ticketB], truncated: false })
  })

  it('stops after 5 pages and reports truncation', async () => {
    const fetchPage = vi.fn((cursor: string | null) => Promise.resolve(page([ticketA], `${cursor ?? ''}x`)))
    const result = await fetchAllPages(fetchPage)
    expect(fetchPage).toHaveBeenCalledTimes(MAX_PAGES)
    expect(result.items).toHaveLength(5)
    expect(result.truncated).toBe(true)
  })
})

describe('map data (R4)', () => {
  it('builds [lng, lat] points with ref, group and category', () => {
    const fc = ticketsToGeoJson([ticketA, ticketB], ctx.categoryName)
    expect(fc.features[0]).toEqual({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [31.2357, 30.0444] },
      properties: {
        id: ticketA.id,
        ref: 'CP-7B1CDEAF',
        status: 'SUBMITTED',
        group: 'open',
        category: 'Roads & Pavement',
      },
    })
    expect(fc.features[1]!.properties.group).toBe('inWork')
  })

  it('colours pins by status group from the passed token colours', () => {
    const colors = {
      pins: { open: 'o', inWork: 'w', fixed: 'f', disputed: 'd', closed: 'c' },
      surface: 's',
      cluster: 'k',
      onCluster: 'n',
      zone: 'z',
    }
    const layers = civicLayers(colors, ticketA.id)
    expect(spec(layers.pins).paint['circle-color']).toEqual([
      'match',
      ['get', 'group'],
      'open',
      'o',
      'inWork',
      'w',
      'fixed',
      'f',
      'disputed',
      'd',
      'c',
    ])
    const sel = spec(layers.selected).paint
    expect(sel['circle-radius']).toBeCloseTo(8.4)
    expect(sel['circle-stroke-width']).toBe(2)
    expect(sel['circle-stroke-color']).toBe('s')
    expect(spec(layers.selected).filter).toEqual(selectedFilter(ticketA.id))
  })

  it('selects only unclustered points with that id', () => {
    expect(selectedFilter('t1')).toEqual(['all', ['!', ['has', 'point_count']], ['==', ['get', 'id'], 't1']])
    expect(selectedFilter(null)[2]).toEqual(['==', ['get', 'id'], ''])
  })

  it('draws a zone outline only when a boundary is given', () => {
    expect(zoneToGeoJson(null).features).toHaveLength(0)
    expect(zoneToGeoJson({ type: 'Polygon', coordinates: [[[31, 30]]] }).features).toHaveLength(1)
  })
})

describe('table sort (R5)', () => {
  const rows = [ticketA, ticketB, ticketC]
  const ids = (r: { id: string }[]) => r.map((x) => x.id.slice(0, 2))

  it.each([
    ['ref', 'asc', ['0a', '7b', 'ff']],
    ['category', 'asc', ['7b', 'ff', '0a']],
    ['status', 'asc', ['7b', '0a', 'ff']],
    ['severity', 'desc', ['0a', '7b', 'ff']],
    ['upvotes', 'desc', ['0a', '7b', 'ff']],
    ['created', 'desc', ['0a', '7b', 'ff']],
    ['created', 'asc', ['ff', '7b', '0a']],
    ['landmark', 'asc', ['0a', 'ff', '7b']],
    ['zone', 'asc', ['0a', '7b', 'ff']],
  ] as const)('sorts by %s %s', (key, direction, expected) => {
    expect(ids(sortTickets(rows, { key, direction }, ctx))).toEqual(expected)
  })

  it('formats relative times', () => {
    expect(relativeTime('2026-12-04T10:00:00Z', 'en', new Date('2026-12-07T10:00:00Z'))).toBe('3 days ago')
  })
})
