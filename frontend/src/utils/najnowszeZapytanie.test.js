import { describe, it, expect, vi } from 'vitest'
import { najnowszeWygrywa } from './najnowszeZapytanie'

// Zapytanie sterowane recznie: resolve/reject z testu, abort widoczny w `przerwane`.
function sterowane() {
  const wywolania = []
  const pobierz = (opcje) =>
    new Promise((ok, blad) => {
      const w = { opcje, ok, blad, przerwane: false }
      opcje.signal?.addEventListener('abort', () => {
        w.przerwane = true
        blad(Object.assign(new Error('aborted'), { name: 'AbortError' }))
      })
      wywolania.push(w)
    })
  return { pobierz, wywolania }
}
const czekaj = () => new Promise((ok) => setTimeout(ok, 0))

describe('najnowszeWygrywa', () => {
  it('pojedyncze zapytanie zwraca wynik', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const p = f({ params: { a: 1 } })
    wywolania[0].ok('dane')
    await expect(p).resolves.toBe('dane')
  })

  it('nowsze inne zapytanie przerywa starsze, a starsze nigdy sie nie rozstrzyga', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const stare = vi.fn()
    f({ params: { filtr: 1 } }).then(stare, stare)
    const nowe = f({ params: { filtr: 2 } })
    expect(wywolania).toHaveLength(2)
    expect(wywolania[0].przerwane).toBe(true)
    wywolania[1].ok('wynik 2')
    await expect(nowe).resolves.toBe('wynik 2')
    await czekaj()
    expect(stare).not.toHaveBeenCalled()
  })

  it('starsza odpowiedz, ktora przyszla po nowszej, jest ignorowana', async () => {
    // fetcher bez obslugi abort: odpowiedz starego przychodzi mimo przerwania
    const wywolania = []
    const pobierz = () => new Promise((ok) => wywolania.push(ok))
    const f = najnowszeWygrywa(pobierz)
    const stare = vi.fn()
    f({ params: { filtr: 1 } }).then(stare)
    const nowe = f({ params: { filtr: 2 } })
    wywolania[1]('wynik 2')
    wywolania[0]('wynik 1')
    await expect(nowe).resolves.toBe('wynik 2')
    await czekaj()
    expect(stare).not.toHaveBeenCalled()
  })

  it('te same parametry w toku: bez drugiego zapytania, wynik dostaje najnowsze wywolanie', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const pierwsze = vi.fn()
    f({ params: { a: 1, b: [1, 2] } }).then(pierwsze)
    const drugie = f({ params: { a: 1, b: [1, 2] } })
    expect(wywolania).toHaveLength(1)
    expect(wywolania[0].przerwane).toBe(false)
    wywolania[0].ok('dane')
    await expect(drugie).resolves.toBe('dane')
    await czekaj()
    expect(pierwsze).not.toHaveBeenCalled()
  })

  it('te same parametry po zakonczeniu: nowe zapytanie (odswiezenie)', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const p1 = f({ params: { a: 1 } })
    wywolania[0].ok('raz')
    await p1
    const p2 = f({ params: { a: 1 } })
    expect(wywolania).toHaveLength(2)
    wywolania[1].ok('dwa')
    await expect(p2).resolves.toBe('dwa')
  })

  it('blad najnowszego zapytania dochodzi do wolajacego', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const p = f({ params: { a: 1 } })
    wywolania[0].blad(new Error('403'))
    await expect(p).rejects.toThrow('403')
  })

  it('blad przerwanego starszego zapytania nie dochodzi do nikogo', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const stare = vi.fn()
    f({ params: { a: 1 } }).then(stare, stare)
    const nowe = f({ params: { a: 2 } })
    wywolania[1].ok('ok')
    await expect(nowe).resolves.toBe('ok')
    await czekaj()
    expect(stare).not.toHaveBeenCalled()
  })

  it('wlasny abort zasobu (opcje.signal) nadal przerywa zapytanie', async () => {
    const { pobierz, wywolania } = sterowane()
    const f = najnowszeWygrywa(pobierz)
    const k = new AbortController()
    const p = f({ params: { a: 1 }, signal: k.signal })
    k.abort()
    expect(wywolania[0].przerwane).toBe(true)
    await expect(p).rejects.toMatchObject({ name: 'AbortError' })
  })
})
