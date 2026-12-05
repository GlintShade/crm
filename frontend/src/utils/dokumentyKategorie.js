// Logika czysta (bez importu z barrela @/utils, bez frappe-ui, bez __() na
// poziomie modułu -- ten sam powód co w utils/aktualizacje.js: __() wolno
// wywoływać tylko wewnątrz komponentu) biblioteki dokumentów OZE
// (`DokumentyLista.vue`): drzewo kategorii i folderów (`Volteo Dokument
// Sekcja`, ops#438), zwijanie sekcji, walidacja nazw.
//
// Kontrakt: serwer (`crm.api.dokumenty.dokumenty_lista`) już sortuje dokumenty
// po `kolejnosc, tytul`, a `sekcje` zwraca jako drzewo w kolejności
// wyświetlania: `[{ name, nazwa, foldery: [{ name, nazwa }] }]`. Ten moduł nie
// sortuje niczego ponownie.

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
 * Nazwy folderów wybranej kategorii, w kolejności (opcje selecta "Folder").
 *
 * @param {Array<object>} sekcje - drzewo z serwera.
 * @param {string} kategoria
 * @returns {Array<string>}
 */
export function folderyKategorii(sekcje, kategoria) {
  const kat = (sekcje || []).find((k) => k.nazwa === kategoria)
  return kat ? (kat.foldery || []).map((f) => f.nazwa) : []
}

/**
 * Walidacja nazwy kategorii albo folderu, ta sama co na serwerze (serwer i tak
 * sprawdza ponownie). Zwraca kod błędu, który komponent tłumaczy na tekst:
 * '' (poprawna), 'pusta', 'ukosnik', 'za-dluga', 'zajeta'.
 *
 * @param {string} nazwa
 * @param {Array<string>} rodzenstwo - nazwy sąsiednich sekcji (bez edytowanej).
 * @returns {string}
 */
export function bladNazwySekcji(nazwa, rodzenstwo) {
  const czysta = (nazwa || '').trim()
  if (!czysta) return 'pusta'
  if (czysta.includes('/')) return 'ukosnik'
  if (czysta.length > 140) return 'za-dluga'
  const male = czysta.toLowerCase()
  if ((rodzenstwo || []).some((n) => (n || '').toLowerCase() === male)) return 'zajeta'
  return ''
}

/**
 * Spłaszcza bibliotekę OZE do listy wierszy do wyrenderowania (ops#438):
 * nagłówek kategorii, pod nim (gdy rozwinięta) dokumenty bez folderu, potem
 * foldery w kolejności drzewa, pod folderem (gdy rozwinięty) jego dokumenty.
 * Dokument z kategorią spoza drzewa trafia do grupy "Pozostałe" (nazwa ''),
 * zawsze na końcu i tylko gdy taki dokument istnieje. Dokument z folderem spoza
 * swojej kategorii liczy się jak bez folderu. Kolejność dokumentów w grupie
 * zostaje ta z serwera.
 *
 * Pusta kategoria i pusty folder są pokazywane tylko przy `pokazPuste` (admin,
 * żeby mógł je wypełnić albo usunąć); handlowiec ich nie widzi.
 *
 * Nagłówek: `{ typ: 'kategoria'|'folder', klucz, nazwa, sekcja, kategoria,
 * liczba, nowosc, rozwinieta, pierwsza, ostatnia }`. `sekcja` to `name` wiersza
 * `Volteo Dokument Sekcja` (null dla "Pozostałe"), `kategoria` to nazwa
 * kategorii nadrzędnej folderu ('' dla kategorii). `nowosc` jest true tylko
 * na zwiniętej sekcji, w której jest dokument z `nowosc`. `pierwsza`/`ostatnia`
 * mówią, czy sekcja jest na brzegu rodzeństwa (menu W górę/W dół).
 * Dokument: `{ typ: 'dokument', klucz, doc, wFolderze }`.
 *
 * Nie mutuje wejścia.
 *
 * @param {Array<object>} dokumenty - wiersze z serwera (`kategoria`, `folder`, `nowosc`).
 * @param {Array<object>} sekcje - drzewo z serwera.
 * @param {Set<string>} rozwiniete - klucze `kluczSekcji` rozwiniętych sekcji.
 * @param {boolean} [pokazPuste=false]
 * @returns {Array<object>}
 */
export function wierszeBiblioteki(dokumenty, sekcje, rozwiniete, pokazPuste = false) {
  const docs = dokumenty || []
  const kategorie = sekcje || []

  const naglowek = (typ, klucz, nazwa, docsSekcji, dodatki) => {
    const rozwinieta = rozwiniete.has(klucz)
    return {
      typ,
      klucz,
      nazwa,
      liczba: docsSekcji.length,
      nowosc: !rozwinieta && docsSekcji.some((d) => d.nowosc),
      rozwinieta,
      ...dodatki,
    }
  }
  const wiersz = (doc, wFolderze) => ({ typ: 'dokument', klucz: doc.name, doc, wFolderze })

  const wiersze = kategorie.flatMap((kat, i) => {
    const wKategorii = docs.filter((d) => (d.kategoria || '') === kat.nazwa)
    if (!wKategorii.length && !pokazPuste) return []

    const foldery = kat.foldery || []
    const naglowekKategorii = naglowek('kategoria', kluczSekcji(kat.nazwa), kat.nazwa, wKategorii, {
      sekcja: kat.name,
      kategoria: '',
      pierwsza: i === 0,
      ostatnia: i === kategorie.length - 1,
    })
    if (!naglowekKategorii.rozwinieta) return [naglowekKategorii]

    const nazwyFolderow = foldery.map((f) => f.nazwa)
    const bezFolderu = wKategorii.filter((d) => !nazwyFolderow.includes(d.folder || ''))
    const wFolderach = foldery.flatMap((folder, j) => {
      const wFolderze = wKategorii.filter((d) => d.folder === folder.nazwa)
      if (!wFolderze.length && !pokazPuste) return []
      const naglowekFolderu = naglowek(
        'folder',
        kluczSekcji(kat.nazwa, folder.nazwa),
        folder.nazwa,
        wFolderze,
        {
          sekcja: folder.name,
          kategoria: kat.nazwa,
          pierwsza: j === 0,
          ostatnia: j === foldery.length - 1,
        },
      )
      return [
        naglowekFolderu,
        ...(naglowekFolderu.rozwinieta ? wFolderze.map((d) => wiersz(d, true)) : []),
      ]
    })
    return [naglowekKategorii, ...bezFolderu.map((d) => wiersz(d, false)), ...wFolderach]
  })

  const nazwyKategorii = kategorie.map((k) => k.nazwa)
  const pozostale = docs.filter((d) => !nazwyKategorii.includes(d.kategoria || ''))
  if (!pozostale.length) return wiersze

  const naglowekPozostalych = naglowek('kategoria', kluczSekcji(''), '', pozostale, {
    sekcja: null,
    kategoria: '',
    pierwsza: false,
    ostatnia: false,
  })
  return [
    ...wiersze,
    naglowekPozostalych,
    ...(naglowekPozostalych.rozwinieta ? pozostale.map((d) => wiersz(d, false)) : []),
  ]
}
