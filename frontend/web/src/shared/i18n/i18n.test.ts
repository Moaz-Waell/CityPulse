import { describe, expect, it } from 'vitest'
import ar from './ar.json'
import en from './en.json'
import i18n, { setLanguage } from './index'

const keys = (obj: object, prefix = ''): string[] =>
  Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === 'object' ? keys(v as object, `${prefix}${k}.`) : [`${prefix}${k}`],
  )

describe('i18n', () => {
  it('Arabic has exactly the same keys as English', () => {
    expect(keys(ar).sort()).toEqual(keys(en).sort())
  })

  it('switches direction to RTL for Arabic and back', () => {
    setLanguage('ar')
    expect(document.documentElement.dir).toBe('rtl')
    expect(i18n.t('branch.POLICE')).toBe(ar.branch.POLICE)
    setLanguage('en')
    expect(document.documentElement.dir).toBe('ltr')
    expect(i18n.t('status.ticket.RESOLVED')).toBe('Fixed – confirm?')
  })
})

describe('civic console keys (P3-04)', () => {
  it.each([
    'civic.filters.inView',
    'civic.filters.clear',
    'civic.groups.open',
    'civic.groups.inWork',
    'civic.groups.fixed',
    'civic.groups.disputed',
    'civic.groups.closed',
    'civic.map.truncated',
    'civic.table.empty',
    'civic.drawer.photos',
    'civic.drawer.history',
  ])('%s exists in English and Arabic', (key) => {
    const get = (obj: object) => key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)?.[k], obj)
    expect(typeof get(en)).toBe('string')
    expect(typeof get(ar)).toBe('string')
  })

  it('shows the truncation message from the task text', () => {
    expect(en.civic.map.truncated).toBe('Showing the newest 500 — zoom in')
    expect(en.civic.table.empty).toBe('No tickets match these filters')
  })
})

describe('triage and disputes keys (P5-05)', () => {
  it('names the 5 seeded category codes in English and Arabic', () => {
    const codes = ['ROADS_PAVEMENT', 'STREET_LIGHTING', 'WATER_SEWAGE', 'WASTE_MANAGEMENT', 'PARKS_PUBLIC']
    expect(Object.keys(en.civic.categories).sort()).toEqual([...codes].sort())
    expect(Object.keys(ar.civic.categories).sort()).toEqual([...codes].sort())
  })

  it('uses the task texts for the R3 and R6 errors and the decision choices', () => {
    expect(en.triage.problems.ACTIVE_WORK_ORDER_EXISTS).toBe('A crew is already working on this ticket')
    expect(en.triage.problems.CREW_INACTIVE).toBe('This crew is inactive')
    expect(en.triage.problems.TICKET_INVALID_TRANSITION).toBe('This ticket changed — refreshed')
    expect(en.disputes.problems.DISPUTE_ALREADY_DECIDED).toBe('Another manager already decided this dispute')
    expect(en.disputes.decision.accept).toBe('Accept — reopen the job')
    expect(en.disputes.decision.reject).toBe('Reject — close the ticket')
    expect(i18n.t('disputes.badge.label', { count: 3 })).toBe('3 open disputes')
  })
})
