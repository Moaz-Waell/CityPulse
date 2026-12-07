import { describe, expect, it } from 'vitest'
import {
  type CivicFilters,
  clearFilters,
  DEFAULT_VIEW,
  formatBbox,
  parseFilters,
  parseView,
  ticketQuery,
  writeFilters,
  writeView,
} from './filters'

const params = (s: string) => new URLSearchParams(s)

describe('filters ↔ URL', () => {
  it('defaults to Open + In work + Fixed + Disputed, in view, no category or zone', () => {
    expect(parseFilters(params(''))).toEqual({
      groups: ['open', 'inWork', 'fixed', 'disputed'],
      categoryId: null,
      zoneId: null,
      inView: true,
    })
  })

  it('round-trips every filter through the URL', () => {
    const filters: CivicFilters = { groups: ['closed', 'open'], categoryId: 3, zoneId: 2, inView: false }
    const url = writeFilters(params('ticket=abc'), filters)
    expect(url.get('groups')).toBe('open,closed')
    expect(url.get('ticket')).toBe('abc')
    expect(parseFilters(url)).toEqual({ ...filters, groups: ['open', 'closed'] })
  })

  it('leaves defaults out of the URL and keeps other params', () => {
    const url = writeFilters(params('lat=30&lng=31&groups=open'), parseFilters(params('')))
    expect(url.toString()).toBe('lat=30&lng=31')
  })

  it('an empty groups param means no group selected; unknown groups and bad ids are ignored', () => {
    expect(parseFilters(params('groups=')).groups).toEqual([])
    const f = parseFilters(params('groups=open,bogus&category=-1&zone=x'))
    expect(f).toMatchObject({ groups: ['open'], categoryId: null, zoneId: null })
  })

  it('clear-all resets filters but keeps the view and selection', () => {
    const url = clearFilters(params('groups=closed&category=2&zone=1&inView=0&lat=30.1&lng=31.2&z=12&ticket=t1'))
    expect(url.toString()).toBe('lat=30.1&lng=31.2&z=12&ticket=t1')
  })
})

describe('map view in the URL', () => {
  it('starts on Cairo downtown at zoom 13 without a view', () => {
    expect(parseView(params(''))).toEqual({ latitude: 30.0444, longitude: 31.2357, zoom: 13 })
    expect(parseView(params('lat=999&lng=31'))).toEqual(DEFAULT_VIEW)
  })

  it('round-trips a view with 5 decimals', () => {
    const url = writeView(params(''), { latitude: 30.123456, longitude: 31.654321, zoom: 14.5 })
    expect(url.toString()).toBe('lat=30.12346&lng=31.65432&z=14.50')
    expect(parseView(url)).toEqual({ latitude: 30.12346, longitude: 31.65432, zoom: 14.5 })
  })
})

describe('GET /tickets query', () => {
  const base: CivicFilters = { groups: ['open', 'disputed'], categoryId: null, zoneId: null, inView: true }

  it('formats the bbox as min_lng,min_lat,max_lng,max_lat with 5 decimals', () => {
    expect(formatBbox([31.2012345, 30.0, 31.25, 30.0712349])).toBe('31.20123,30.00000,31.25000,30.07123')
  })

  it('sends one status= per state of the selected groups', () => {
    const q = ticketQuery(base, '31.2,30,31.3,30.1', 100)
    expect(q.getAll('status')).toEqual(['SUBMITTED', 'TRIAGED', 'DISPUTED_ESCALATED', 'REOPENED'])
    expect(q.toString()).toBe(
      'status=SUBMITTED&status=TRIAGED&status=DISPUTED_ESCALATED&status=REOPENED&bbox=31.2%2C30%2C31.3%2C30.1&limit=100',
    )
  })

  it('maps every group to its states', () => {
    const all = ticketQuery({ ...base, groups: ['inWork', 'fixed', 'closed'] }, null, 100).getAll('status')
    expect(all).toEqual([
      'ASSIGNED',
      'EN_ROUTE',
      'IN_PROGRESS',
      'RESOLVED',
      'CLOSED_VERIFIED',
      'CLOSED_BY_MANAGER',
      'CLOSED_AUTO',
      'REJECTED',
    ])
  })

  it('sends no bbox at all when "only in view" is off', () => {
    const q = ticketQuery({ ...base, inView: false }, '31.2,30,31.3,30.1', 100)
    expect(q.has('bbox')).toBe(false)
  })

  it('adds category, zone and cursor', () => {
    const q = ticketQuery({ ...base, categoryId: 4, zoneId: 2 }, null, 100, 'abc')
    expect(q.get('category_id')).toBe('4')
    expect(q.get('zone_id')).toBe('2')
    expect(q.get('cursor')).toBe('abc')
  })
})
