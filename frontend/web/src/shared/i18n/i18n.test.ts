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
