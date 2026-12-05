// Logika czysta (bez importu z barrela @/utils, bez frappe-ui, bez __() na
// poziomie modułu -- ten sam powód co w utils/aktualizacje.js: __() wolno
// wywoływać tylko wewnątrz komponentu) grupowania dokumentów biblioteki OZE
// (`DokumentyLista.vue`) po kategorii (`Volteo Dokument.kategoria`, ops#179
// Faza 2).
//
// Kontrakt: serwer (`crm.api.dokumenty.dokumenty_lista`) już sortuje wiersze
// po `kolejnosc, tytul` -- ten moduł tylko GRUPUJE gotowo posortowaną listę,
// nie sortuje jej ponownie ani nie zmienia kolejności wewnątrz grupy.

/**
 * Grupuje dokumenty po kategorii, w kolejności podanej listy `kategorie`
 * (NIE w kolejności pierwszego wystąpienia w `dokumenty`). Puste grupy
 * (kategoria z listy, do której nie trafił żaden dokument) są pomijane.
 * Dokumenty z pustą albo nieznaną kategorią (spoza `kategorie`) trafiają do
 * jednej dodatkowej grupy `{ kategoria: '' }`, zawsze na końcu wyniku, i
 * tylko wtedy, gdy taki dokument w ogóle istnieje.
 *
 * Nie mutuje `dokumenty` ani `kategorie`. `kategorie`/`dokumenty` puste albo
 * `undefined`/`null` traktowane są jak `[]`.
 *
 * @param {Array<object>} dokumenty - wiersze dokumentów (kształt z serwera),
 *   każdy z polem `kategoria` (string, może być puste).
 * @param {Array<string>} kategorie - opcje kategorii w pożądanej kolejności
 *   wyświetlania (z `kategorie_opcje` odpowiedzi listy).
 * @returns {Array<{ kategoria: string, dokumenty: Array<object> }>}
 */
export function grupujDokumenty(dokumenty, kategorie) {
  const listaDokumentow = dokumenty || []
  const listaKategorii = kategorie || []

  const wgKategorii = new Map()
  const pozostale = []

  for (const dokument of listaDokumentow) {
    const kategoria = dokument.kategoria || ''
    if (kategoria && listaKategorii.includes(kategoria)) {
      if (!wgKategorii.has(kategoria)) wgKategorii.set(kategoria, [])
      wgKategorii.get(kategoria).push(dokument)
    } else {
      pozostale.push(dokument)
    }
  }

  const grupy = []
  for (const kategoria of listaKategorii) {
    const wDokumenty = wgKategorii.get(kategoria)
    if (wDokumenty && wDokumenty.length) {
      grupy.push({ kategoria, dokumenty: wDokumenty })
    }
  }

  if (pozostale.length) {
    grupy.push({ kategoria: '', dokumenty: pozostale })
  }

  return grupy
}

/**
 * Klucz sekcji do zapamiętania stanu rozwinięcia (ops#438). Tablica JSON,
 * więc kategoria (1 element) i folder w kategorii (2 elementy) nigdy się nie
 * zderzają, niezależnie od znaków w nazwach.
 *
 * @param {string} kategoria - '' to grupa "Pozostałe".
 * @param {string} [folder]
 * @returns {string}
 */
export function kluczSekcji(kategoria, folder) {
  return JSON.stringify(folder === undefined ? [kategoria] : [kategoria, folder])
}

/**
 * Spłaszcza bibliotekę OZE do listy wierszy do wyrenderowania (ops#438):
 * nagłówek kategorii, pod nim (gdy rozwinięta) dokumenty bez folderu, potem
 * foldery w kolejności `foldery` (pusty folder pominięty), pod folderem (gdy
 * rozwinięty) jego dokumenty. Dokument z folderem spoza `foldery` liczy się
 * jak bez folderu. Kolejność dokumentów w grupie zostaje ta z serwera.
 *
 * Nagłówek ma `liczba` (wszystkie dokumenty w środku) i `nowosc` (true tylko
 * gdy sekcja jest zwinięta i w środku jest dokument z `nowosc`, żeby niebieska
 * plakietka nie znikała bez śladu).
 *
 * Nie mutuje wejścia.
 *
 * @param {Array<object>} dokumenty - wiersze z serwera (pola `kategoria`, `folder`, `nowosc`).
 * @param {Array<string>} kategorie - `kategorie_opcje` w kolejności wyświetlania.
 * @param {Array<string>} foldery - `foldery_opcje` w kolejności wyświetlania.
 * @param {Set<string>} rozwiniete - klucze `kluczSekcji` rozwiniętych sekcji.
 * @returns {Array<object>} wiersze `{ typ: 'kategoria'|'folder', klucz, nazwa, liczba, nowosc, rozwinieta }`
 *   albo `{ typ: 'dokument', klucz, doc, wFolderze }`.
 */
export function wierszeBiblioteki(dokumenty, kategorie, foldery, rozwiniete) {
  const listaFolderow = foldery || []
  const naglowek = (typ, klucz, nazwa, docs) => {
    const rozwinieta = rozwiniete.has(klucz)
    return {
      typ,
      klucz,
      nazwa,
      liczba: docs.length,
      nowosc: !rozwinieta && docs.some((d) => d.nowosc),
      rozwinieta,
    }
  }
  const wiersz = (doc, wFolderze) => ({ typ: 'dokument', klucz: doc.name, doc, wFolderze })

  return grupujDokumenty(dokumenty, kategorie).flatMap(({ kategoria, dokumenty: docs }) => {
    const naglowekKategorii = naglowek('kategoria', kluczSekcji(kategoria), kategoria, docs)
    if (!naglowekKategorii.rozwinieta) return [naglowekKategorii]

    const bezFolderu = docs.filter((d) => !listaFolderow.includes(d.folder || ''))
    const wFolderach = listaFolderow.flatMap((folder) => {
      const wFolderze = docs.filter((d) => d.folder === folder)
      if (!wFolderze.length) return []
      const naglowekFolderu = naglowek('folder', kluczSekcji(kategoria, folder), folder, wFolderze)
      return [
        naglowekFolderu,
        ...(naglowekFolderu.rozwinieta ? wFolderze.map((d) => wiersz(d, true)) : []),
      ]
    })
    return [naglowekKategorii, ...bezFolderu.map((d) => wiersz(d, false)), ...wFolderach]
  })
}
