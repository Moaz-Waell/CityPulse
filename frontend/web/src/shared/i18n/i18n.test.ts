import { afterEach, describe, expect, it, vi } from 'vitest'
import ar from './ar.json'
import en from './en.json'
import i18n, { initialLanguage, setLanguage } from './index'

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

describe('console language persistence (P6-02 R7)', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setLanguage('en')
  })

  it('initialLanguage(): cp.lang when it is a supported language, else English', () => {
    expect(initialLanguage()).toBe('en')
    window.localStorage.setItem('cp.lang', 'ar')
    expect(initialLanguage()).toBe('ar')
    window.localStorage.setItem('cp.lang', 'fr')
    expect(initialLanguage()).toBe('en')
  })

  it('setLanguage saves cp.lang and sets lang + dir on <html>', () => {
    setLanguage('ar')
    expect(window.localStorage.getItem('cp.lang')).toBe('ar')
    expect(document.documentElement.lang).toBe('ar')
    expect(document.documentElement.dir).toBe('rtl')
    expect(i18n.language).toBe('ar')
  })

  it('still works when localStorage throws (private mode, blocked storage)', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(initialLanguage()).toBe('en')
    expect(() => setLanguage('ar')).not.toThrow()
    expect(document.documentElement.dir).toBe('rtl')
    expect(i18n.language).toBe('ar')
  })

  it('applies the saved language at start-up (module load): Arabic and dir="rtl" before any render', async () => {
    window.localStorage.setItem('cp.lang', 'ar')
    document.documentElement.removeAttribute('dir')
    vi.resetModules()
    const fresh = await import('./index')
    expect(fresh.default.language).toBe('ar')
    expect(document.documentElement.dir).toBe('rtl')
    expect(document.documentElement.lang).toBe('ar')
  })
})

describe('analytics and language keys (P6-02)', () => {
  it('drops the unused page placeholders (§20.10 #7)', () => {
    const pages = en.pages as Record<string, Record<string, string>>
    for (const page of ['triage', 'disputes', 'analytics']) {
      expect(Object.keys(pages[page]!)).toEqual(['title'])
    }
  })

  it('names the language switch and the analytics caption', () => {
    expect(en.lang.label).toBe('Language')
    expect(ar.lang.label).toBe('اللغة')
    expect(en.analytics.caption).toBe('Figures update every 5 minutes.')
    expect(en.analytics.heatmap.truncated).toBe('Showing the 5 000 busiest cells')
    expect(en.analytics.bars.empty).toBe('No resolved repairs in this period')
  })
})
