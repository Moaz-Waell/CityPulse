import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { normalisePhone, toAsciiDigits } from './digits'
import { describeStaffProblem } from './problems'
import { validateFullName, validatePhone } from './validators'

describe('digit normalisation', () => {
  it('turns Arabic-Indic and Persian digits into ASCII', () => {
    expect(toAsciiDigits('٠١٢٣٤٥٦٧٨٩')).toBe('0123456789')
    expect(toAsciiDigits('۰۱۲۳۴۵۶۷۸۹')).toBe('0123456789')
    expect(toAsciiDigits('abc 12')).toBe('abc 12')
  })
  it('strips spaces, dashes, brackets and direction marks from a phone number', () => {
    expect(normalisePhone(' ٠١٠ ٠٠٠٠-٠١٩٩ ')).toBe('01000000199')
    expect(normalisePhone('‎+20 (100) 000 0199')).toBe('+201000000199')
  })
})

describe('staff validators', () => {
  it('full name 2–100 after trimming', () => {
    expect(validateFullName(' ')).toBe('admin.common.errors.required')
    expect(validateFullName('A')).toBe('admin.staff.errors.nameLength')
    expect(validateFullName('Test Worker')).toBeNull()
  })
  it('phone 01xxxxxxxxx or +201xxxxxxxxx, Arabic-Indic accepted', () => {
    expect(validatePhone('')).toBe('admin.common.errors.required')
    expect(validatePhone('0100000019')).toBe('admin.staff.errors.phoneFormat')
    expect(validatePhone('٠١٠٠٠٠٠٠١٩٩')).toBeNull()
    expect(validatePhone('+201000000199')).toBeNull()
  })
})

describe('describeStaffProblem', () => {
  it('409 PHONE_ALREADY_REGISTERED goes under phone_number', () => {
    const e = new ProblemError({
      type: 't',
      title: 'x',
      status: 409,
      code: 'PHONE_ALREADY_REGISTERED',
      retryable: false,
    })
    expect(describeStaffProblem(e, ['phone_number']).fields.phone_number).toEqual({ key: 'admin.staff.errors.phoneUsed' })
  })
})
