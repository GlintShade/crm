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
