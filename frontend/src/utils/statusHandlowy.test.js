import { describe, it, expect } from 'vitest'
import {
  kolorStatusuHandlowego,
  wartosciStatusuHandlowego,
} from './statusHandlowy'

describe('kolorStatusuHandlowego (ops#461)', () => {
  it('piec wartosci ma kolory Remka', () => {
    expect(kolorStatusuHandlowego('Umowa')).toBe('green')
    expect(kolorStatusuHandlowego('Decyzja')).toBe('yellow')
    expect(kolorStatusuHandlowego('Odłożone')).toBe('violet')
    expect(kolorStatusuHandlowego('Nie odbyło się')).toBe('orange')
    expect(kolorStatusuHandlowego('Odmowa')).toBe('red')
  })
  it('pusta bez kolka, nieznana szara', () => {
    expect(kolorStatusuHandlowego('')).toBe('')
    expect(kolorStatusuHandlowego(null)).toBe('')
    expect(kolorStatusuHandlowego('Cos innego')).toBe('gray')
  })
})

describe('wartosciStatusuHandlowego', () => {
  const docelowa = ['Umowa', 'Decyzja', 'Odłożone', 'Nie odbyło się', 'Odmowa']
  it('string z Custom Field, pusta opcja odpada', () => {
    expect(wartosciStatusuHandlowego('\n' + docelowa.join('\n'))).toEqual(docelowa)
  })
  it('tablica {label, value} z getFields', () => {
    const opcje = ['', ...docelowa].map((v) => ({ label: v, value: v }))
    expect(wartosciStatusuHandlowego(opcje)).toEqual(docelowa)
  })
  it('brak opcji nie wywala', () => {
    expect(wartosciStatusuHandlowego(undefined)).toEqual([])
  })
})
