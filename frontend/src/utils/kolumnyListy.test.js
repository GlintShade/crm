import { describe, expect, it } from 'vitest'
import { kolumnaChroniona, pseudokolumnyDoDodania, KLUCZ_HANDLOWCA_TERENU } from './kolumnyListy'

describe('kolumnaChroniona', () => {
  it('chroni tylko Szczegoly na leadach', () => {
    expect(kolumnaChroniona('CRM Lead', 'name')).toBe(true)
    expect(kolumnaChroniona('CRM Lead', KLUCZ_HANDLOWCA_TERENU)).toBe(false)
    expect(kolumnaChroniona('CRM Deal', 'name')).toBe(false)
  })
})

describe('pseudokolumnyDoDodania', () => {
  const dozwolone = ['name', KLUCZ_HANDLOWCA_TERENU]
  it('proponuje Handlowca terenu, gdy dozwolony i nieobecny', () => {
    const [p] = pseudokolumnyDoDodania('CRM Lead', dozwolone, [{ key: 'name' }])
    expect(p.fieldname).toBe(KLUCZ_HANDLOWCA_TERENU)
    expect(p.value).toBe(KLUCZ_HANDLOWCA_TERENU)
  })
  it('nic, gdy kolumna juz jest, rola jej nie ma, lista sie laduje albo inny doctype', () => {
    expect(pseudokolumnyDoDodania('CRM Lead', dozwolone, [{ key: KLUCZ_HANDLOWCA_TERENU }])).toEqual([])
    expect(pseudokolumnyDoDodania('CRM Lead', ['name'], [])).toEqual([])
    expect(pseudokolumnyDoDodania('CRM Lead', undefined, [])).toEqual([])
    expect(pseudokolumnyDoDodania('CRM Deal', dozwolone, [])).toEqual([])
  })
})
