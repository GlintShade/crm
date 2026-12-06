// ops#433: elementy wirtualnej listy (ListRows.vue). Wirtualizator rysuje tylko
// widoczne elementy, wiec lista grup jest splaszczana do jednej tablicy:
// naglowek grupy, wiersze, "Ladowanie...", "Pokaz kolejne".

// Szacowane wysokosci w px (wiersz frappe-ui 40 + kreska 1); rzeczywiste mierzy measureElement.
export const WYSOKOSCI = {
  naglowek: 33,
  wiersz: 41,
  ladowanie: 44,
  wiecej: 37,
  pusty: 28,
}

/**
 * Zwraca tablice elementow `{ typ, key, row?, grupa?, klasa }`.
 * Lista plaska: jeden element na wiersz. Lista grup: naglowek, a dla rozwinietej
 * grupy jej tresc; pierwszy element tresci dostaje `pt-2`, ostatni `pb-5`
 * (zamiast mt-2 / mb-5 kontenera ListGroupRows, bo pomiar nie liczy marginesow).
 */
export function elementyListy(rows, pogrupowane) {
  if (!pogrupowane) {
    return rows.map((row) => ({ typ: 'wiersz', key: row.name, row, klasa: '' }))
  }
  return rows.flatMap((grupa) => {
    const naglowek = { typ: 'naglowek', key: `g:${grupa.group}`, grupa, klasa: '' }
    if (grupa.collapsed) return [naglowek]
    const tresc = [
      ...grupa.rows.map((row) => ({ typ: 'wiersz', key: `w:${grupa.group}:${row.name}`, row })),
      ...(grupa.loading && !grupa.rows.length ? [{ typ: 'ladowanie', key: `l:${grupa.group}` }] : []),
      ...(grupa.hasMore ? [{ typ: 'wiecej', key: `m:${grupa.group}` }] : []),
    ]
    const zOdstepem = tresc.length ? tresc : [{ typ: 'pusty', key: `p:${grupa.group}` }]
    const ostatni = zOdstepem.length - 1
    return [
      naglowek,
      ...zOdstepem.map((e, i) => ({
        ...e,
        grupa,
        klasa: [i === 0 ? 'pt-2' : '', i === ostatni ? 'pb-5' : ''].join(' ').trim(),
      })),
    ]
  })
}

// ops#436: rysowanie wierszy porcjami (ListRows.vue). Jedna porcja miesci sie w
// budzecie czasu, po niej przegladarka obsluguje klikniecia i rysuje klatke.
export const BUDZET_PORCJI_MS = 30

/** Liczba wierszy w porcji przy zmierzonym koszcie jednego wiersza (ms). */
export function ilePorcja(msNaWiersz, budzet = BUDZET_PORCJI_MS) {
  return Math.max(1, Math.floor(budzet / Math.max(msNaWiersz, 0.5)))
}

/**
 * Wiersze z `widoczne` ({ v, e } wirtualizatora), ktorych nie narysowano jeszcze
 * z aktualnymi danymi (`przyjete`: klucz -> wiersz). Kolejnosc: od pierwszego
 * elementu w oknie przewijania (`przesuniecie` px) w dol, potem zapas nad oknem.
 */
export function doDorysowania(widoczne, przesuniecie, przyjete) {
  const start = Math.max(0, widoczne.findIndex((x) => x.v.end > przesuniecie))
  return [...widoczne.slice(start), ...widoczne.slice(0, start).reverse()]
    .map((x) => x.e)
    .filter((e) => e.typ === 'wiersz' && przyjete.get(e.key) !== e.row)
}

/** Oddaje sterowanie przegladarce: scheduler.yield(), MessageChannel albo setTimeout 0. */
export function oddajSterowanie() {
  if (globalThis.scheduler?.yield) return globalThis.scheduler.yield()
  if (typeof MessageChannel !== 'undefined') {
    return new Promise((ok) => {
      const kanal = new MessageChannel()
      kanal.port1.onmessage = () => ok()
      kanal.port2.postMessage(null)
    })
  }
  return new Promise((ok) => setTimeout(ok, 0))
}

// Szkielet wiersza (ListRows.vue): tlo pustych miejsc listy, kafel co wysokosc
// wiersza. Geometria jak ListRow frappe-ui: siatka px-2 (8 px), gap-4 (16 px),
// pole wyboru 14 px, wiersz 40 px, kreska 1 px wcieta mx-2, kolor outline-gray-1.
const KOLOR_PASKA = 'var(--surface-gray-3)'
const UDZIAL_PASKA = [0.7, 0.5, 0.6]
const SZEROKOSC_STALA = /^(\d*\.?\d+)(px|rem)$/
// pasek tam, gdzie tresc komorki (alignmentMap frappe-ui)
const WYROWNANIE = { right: 1, end: 1, center: 0.5, middle: 0.5 }

/**
 * Wartosc `background` (same gradienty, kolory z tokenow motywu): na kazda
 * kolumne jeden pasek 50 do 70% jej szerokosci, wysrodkowany w pionie, plus
 * kreska wiersza. Przegladarka maluje to sama przy przewijaniu. Jedna warstwa
 * na kolumne: zaokraglone konce (dwa gradienty wiecej) mierzalnie wydluzaly
 * malowanie przy wczytaniu listy.
 */
export function tloSzkieletu(kolumny, zaznaczanie) {
  const h = WYSOKOSCI.wiersz
  const kafel = `${h}px repeat-y`
  const srodek = (h - 1) / 2
  const pasek = `${KOLOR_PASKA} ${srodek - 6}px ${srodek + 6}px`
  const warstwy = []
  const x = { px: zaznaczanie ? 8 + 14 + 16 : 8, rem: 0 }
  for (const [i, k] of kolumny.entries()) {
    const m = SZEROKOSC_STALA.exec(String(k.width ?? ''))
    // shortcut: za kolumna fr (liczba) pozycji nie znamy, wiec paski koncza sie na niej; lista leadow ma same rem/px
    if (!m) break
    const [, n, jedn] = m
    const udzial = UDZIAL_PASKA[i % 3]
    const wcieto = +(n * (1 - udzial) * (WYROWNANIE[k.align] ?? 0)).toFixed(3)
    const lewo = `${x.px}px + ${x.rem}rem + ${wcieto}${jedn}`
    const szer = `${+(n * udzial).toFixed(3)}${jedn}`
    warstwy.push(
      `linear-gradient(transparent ${srodek - 6}px, ${pasek}, transparent ${srodek + 6}px) calc(${lewo}) 0 / ${szer} ${kafel}`,
    )
    x[jedn] += +n
    x.px += 16
  }
  warstwy.push(
    `linear-gradient(transparent ${h - 1}px, var(--outline-gray-1) ${h - 1}px) 8px 0 / calc(100% - 16px) ${kafel}`,
  )
  return warstwy.join(', ')
}
