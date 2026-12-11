import { KATEGORIE, klasaWierszaLeada, kolorKategorii } from '@/utils/kategorieHandlowcow'

describe('kategorieHandlowcow', () => {
  it('każda kategoria ma kolor', () => {
    KATEGORIE.forEach((k) => expect(kolorKategorii(k)).not.toBeNull())
  })
  it('Priorytet jest złoty, Standard biały z ciemną obwódką', () => {
    expect(kolorKategorii('Priorytet').wypelnienie).toBe('#e2ab12')
    expect(kolorKategorii('Standard')).toEqual({ wypelnienie: '#ffffff', obwodka: '#3b4252' })
  })
  it('brak lub nieznana kategoria daje null', () => {
    expect(kolorKategorii('')).toBeNull()
    expect(kolorKategorii('x')).toBeNull()
  })
})

import { klasaWiersza, przelacz, slugKategorii } from '@/utils/kategorieHandlowcow'

describe('kategorieHandlowcow: pasek i pigułka', () => {
  it('klasaWiersza daje klasę per kategoria, brak kategorii bez klasy', () => {
    expect(klasaWiersza('Priorytet')).toBe('kat-priorytet')
    expect(klasaWiersza('Standard')).toBe('kat-standard')
    expect(klasaWiersza('Nie umawiać')).toBe('kat-nie-umawiac')
    expect(klasaWiersza('')).toBe('')
    expect(klasaWiersza(undefined)).toBe('')
  })
  it('slugKategorii', () => {
    expect(slugKategorii('Nie umawiać')).toBe('nie-umawiac')
    expect(slugKategorii('x')).toBe('')
  })
  it('przelacz: klik dodaje albo usuwa kategorię, wynik w kolejności KATEGORIE', () => {
    expect(przelacz([], 'Standard')).toEqual(['Standard'])
    expect(przelacz(['Standard'], 'Priorytet')).toEqual(['Priorytet', 'Standard'])
    expect(przelacz(['Priorytet', 'Standard'], 'Priorytet')).toEqual(['Standard'])
    expect(przelacz(['Priorytet'], 'Priorytet')).toEqual([])
  })
  it('przelacz: nie zmienia wejścia', () => {
    const wejscie = ['Standard']
    przelacz(wejscie, 'Priorytet')
    expect(wejscie).toEqual(['Standard'])
  })
})

import { stylRamki } from '@/utils/kategorieHandlowcow'
import { describe as d2, it as i2, expect as e2 } from 'vitest'

d2('stylRamki', () => {
  i2('brak kategorii daje null', () => {
    e2(stylRamki('')).toBeNull()
    e2(stylRamki(undefined)).toBeNull()
  })
  i2('Priorytet i Nie umawiać: sam kolor obwódki', () => {
    e2(stylRamki('Priorytet')).toEqual({ borderColor: '#e2ab12' })
    e2(stylRamki('Nie umawiać')).toEqual({ borderColor: '#6f7783' })
  })
  i2('Standard: biała ramka z ciemnym pierścieniem', () => {
    e2(stylRamki('Standard')).toEqual({ borderColor: '#ffffff', boxShadow: '0 0 0 1px #3b4252' })
  })
})

describe('klasaWierszaLeada (ops#439)', () => {
  it('lead z "Wymaga uwagi" ma czerwone tło (1, "1", true)', () => {
    const czerwony = 'bg-surface-red-2 lead-wymaga-uwagi'
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: 1 })).toBe(czerwony)
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: '1' })).toBe(czerwony)
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: true })).toBe(czerwony)
  })
  it('bez znacznika albo bez pola (brak odczytu): bez tła', () => {
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: 0 })).toBe('')
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: '0' })).toBe('')
    expect(klasaWierszaLeada({ custom_wymaga_uwagi: null })).toBe('')
    expect(klasaWierszaLeada({})).toBe('')
    expect(klasaWierszaLeada(undefined)).toBe('')
  })
  it('łączy pasek kategorii z czerwonym tłem', () => {
    expect(klasaWierszaLeada({ _kategoria: 'Priorytet' })).toBe('kat-priorytet')
    expect(klasaWierszaLeada({ _kategoria: 'Priorytet', custom_wymaga_uwagi: 1 })).toBe(
      'kat-priorytet bg-surface-red-2 lead-wymaga-uwagi',
    )
  })
})

import { terenyDoNarysowania } from '@/utils/kategorieHandlowcow'

describe('terenyDoNarysowania (ops#466)', () => {
  const t = (kategoria, lat = 52, lng = 21) => ({ kategoria, lat, lng, promien_km: 10 })
  const wszystkie = [t('Priorytet'), t('Standard'), t('Nie umawiać')]
  it('nic nie zaznaczone: zero okręgów', () => {
    expect(terenyDoNarysowania(wszystkie, [])).toEqual([])
  })
  it('jedna kategoria: tylko jej okręgi', () => {
    expect(terenyDoNarysowania(wszystkie, ['Priorytet']).map((x) => x.kategoria)).toEqual(['Priorytet'])
  })
  it('wszystkie: Nie umawiać, Standard, Priorytet (Priorytet na wierzchu)', () => {
    expect(terenyDoNarysowania(wszystkie, ['Priorytet', 'Standard', 'Nie umawiać']).map((x) => x.kategoria)).toEqual([
      'Nie umawiać',
      'Standard',
      'Priorytet',
    ])
  })
  it('pomija teren bez współrzędnych albo z nieznaną kategorią', () => {
    expect(terenyDoNarysowania([t('Priorytet', null), t('x')], ['Priorytet', 'x'])).toEqual([])
  })
})
