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
