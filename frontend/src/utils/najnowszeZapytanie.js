// ops#436: "najnowsze zapytanie wygrywa" dla zasobu listy (createResource,
// opcja `resourceFetcher`). Nowe zapytanie z innymi parametrami przerywa
// poprzednie; poprzednie wywolanie nigdy sie nie rozstrzyga, wiec frappe-ui nie
// zapisuje jego danych ani nie zdejmuje `loading` przed najnowszym. Te same
// parametry w toku dolaczaja do trwajacego zapytania zamiast slac drugie.

const nigdy = () => new Promise(() => {})

export function najnowszeWygrywa(pobierz) {
  let numer = 0
  let biezace = null // { klucz, zadanie, kontroler }
  return (opcje) => {
    const moj = ++numer
    const klucz = JSON.stringify(opcje.params ?? null)
    if (biezace?.klucz !== klucz) {
      biezace?.kontroler.abort()
      const kontroler = new AbortController()
      const signal =
        opcje.signal && AbortSignal.any
          ? AbortSignal.any([opcje.signal, kontroler.signal])
          : kontroler.signal
      const wpis = { klucz, kontroler, zadanie: pobierz({ ...opcje, signal }) }
      const zwolnij = () => biezace === wpis && (biezace = null)
      wpis.zadanie.then(zwolnij, zwolnij)
      biezace = wpis
    }
    return biezace.zadanie.then(
      (wynik) => (moj === numer ? wynik : nigdy()),
      (blad) => {
        if (moj === numer) throw blad
        return nigdy()
      },
    )
  }
}
