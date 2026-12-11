// ops#463: zamrozenie pierwszych kolumn listy leadow (position: sticky).
// Kazda przypieta komorka potrzebuje wlasnego `left`: lewy margines siatki plus
// szerokosci sciezek i odstepow przed nia. Sciezki bierzemy z getComputedStyle
// naglowka (gridTemplateColumns w px, juz po rozwiazaniu fr i rem), wiec wynik
// jest w px CSS, takze przy skali interfejsu (transform na #app nie zmienia
// wartosci obliczonych).

/** Lewe przesuniecia (px) pierwszych `ile` komorek siatki. Pusta tablica, gdy brak danych. */
export function przesunieciaKolumn(sciezki, odstep, margines, ile) {
  const szer = String(sciezki || '')
    .trim()
    .split(/\s+/)
    .map(parseFloat)
    .filter(Number.isFinite)
  const gap = parseFloat(odstep) || 0
  const lewy = parseFloat(margines) || 0
  const wynik = []
  let x = lewy
  for (let i = 0; i < Math.min(ile, szer.length); i++) {
    wynik.push(Math.round(x * 100) / 100)
    x += szer[i] + gap
  }
  return wynik
}

/** Zmienne CSS --zl1.. dla elementu listy, np. { '--zl1': '8px', '--zl2': '38px' }. */
export function zmiennePrzesuniec(przesuniecia) {
  return Object.fromEntries(przesuniecia.map((px, i) => [`--zl${i + 1}`, `${px}px`]))
}

/** Ile dzieci siatki przypiac: 3 kolumny (na telefonie 1) plus kolumna checkboxa. */
export function ileZamrozic(telefon, checkbox) {
  return (telefon ? 1 : 3) + (checkbox ? 1 : 0)
}
