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
