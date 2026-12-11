import { describe, expect, it } from 'vitest'
import { ileZamrozic, przesunieciaKolumn, zmiennePrzesuniec } from './zamrozKolumny'

describe('przesunieciaKolumn', () => {
  it('sumuje sciezki i odstepy od lewego marginesu', () => {
    expect(przesunieciaKolumn('112px 56px 176px 240px', '16px', '8px', 3)).toEqual([8, 136, 208])
  })

  it('kolumna checkboxa jest pierwsza sciezka', () => {
    expect(przesunieciaKolumn('14px 112px 56px 176px', '16px', '8px', 4)).toEqual([8, 38, 166, 238])
  })

  it('ulamkowe px i mniej sciezek niz zadano', () => {
    expect(przesunieciaKolumn('100.5px 50.25px', '16px', '8px', 3)).toEqual([8, 124.5])
  })

  it('brak danych daje pusta tablice', () => {
    expect(przesunieciaKolumn('', '16px', '8px', 3)).toEqual([])
    expect(przesunieciaKolumn('none', 'normal', '', 3)).toEqual([])
    expect(przesunieciaKolumn(undefined, undefined, undefined, 3)).toEqual([])
  })
})

describe('zmiennePrzesuniec', () => {
  it('nazywa zmienne od 1', () => {
    expect(zmiennePrzesuniec([8, 38])).toEqual({ '--zl1': '8px', '--zl2': '38px' })
  })
})

describe('ileZamrozic', () => {
  it('komputer 3, telefon 1, checkbox dodaje jedna', () => {
    expect(ileZamrozic(false, false)).toBe(3)
    expect(ileZamrozic(false, true)).toBe(4)
    expect(ileZamrozic(true, false)).toBe(1)
    expect(ileZamrozic(true, true)).toBe(2)
  })
})
