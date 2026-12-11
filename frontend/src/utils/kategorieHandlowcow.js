// Kategorie handlowców (ops#393) i ich kolory. Ten sam kolor w Ustawieniach i w zakładce Leady.
export const KATEGORIE = ['Priorytet', 'Standard', 'Nie umawiać']

const KOLORY = {
  Priorytet: { wypelnienie: '#e2ab12', obwodka: '#e2ab12' },
  Standard: { wypelnienie: '#ffffff', obwodka: '#3b4252' },
  'Nie umawiać': { wypelnienie: '#6f7783', obwodka: '#6f7783' },
}

export function kolorKategorii(k) {
  return KOLORY[k] ? { ...KOLORY[k] } : null
}

const SLUGI = { Priorytet: 'priorytet', Standard: 'standard', 'Nie umawiać': 'nie-umawiac' }

export function slugKategorii(k) {
  return SLUGI[k] || ''
}

/** Klasa paska wiersza listy (style w LeadsListView.vue); brak kategorii: bez klasy. */
export function klasaWiersza(k) {
  return SLUGI[k] ? `kat-${SLUGI[k]}` : ''
}

/**
 * Klasa wiersza listy leadów: pasek kategorii plus czerwone tło leada "Wymaga uwagi" (ops#439).
 * Token `bg-surface-red-2` sam zmienia wartość w ciemnym motywie; `lead-wymaga-uwagi` służy
 * stylom najechania i zaznaczenia w LeadsListView.vue. Brak pola (brak odczytu) = bez tła.
 */
export function klasaWierszaLeada(row) {
  const r = row || {}
  return [klasaWiersza(r._kategoria), Number(r.custom_wymaga_uwagi) ? 'bg-surface-red-2 lead-wymaga-uwagi' : '']
    .filter(Boolean)
    .join(' ')
}

/** Klik dodaje kategorię do wyboru albo ją usuwa; nowa tablica w kolejności KATEGORIE (pusta = filtr wyłączony). */
export function przelacz(aktywne, kliknieta) {
  const wybrane = new Set(aktywne)
  if (!wybrane.delete(kliknieta)) wybrane.add(kliknieta)
  return KATEGORIE.filter((k) => wybrane.has(k))
}

/**
 * Okręgi terenów do narysowania na mapie (ops#466): tylko zaznaczone kategorie, więc pusta
 * tablica daje pustą mapę (inaczej niż filtr listy). Kolejność Nie umawiać, Standard, Priorytet:
 * Priorytet rysowany ostatni, na wierzchu.
 */
export function terenyDoNarysowania(tereny, aktywne) {
  const kolejnosc = [...KATEGORIE].reverse()
  return (tereny || [])
    .filter((t) => t.lat != null && t.lng != null && kolorKategorii(t.kategoria))
    .filter((t) => (aktywne || []).includes(t.kategoria))
    .sort((a, b) => kolejnosc.indexOf(a.kategoria) - kolejnosc.indexOf(b.kategoria))
}

/** Styl ramki karty kalendarza: kolor obwódki kategorii; Standard (biały) dostaje cienki ciemny pierścień. */
export function stylRamki(k) {
  const c = kolorKategorii(k)
  if (!c) return null
  return k === 'Standard'
    ? { borderColor: c.wypelnienie, boxShadow: `0 0 0 1px ${c.obwodka}` }
    : { borderColor: c.obwodka }
}
