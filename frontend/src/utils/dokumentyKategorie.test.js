import { grupujDokumenty, kluczSekcji, wierszeBiblioteki } from './dokumentyKategorie'

describe('grupujDokumenty', () => {
  it('puste wejście → []', () => {
    expect(grupujDokumenty([], [])).toEqual([])
    expect(grupujDokumenty([], ['Wzory umów'])).toEqual([])
  })

  it('kolejność wg kategorie, nie wg pierwszego wystąpienia w dokumenty', () => {
    const dokumenty = [
      { name: 'a', kategoria: 'Formularze' },
      { name: 'b', kategoria: 'Wzory umów' },
    ]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów', 'Karty katalogowe', 'Formularze'])
    expect(wynik.map((g) => g.kategoria)).toEqual(['Wzory umów', 'Formularze'])
  })

  it('puste grupy (kategoria z listy bez dokumentów) są pomijane', () => {
    const dokumenty = [{ name: 'a', kategoria: 'Formularze' }]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów', 'Karty katalogowe', 'Formularze'])
    expect(wynik).toEqual([{ kategoria: 'Formularze', dokumenty: [dokumenty[0]] }])
  })

  it('nieznana kategoria (spoza listy) trafia do grupy ""', () => {
    const dokumenty = [{ name: 'a', kategoria: 'Coś nieznanego' }]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów'])
    expect(wynik).toEqual([{ kategoria: '', dokumenty: [dokumenty[0]] }])
  })

  it('pusta kategoria ("" albo brak pola) trafia do grupy ""', () => {
    const dokumenty = [
      { name: 'a', kategoria: '' },
      { name: 'b' },
    ]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów'])
    expect(wynik).toEqual([{ kategoria: '', dokumenty }])
  })

  it('grupa "" zawsze na końcu, nawet gdy jej dokumenty poprzedzają znane kategorie na wejściu', () => {
    const dokumenty = [
      { name: 'x', kategoria: '' },
      { name: 'a', kategoria: 'Formularze' },
      { name: 'b', kategoria: 'Wzory umów' },
    ]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów', 'Formularze'])
    expect(wynik.map((g) => g.kategoria)).toEqual(['Wzory umów', 'Formularze', ''])
  })

  it('kolejność wewnątrz grupy zachowana (serwer już sortuje po kolejnosc, tytul)', () => {
    const dokumenty = [
      { name: 'b', kategoria: 'Wzory umów', kolejnosc: 120 },
      { name: 'a', kategoria: 'Wzory umów', kolejnosc: 110 },
      { name: 'c', kategoria: 'Wzory umów', kolejnosc: 130 },
    ]
    const wynik = grupujDokumenty(dokumenty, ['Wzory umów'])
    expect(wynik[0].dokumenty.map((d) => d.name)).toEqual(['b', 'a', 'c'])
  })

  it('nie mutuje wejściowych tablic/obiektów', () => {
    const dokumenty = [
      { name: 'a', kategoria: 'Formularze' },
      { name: 'b', kategoria: '' },
    ]
    const kategorie = ['Wzory umów', 'Formularze']
    const kopiaDokumentow = JSON.parse(JSON.stringify(dokumenty))
    const kopiaKategorii = [...kategorie]

    grupujDokumenty(dokumenty, kategorie)

    expect(dokumenty).toEqual(kopiaDokumentow)
    expect(kategorie).toEqual(kopiaKategorii)
  })

  it('same puste kategorie (kształt Czystego Powietrza) → jedna grupa ""', () => {
    const dokumenty = [
      { name: 'a', kategoria: '' },
      { name: 'b', kategoria: '' },
      { name: 'c', kategoria: '' },
    ]
    const wynik = grupujDokumenty(dokumenty, [])
    expect(wynik).toEqual([{ kategoria: '', dokumenty }])
  })

  it('kategorie undefined/null traktowane jak []', () => {
    const dokumenty = [{ name: 'a', kategoria: 'Formularze' }]
    expect(grupujDokumenty(dokumenty, undefined)).toEqual([{ kategoria: '', dokumenty }])
    expect(grupujDokumenty(dokumenty, null)).toEqual([{ kategoria: '', dokumenty }])
  })

  it('dokumenty undefined/null traktowane jak []', () => {
    expect(grupujDokumenty(undefined, ['Wzory umów'])).toEqual([])
    expect(grupujDokumenty(null, ['Wzory umów'])).toEqual([])
  })
})

describe('wierszeBiblioteki (ops#438: foldery i zwijanie)', () => {
  const KATEGORIE = ['Karty katalogowe', 'Karty gwarancyjne', 'Formularze']
  const FOLDERY = ['Sigenergy', 'Hoymiles', 'Solax']
  const opis = (wiersze) =>
    wiersze.map((w) => (w.typ === 'dokument' ? `d:${w.doc.name}` : `${w.typ}:${w.nazwa}`))

  const dokumenty = [
    { name: 'k1', kategoria: 'Karty katalogowe' },
    { name: 'g-solax', kategoria: 'Karty gwarancyjne', folder: 'Solax' },
    { name: 'g-luzem', kategoria: 'Karty gwarancyjne', folder: '' },
    { name: 'g-hoy1', kategoria: 'Karty gwarancyjne', folder: 'Hoymiles', nowosc: true },
    { name: 'g-hoy2', kategoria: 'Karty gwarancyjne', folder: 'Hoymiles' },
    { name: 'x', kategoria: '' },
  ]

  it('domyślnie (nic nie rozwinięte) tylko nagłówki kategorii, z liczbą', () => {
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, new Set())
    expect(opis(wiersze)).toEqual(['kategoria:Karty katalogowe', 'kategoria:Karty gwarancyjne', 'kategoria:'])
    expect(wiersze.map((w) => w.liczba)).toEqual([1, 4, 1])
    expect(wiersze.every((w) => w.rozwinieta === false)).toBe(true)
  })

  it('rozwinięta kategoria: najpierw dokumenty bez folderu, potem foldery w kolejności opcji, pusty folder pominięty', () => {
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, rozwiniete)
    expect(opis(wiersze)).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'd:g-luzem',
      'folder:Hoymiles',
      'folder:Solax',
      'kategoria:',
    ])
    const hoymiles = wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Hoymiles')
    expect(hoymiles.liczba).toBe(2)
    expect(hoymiles.rozwinieta).toBe(false)
  })

  it('rozwinięty folder pokazuje swoje dokumenty z wcięciem, w kolejności z serwera', () => {
    const rozwiniete = new Set([
      kluczSekcji('Karty gwarancyjne'),
      kluczSekcji('Karty gwarancyjne', 'Hoymiles'),
    ])
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, rozwiniete)
    expect(opis(wiersze)).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'd:g-luzem',
      'folder:Hoymiles',
      'd:g-hoy1',
      'd:g-hoy2',
      'folder:Solax',
      'kategoria:',
    ])
    expect(wiersze.find((w) => w.typ === 'dokument' && w.doc.name === 'g-hoy1').wFolderze).toBe(true)
    expect(wiersze.find((w) => w.typ === 'dokument' && w.doc.name === 'g-luzem').wFolderze).toBe(false)
  })

  it('rozwinięty folder w zwiniętej kategorii nic nie pokazuje', () => {
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne', 'Hoymiles')])
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, rozwiniete)
    expect(opis(wiersze)).toEqual(['kategoria:Karty katalogowe', 'kategoria:Karty gwarancyjne', 'kategoria:'])
  })

  it('kropka nowości tylko na zwiniętym nagłówku, który zawiera nowość (także w folderze)', () => {
    const zwiniete = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, new Set())
    expect(zwiniete.map((w) => w.nowosc)).toEqual([false, true, false])

    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, rozwiniete)
    expect(wiersze.find((w) => w.nazwa === 'Karty gwarancyjne').nowosc).toBe(false)
    expect(wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Hoymiles').nowosc).toBe(true)
    expect(wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Solax').nowosc).toBe(false)
  })

  it('nieznany folder (spoza opcji) traktowany jak brak folderu', () => {
    const rozwiniete = new Set([kluczSekcji('Formularze')])
    const wiersze = wierszeBiblioteki(
      [{ name: 'f', kategoria: 'Formularze', folder: 'Stary' }],
      KATEGORIE,
      FOLDERY,
      rozwiniete,
    )
    expect(opis(wiersze)).toEqual(['kategoria:Formularze', 'd:f'])
  })

  it('grupa Pozostałe zwija się tak samo i ma własny klucz', () => {
    const wiersze = wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, new Set([kluczSekcji('')]))
    expect(opis(wiersze).slice(-2)).toEqual(['kategoria:', 'd:x'])
  })

  it('klucze sekcji: kategoria i folder nigdy się nie zderzają', () => {
    expect(kluczSekcji('Solax')).not.toEqual(kluczSekcji('', 'Solax'))
    expect(kluczSekcji('A', 'B')).not.toEqual(kluczSekcji('A/B'))
  })

  it('foldery undefined/null i brak pola folder: wszystko bezpośrednio w kategorii', () => {
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    const wiersze = wierszeBiblioteki(
      [{ name: 'a', kategoria: 'Karty gwarancyjne' }, { name: 'b', kategoria: 'Karty gwarancyjne', folder: 'Solax' }],
      KATEGORIE,
      null,
      rozwiniete,
    )
    expect(opis(wiersze)).toEqual(['kategoria:Karty gwarancyjne', 'd:a', 'd:b'])
  })

  it('nie mutuje wejścia', () => {
    const kopia = JSON.parse(JSON.stringify(dokumenty))
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    wierszeBiblioteki(dokumenty, KATEGORIE, FOLDERY, rozwiniete)
    expect(dokumenty).toEqual(kopia)
    expect([...rozwiniete]).toEqual([kluczSekcji('Karty gwarancyjne')])
  })
})
