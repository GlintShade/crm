import { describe, it, expect } from 'vitest'
import {
  elementyListy,
  WYSOKOSCI,
  ilePorcja,
  doDorysowania,
  oddajSterowanie,
  tloSzkieletu,
} from './listaWirtualna'

const grupa = (nazwa, nadpisz = {}) => ({
  group: nazwa,
  collapsed: false,
  loading: false,
  hasMore: false,
  rows: [],
  ...nadpisz,
})

describe('elementyListy', () => {
  it('lista plaska: jeden element na wiersz, klucz = name', () => {
    const rows = [{ name: 'A' }, { name: 'B' }]
    const e = elementyListy(rows, false)
    expect(e.map((x) => [x.typ, x.key, x.klasa])).toEqual([
      ['wiersz', 'A', ''],
      ['wiersz', 'B', ''],
    ])
    expect(e[1].row).toBe(rows[1])
  })

  it('zwinieta grupa daje tylko naglowek', () => {
    const e = elementyListy([grupa('g1', { collapsed: true, rows: [{ name: 'A' }], hasMore: true })], true)
    expect(e.map((x) => x.typ)).toEqual(['naglowek'])
  })

  it('rozwinieta grupa: naglowek, wiersze, Pokaz kolejne; odstepy na brzegach tresci', () => {
    const g = grupa('g1', { rows: [{ name: 'A' }, { name: 'B' }], hasMore: true })
    const e = elementyListy([g], true)
    expect(e.map((x) => [x.typ, x.key, x.klasa])).toEqual([
      ['naglowek', 'g:g1', ''],
      ['wiersz', 'w:g1:A', 'pt-2'],
      ['wiersz', 'w:g1:B', ''],
      ['wiecej', 'm:g1', 'pb-5'],
    ])
    expect(e.every((x) => x.grupa === g)).toBe(true)
  })

  it('jeden element tresci dostaje oba odstepy', () => {
    const e = elementyListy([grupa('g1', { rows: [{ name: 'A' }] })], true)
    expect(e[1].klasa).toBe('pt-2 pb-5')
  })

  it('Ladowanie tylko gdy grupa wczytuje i nie ma wierszy', () => {
    const pusta = elementyListy([grupa('g1', { loading: true })], true)
    expect(pusta.map((x) => x.typ)).toEqual(['naglowek', 'ladowanie'])
    const zWierszami = elementyListy([grupa('g1', { loading: true, rows: [{ name: 'A' }] })], true)
    expect(zWierszami.map((x) => x.typ)).toEqual(['naglowek', 'wiersz'])
  })

  it('rozwinieta grupa bez tresci zachowuje odstep pustego kontenera', () => {
    const e = elementyListy([grupa('g1')], true)
    expect(e.map((x) => [x.typ, x.klasa])).toEqual([
      ['naglowek', ''],
      ['pusty', 'pt-2 pb-5'],
    ])
  })

  it('klucze sa unikalne miedzy grupami z tym samym leadem', () => {
    const e = elementyListy(
      [grupa('g1', { rows: [{ name: 'A' }] }), grupa('g2', { rows: [{ name: 'A' }] })],
      true,
    )
    const klucze = e.map((x) => x.key)
    expect(new Set(klucze).size).toBe(klucze.length)
  })

  it('kazdy typ ma szacowana wysokosc', () => {
    const typy = elementyListy(
      [grupa('g1', { loading: true }), grupa('g2', { rows: [{ name: 'A' }], hasMore: true }), grupa('g3')],
      true,
    ).map((x) => x.typ)
    typy.forEach((t) => expect(WYSOKOSCI[t]).toBeGreaterThan(0))
  })
})

describe('porcje (ops#436)', () => {
  const el = (key, start, typ = 'wiersz') => ({
    v: { start, end: start + 41 },
    e: { typ, key, row: { name: key } },
  })

  it('ilePorcja: budzet / koszt wiersza, co najmniej 1', () => {
    expect(ilePorcja(10)).toBe(3)
    expect(ilePorcja(40)).toBe(1)
    expect(ilePorcja(0)).toBe(60)
    expect(ilePorcja(5, 100)).toBe(20)
  })

  it('doDorysowania: najpierw okno od gory, potem zapas nad oknem od dolu', () => {
    const w = [el('a', 0), el('b', 41), el('c', 82), el('d', 123)]
    expect(doDorysowania(w, 90, new Map()).map((e) => e.key)).toEqual(['c', 'd', 'b', 'a'])
    expect(doDorysowania(w, 0, new Map()).map((e) => e.key)).toEqual(['a', 'b', 'c', 'd'])
  })

  it('doDorysowania: pomija wiersze juz narysowane z tymi samymi danymi i elementy inne niz wiersz', () => {
    const w = [el('g', 0, 'naglowek'), el('a', 33), el('b', 74)]
    const przyjete = new Map([['a', w[1].e.row], ['b', { name: 'b', stary: true }]])
    expect(doDorysowania(w, 0, przyjete).map((e) => e.key)).toEqual(['b'])
  })

  it('doDorysowania: okno ponizej wszystkich elementow daje kolejnosc od gory', () => {
    expect(doDorysowania([el('a', 0)], 5000, new Map()).map((e) => e.key)).toEqual(['a'])
  })

  it('oddajSterowanie rozstrzyga sie', async () => {
    await expect(oddajSterowanie()).resolves.toBeUndefined()
  })
})

describe('tloSzkieletu', () => {
  const warstwy = (tlo) => tlo.split(/, (?=(?:linear|radial)-gradient)/)

  it('jedna warstwa na kolumne plus kreska wiersza, kafel 41 px', () => {
    const tlo = tloSzkieletu([{ width: '10rem' }, { width: '72px' }], false)
    expect(warstwy(tlo)).toHaveLength(2 + 1)
    expect(tlo).toContain(`/ 36px ${WYSOKOSCI.wiersz}px repeat-y`)
    expect(tlo).toContain('var(--outline-gray-1)')
    expect(tlo).not.toMatch(/#[0-9a-f]{3,6}\b/i)
  })

  it('kolumny zaczynaja sie jak w siatce wiersza: px-2, pole wyboru 14 px, gap 16 px', () => {
    const bez = tloSzkieletu([{ width: '10rem' }, { width: '72px' }], false)
    // kolumna 1: 8 px; kolumna 2: 8 + 10rem + 16
    expect(bez).toContain('calc(8px + 0rem + 0rem) 0 / 7rem')
    expect(bez).toContain('calc(24px + 10rem + 0px) 0 / 36px')
    const z = tloSzkieletu([{ width: '10rem' }], true)
    expect(z).toContain('calc(38px + 0rem + 0rem) 0 / 7rem')
  })

  it('pasek ma 50 do 70% szerokosci kolumny', () => {
    const tlo = tloSzkieletu([{ width: '100px' }, { width: '100px' }], false)
    expect(tlo).toContain('calc(8px + 0rem + 0px) 0 / 70px')
    expect(tlo).toContain('calc(124px + 0rem + 0px) 0 / 50px')
  })

  it('kolumna wyrownana do prawej albo srodka: pasek przy tresci komorki', () => {
    const tlo = tloSzkieletu([{ width: '100px', align: 'right' }, { width: '100px', align: 'center' }], false)
    expect(tlo).toContain('calc(8px + 0rem + 30px) 0 / 70px')
    expect(tlo).toContain('calc(124px + 0rem + 25px) 0 / 50px')
  })

  it('kolumna bez stalej szerokosci (fr) konczy paski, kreska zostaje', () => {
    const tlo = tloSzkieletu([{ width: '5rem' }, { width: 2 }, { width: '5rem' }], false)
    expect(warstwy(tlo)).toHaveLength(1 + 1)
    expect(tloSzkieletu([], false)).toContain('var(--outline-gray-1)')
  })
})
