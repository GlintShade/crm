// ops#453: reguly okna "Kolumny" spoza meta doctype'u. Frappe-free, test w kolumnyListy.test.js.

export const KLUCZ_HANDLOWCA_TERENU = '_handlowiec_terenu'

/** "Szczegóły" (`name`) to jedyne miejsce, ktore otwiera leada z listy: bez przycisku usuwania. */
export function kolumnaChroniona(doctype, key) {
  return doctype === 'CRM Lead' && key === 'name'
}

/**
 * Pseudo-kolumny do listy "Dodaj kolumnę" (nie ma ich w meta doctype'u). "Handlowiec terenu"
 * tylko na leadach, gdy serwer ma ja w `pola_dozwolone` (role z `moze_widziec`) i nie ma jej w widoku.
 */
export function pseudokolumnyDoDodania(doctype, dozwolonePola, kolumny) {
  if (doctype !== 'CRM Lead' || !dozwolonePola?.includes(KLUCZ_HANDLOWCA_TERENU)) return []
  if ((kolumny || []).some((c) => c.key === KLUCZ_HANDLOWCA_TERENU)) return []
  return [
    {
      fieldname: KLUCZ_HANDLOWCA_TERENU,
      value: KLUCZ_HANDLOWCA_TERENU,
      label: 'Handlowiec terenu',
      fieldtype: 'Data',
    },
  ]
}
