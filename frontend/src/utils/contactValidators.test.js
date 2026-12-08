import { describe, it, expect } from 'vitest'
import { validatePhone, normalizePhone, formatPhone } from './contactValidators'

describe('validatePhone', () => {
  it('accepts Polish numbers as before', () => {
    expect(validatePhone('604 932 720')).toBeNull()
    expect(validatePhone('+48 604 932 720')).toBeNull()
    expect(validatePhone('0048604932720')).toBeNull()
    expect(validatePhone('')).toBeNull()
    expect(validatePhone('481234567')).toBeNull()
  })
  it('accepts foreign numbers with + or 00', () => {
    expect(validatePhone('+41 77 960 06 72')).toBeNull()
    expect(validatePhone('0044 7392 824402')).toBeNull()
  })
  it('rejects short, long and unprefixed foreign input', () => {
    expect(validatePhone('12345')).toMatch(/9 cyfr/)
    expect(validatePhone('+4177')).toMatch(/9 cyfr/)
    expect(validatePhone('+41779600672123456')).toMatch(/9 cyfr/)
    expect(validatePhone('779600672123')).toMatch(/9 cyfr/)
    expect(validatePhone('+4860493272')).toMatch(/9 cyfr/)
  })
})

describe('normalizePhone and formatPhone', () => {
  it('normalizes foreign numbers to + and digits', () => {
    expect(normalizePhone('+41 77 960 06 72')).toBe('+41779600672')
    expect(normalizePhone('0044 7392 824402')).toBe('+447392824402')
    expect(normalizePhone('+48 604 932 720')).toBe('604932720')
  })
  it('leaves foreign numbers unformatted', () => {
    expect(formatPhone('+41 77 960 06 72')).toBe('+41 77 960 06 72')
    expect(formatPhone('604932720')).toBe('+48 604 932 720')
  })
})
