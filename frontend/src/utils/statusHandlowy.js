// ops#461: kolory kolek pola leada "Status handlowy" (custom_status_handlowy,
// zwykly Select, bez doctype statusow). Kolejnosc opcji idzie z Custom Field
// (ops/crm-status-handlowy-kolejnosc.py), kolor idzie po wartosci.
// Nazwy kolorow jak w CRM Lead Status, klase daje parseColor z '@/utils'.
export const KOLORY_STATUSU_HANDLOWEGO = {
  Umowa: 'green',
  Decyzja: 'yellow',
  'Odłożone': 'violet',
  'Nie odbyło się': 'orange',
  Odmowa: 'red',
}

// Pusta wartosc: brak kolka (''), nieznana wartosc: szare kolko.
export function kolorStatusuHandlowego(wartosc) {
  if (!wartosc) return ''
  return KOLORY_STATUSU_HANDLOWEGO[wartosc] || 'gray'
}

// Opcje z meta przychodza jako string z '\n' albo tablica {label, value};
// zwraca same niepuste wartosci w kolejnosci z Custom Field.
export function wartosciStatusuHandlowego(opcje) {
  const lista = typeof opcje === 'string' ? opcje.split('\n') : opcje || []
  return lista
    .map((o) => (o && typeof o === 'object' ? o.value : o))
    .filter(Boolean)
}
