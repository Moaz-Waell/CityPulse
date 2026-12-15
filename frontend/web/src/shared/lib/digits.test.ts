import { describe, expect, it } from 'vitest'
import { toAsciiDigits } from './digits'

describe('toAsciiDigits', () => {
  it('converts Arabic-Indic digits (U+0660–0669)', () => {
    expect(toAsciiDigits('٠١٢٣٤٥٦٧٨٩')).toBe('0123456789')
  })

  it('converts Persian digits (U+06F0–06F9)', () => {
    expect(toAsciiDigits('۰۱۲۳۴۵۶۷۸۹')).toBe('0123456789')
  })

  it('converts a mix of both ranges and ASCII', () => {
    expect(toAsciiDigits('+٢٠ ۱0٠-12')).toBe('+20 100-12')
  })

  it('leaves everything else untouched', () => {
    for (const s of ['', 'abc 12', 'رقم الهاتف', 'ٟ٪ۯۺ', '१२']) expect(toAsciiDigits(s)).toBe(s)
  })
})
