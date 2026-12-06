// Stos okienek "Nowy lead z Facebooka" (ops#445): najnowsze na gorze, widoczne najwyzej 3.
export const MAX_WIDOCZNYCH = 3

// Nowe okienko na poczatek; to samo ponowne zgloszenie leada zastepuje stare.
export function dodaj(stos, okienko) {
  return [okienko, ...stos.filter((o) => o.lead !== okienko.lead)]
}

export function usun(stos, lead) {
  return stos.filter((o) => o.lead !== lead)
}

export function widoczne(stos) {
  return stos.slice(0, MAX_WIDOCZNYCH)
}

export function ukryte(stos) {
  return Math.max(0, stos.length - MAX_WIDOCZNYCH)
}
