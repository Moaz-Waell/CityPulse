import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import i18n, { setLanguage } from '@/shared/i18n'
import { ageLabel, categoryLabel, zoneLabel } from './labels'
import { describeTriageProblem } from './problems'
import { parseQueueFilters, queueQuery, TRIAGE_TABS, writeQueueFilters } from './queue'

const problem = (status: number, code?: string, detail?: string) =>
  new ProblemError({ type: 'about:blank', title: 'Conflict', status, code, detail, retryable: status === 503 })

describe('triage queue tabs → query params (P5-05 R1)', () => {
  it.each([
    ['new', 'SUBMITTED'],
    ['triaged', 'TRIAGED'],
    ['reopened', 'REOPENED'],
    ['assigned', 'ASSIGNED'],
  ] as const)('tab %s asks for status=%s&limit=50', (tab, status) => {
    const q = queueQuery({ tab, categoryId: null, zoneId: null })
    expect(q.toString()).toBe(`status=${status}&limit=50`)
  })

  it('adds category, zone and cursor', () => {
    const q = queueQuery({ tab: 'new', categoryId: 2, zoneId: 1 }, 'abc')
    expect(Object.fromEntries(q)).toEqual({ status: 'SUBMITTED', category_id: '2', zone_id: '1', limit: '50', cursor: 'abc' })
  })

  it('reads the tab from the URL, default new, and ignores junk', () => {
    expect(parseQueueFilters(new URLSearchParams('tab=reopened&category=3&zone=x'))).toEqual({
      tab: 'reopened',
      categoryId: 3,
      zoneId: null,
    })
    expect(parseQueueFilters(new URLSearchParams('tab=closed')).tab).toBe('new')
    expect(TRIAGE_TABS).toEqual(['new', 'triaged', 'reopened', 'assigned'])
  })

  it('writes short URLs and keeps other params (the open ticket)', () => {
    const next = writeQueueFilters(new URLSearchParams('ticket=t1&tab=assigned'), { tab: 'new', categoryId: 1, zoneId: null })
    expect(next.toString()).toBe('ticket=t1&category=1')
  })
})

describe('triage problem mapping (P5-05 R3)', () => {
  it('409 ACTIVE_WORK_ORDER_EXISTS → task text + reload, dialog stays open', () => {
    expect(describeTriageProblem(problem(409, 'ACTIVE_WORK_ORDER_EXISTS'))).toMatchObject({
      key: 'triage.problems.ACTIVE_WORK_ORDER_EXISTS',
      reload: true,
      closeDialog: false,
    })
  })

  it('422 CREW_INACTIVE → task text + reload crews', () => {
    expect(describeTriageProblem(problem(422, 'CREW_INACTIVE'))).toMatchObject({
      key: 'triage.problems.CREW_INACTIVE',
      reloadCrews: true,
      reload: false,
    })
  })

  it('409 TICKET_INVALID_TRANSITION → reload + "This ticket changed — refreshed", dialog closes', () => {
    expect(describeTriageProblem(problem(409, 'TICKET_INVALID_TRANSITION'))).toMatchObject({
      key: 'triage.problems.TICKET_INVALID_TRANSITION',
      reload: true,
      closeDialog: true,
    })
  })

  it('503 → the §18 wait; network → connection text; anything else → the server text', () => {
    expect(describeTriageProblem(problem(503, 'SERVICE_UNAVAILABLE')).unavailable).toBe(true)
    expect(describeTriageProblem(problem(0)).key).toBe('triage.problems.network')
    expect(describeTriageProblem(problem(422, 'VALIDATION_FAILED', 'Reason is too long.'))).toMatchObject({
      key: null,
      text: 'Reason is too long.',
    })
    expect(describeTriageProblem(new Error('boom')).key).toBe('triage.problems.generic')
  })
})

describe('labels (P5-05 R4)', () => {
  const categories = [
    { id: 1, code: 'ROADS_PAVEMENT', name: 'Roads & Pavement' },
    { id: 9, code: 'NEW_KIND', name: 'Bridges' },
  ]
  it('names a seeded category by code, an unknown code by the API name, a missing one by id', () => {
    expect(categoryLabel(i18n.t, categories, 1)).toBe('Roads & pavement')
    expect(categoryLabel(i18n.t, categories, 9)).toBe('Bridges')
    expect(categoryLabel(i18n.t, categories, 4)).toBe('#4')
    expect(categoryLabel(i18n.t, undefined, 1)).toBe('#1')
  })

  it('uses Arabic labels in Arabic', () => {
    setLanguage('ar')
    expect(categoryLabel(i18n.t, categories, 1)).toBe('الطرق والأرصفة')
    setLanguage('en')
  })

  it('formats zone and age', () => {
    expect(zoneLabel(i18n.t, [{ id: 1, name: 'Downtown' }], 1)).toBe('Downtown')
    expect(zoneLabel(i18n.t, [], null)).toBe('Outside all zones')
    expect(ageLabel(i18n.t, '2026-12-10T09:00:00Z', new Date('2026-12-10T12:00:00Z'))).toBe('3 h')
  })
})
