import {
  bladNazwySekcji,
  folderyKategorii,
  kluczSekcji,
  wierszeBiblioteki,
} from './dokumentyKategorie'

const SEKCJE = [
  { name: 's1', nazwa: 'Karty katalogowe', foldery: [] },
  {
    name: 's2',
    nazwa: 'Karty gwarancyjne',
    foldery: [
      { name: 'f1', nazwa: 'Sigenergy' },
      { name: 'f2', nazwa: 'Hoymiles' },
      { name: 'f3', nazwa: 'Solax' },
    ],
  },
  { name: 's3', nazwa: 'Formularze', foldery: [] },
]

const opis = (wiersze) =>
  wiersze.map((w) => (w.typ === 'dokument' ? `d:${w.doc.name}` : `${w.typ}:${w.nazwa}`))

const wszystkoRozwiniete = (sekcje) =>
  new Set([
    kluczSekcji(''),
    ...sekcje.flatMap((k) => [
      kluczSekcji(k.nazwa),
      ...(k.foldery || []).map((f) => kluczSekcji(k.nazwa, f.nazwa)),
    ]),
  ])

describe('wierszeBiblioteki: grupowanie po kategoriach', () => {
  it('puste wejście → []', () => {
    expect(wierszeBiblioteki([], [], new Set())).toEqual([])
    expect(wierszeBiblioteki(undefined, null, new Set())).toEqual([])
    expect(wierszeBiblioteki([], SEKCJE, new Set())).toEqual([])
  })

  it('kolejność wg drzewa sekcji, nie wg pierwszego wystąpienia w dokumentach', () => {
    const dokumenty = [
      { name: 'a', kategoria: 'Formularze' },
      { name: 'b', kategoria: 'Karty katalogowe' },
    ]
    expect(opis(wierszeBiblioteki(dokumenty, SEKCJE, new Set()))).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Formularze',
    ])
  })

  it('nieznana i pusta kategoria trafiają do "Pozostałe", zawsze na końcu', () => {
    const dokumenty = [
      { name: 'x', kategoria: '' },
      { name: 'y' },
      { name: 'z', kategoria: 'Coś nieznanego' },
      { name: 'a', kategoria: 'Formularze' },
    ]
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, wszystkoRozwiniete(SEKCJE))
    expect(opis(wiersze)).toEqual(['kategoria:Formularze', 'd:a', 'kategoria:', 'd:x', 'd:y', 'd:z'])
    const pozostale = wiersze.find((w) => w.typ === 'kategoria' && w.nazwa === '')
    expect(pozostale.sekcja).toBeNull()
    expect(pozostale.liczba).toBe(3)
  })

  it('kolejność wewnątrz grupy zachowana (serwer już sortuje)', () => {
    const dokumenty = [
      { name: 'b', kategoria: 'Formularze' },
      { name: 'a', kategoria: 'Formularze' },
      { name: 'c', kategoria: 'Formularze' },
    ]
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, wszystkoRozwiniete(SEKCJE))
    expect(opis(wiersze)).toEqual(['kategoria:Formularze', 'd:b', 'd:a', 'd:c'])
  })
})

describe('wierszeBiblioteki: foldery i zwijanie (ops#438)', () => {
  const dokumenty = [
    { name: 'k1', kategoria: 'Karty katalogowe' },
    { name: 'g-solax', kategoria: 'Karty gwarancyjne', folder: 'Solax' },
    { name: 'g-luzem', kategoria: 'Karty gwarancyjne', folder: '' },
    { name: 'g-hoy1', kategoria: 'Karty gwarancyjne', folder: 'Hoymiles', nowosc: true },
    { name: 'g-hoy2', kategoria: 'Karty gwarancyjne', folder: 'Hoymiles' },
    { name: 'x', kategoria: '' },
  ]

  it('domyślnie (nic nie rozwinięte) tylko nagłówki kategorii, z liczbą', () => {
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, new Set())
    expect(opis(wiersze)).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'kategoria:',
    ])
    expect(wiersze.map((w) => w.liczba)).toEqual([1, 4, 1])
    expect(wiersze.every((w) => w.rozwinieta === false)).toBe(true)
  })

  it('rozwinięta kategoria: najpierw dokumenty bez folderu, potem foldery w kolejności drzewa, pusty folder pominięty', () => {
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, rozwiniete)
    expect(opis(wiersze)).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'd:g-luzem',
      'folder:Hoymiles',
      'folder:Solax',
      'kategoria:',
    ])
    const hoymiles = wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Hoymiles')
    expect(hoymiles).toMatchObject({
      liczba: 2,
      rozwinieta: false,
      sekcja: 'f2',
      kategoria: 'Karty gwarancyjne',
    })
  })

  it('rozwinięty folder pokazuje swoje dokumenty z wcięciem, w kolejności z serwera', () => {
    const rozwiniete = new Set([
      kluczSekcji('Karty gwarancyjne'),
      kluczSekcji('Karty gwarancyjne', 'Hoymiles'),
    ])
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, rozwiniete)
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
    expect(opis(wierszeBiblioteki(dokumenty, SEKCJE, rozwiniete))).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'kategoria:',
    ])
  })

  it('kropka nowości tylko na zwiniętym nagłówku, który zawiera nowość (także w folderze)', () => {
    const zwiniete = wierszeBiblioteki(dokumenty, SEKCJE, new Set())
    expect(zwiniete.map((w) => w.nowosc)).toEqual([false, true, false])

    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, new Set([kluczSekcji('Karty gwarancyjne')]))
    expect(wiersze.find((w) => w.nazwa === 'Karty gwarancyjne').nowosc).toBe(false)
    expect(wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Hoymiles').nowosc).toBe(true)
    expect(wiersze.find((w) => w.typ === 'folder' && w.nazwa === 'Solax').nowosc).toBe(false)
  })

  it('folder spoza swojej kategorii traktowany jak brak folderu', () => {
    const wiersze = wierszeBiblioteki(
      [
        { name: 'f', kategoria: 'Formularze', folder: 'Stary' },
        { name: 'g', kategoria: 'Formularze', folder: 'Solax' },
      ],
      SEKCJE,
      new Set([kluczSekcji('Formularze')]),
    )
    expect(opis(wiersze)).toEqual(['kategoria:Formularze', 'd:f', 'd:g'])
  })

  it('grupa Pozostałe zwija się tak samo i ma własny klucz', () => {
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, new Set([kluczSekcji('')]))
    expect(opis(wiersze).slice(-2)).toEqual(['kategoria:', 'd:x'])
  })

  it('klucze sekcji: kategoria i folder nigdy się nie zderzają', () => {
    expect(kluczSekcji('Solax')).not.toEqual(kluczSekcji('', 'Solax'))
    expect(kluczSekcji('A', 'B')).not.toEqual(kluczSekcji('A/B'))
  })

  it('nie mutuje wejścia', () => {
    const kopiaDok = JSON.parse(JSON.stringify(dokumenty))
    const kopiaSekcji = JSON.parse(JSON.stringify(SEKCJE))
    const rozwiniete = new Set([kluczSekcji('Karty gwarancyjne')])
    wierszeBiblioteki(dokumenty, SEKCJE, rozwiniete, true)
    expect(dokumenty).toEqual(kopiaDok)
    expect(SEKCJE).toEqual(kopiaSekcji)
    expect([...rozwiniete]).toEqual([kluczSekcji('Karty gwarancyjne')])
  })
})

describe('wierszeBiblioteki: puste sekcje admin vs handlowiec', () => {
  const dokumenty = [{ name: 'h', kategoria: 'Karty gwarancyjne', folder: 'Hoymiles' }]

  it('handlowiec nie widzi pustych kategorii ani folderów', () => {
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, wszystkoRozwiniete(SEKCJE))
    expect(opis(wiersze)).toEqual(['kategoria:Karty gwarancyjne', 'folder:Hoymiles', 'd:h'])
  })

  it('admin widzi wszystkie kategorie i foldery, także puste, z liczbą 0', () => {
    const wiersze = wierszeBiblioteki(dokumenty, SEKCJE, wszystkoRozwiniete(SEKCJE), true)
    expect(opis(wiersze)).toEqual([
      'kategoria:Karty katalogowe',
      'kategoria:Karty gwarancyjne',
      'folder:Sigenergy',
      'folder:Hoymiles',
      'd:h',
      'folder:Solax',
      'kategoria:Formularze',
    ])
    expect(wiersze.find((w) => w.nazwa === 'Karty katalogowe').liczba).toBe(0)
  })

  it('pierwsza/ostatnia wśród rodzeństwa (menu W górę/W dół)', () => {
    const wiersze = wierszeBiblioteki([], SEKCJE, wszystkoRozwiniete(SEKCJE), true)
    const flagi = Object.fromEntries(wiersze.map((w) => [w.nazwa, [w.pierwsza, w.ostatnia]]))
    expect(flagi['Karty katalogowe']).toEqual([true, false])
    expect(flagi['Karty gwarancyjne']).toEqual([false, false])
    expect(flagi['Formularze']).toEqual([false, true])
    expect(flagi['Sigenergy']).toEqual([true, false])
    expect(flagi['Solax']).toEqual([false, true])
  })

  it('kategoria bez pola foldery w drzewie działa', () => {
    const wiersze = wierszeBiblioteki(
      [{ name: 'a', kategoria: 'Nowa', folder: 'X' }],
      [{ name: 'n', nazwa: 'Nowa' }],
      new Set([kluczSekcji('Nowa')]),
    )
    expect(opis(wiersze)).toEqual(['kategoria:Nowa', 'd:a'])
  })
})

describe('folderyKategorii', () => {
  it('foldery wybranej kategorii w kolejności drzewa', () => {
    expect(folderyKategorii(SEKCJE, 'Karty gwarancyjne')).toEqual(['Sigenergy', 'Hoymiles', 'Solax'])
  })

  it('kategoria bez folderów, nieznana albo pusta → []', () => {
    expect(folderyKategorii(SEKCJE, 'Formularze')).toEqual([])
    expect(folderyKategorii(SEKCJE, 'Nie ma')).toEqual([])
    expect(folderyKategorii(SEKCJE, '')).toEqual([])
    expect(folderyKategorii(null, 'Formularze')).toEqual([])
  })
})

describe('bladNazwySekcji', () => {
  it('poprawna nazwa → ""', () => {
    expect(bladNazwySekcji('Huawei', ['Sigenergy', 'Solax'])).toBe('')
    expect(bladNazwySekcji('  Huawei  ', [])).toBe('')
  })

  it('pusta albo same spacje', () => {
    expect(bladNazwySekcji('', [])).toBe('pusta')
    expect(bladNazwySekcji('   ', [])).toBe('pusta')
    expect(bladNazwySekcji(undefined, [])).toBe('pusta')
  })

  it('ukośnik niedozwolony', () => {
    expect(bladNazwySekcji('Sigen/Hoy', [])).toBe('ukosnik')
  })

  it('najwyżej 140 znaków', () => {
    expect(bladNazwySekcji('a'.repeat(140), [])).toBe('')
    expect(bladNazwySekcji('a'.repeat(141), [])).toBe('za-dluga')
  })

  it('zajęta wśród rodzeństwa, bez względu na wielkość liter i spacje', () => {
    expect(bladNazwySekcji('solax ', ['Sigenergy', 'Solax'])).toBe('zajeta')
  })
})
