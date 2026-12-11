# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""
Ustawienia automatyzacji procesu — CRUD dla panelu admina
======================================================================

Wiersze `Volteo Automatyzacja` (jedna reguła = jeden klucz automatyzacji,
np. `umowa_wygenerowana`, `umowa_podpisana`) są SEEDOWANE wyłącznie skryptem
ops — ten moduł może je włączać/wyłączać i edytować odbiorców/kanały, ale
nigdy nie tworzy nowego wiersza. Sama logika przesuwania statusu i wysyłki
powiadomień żyje w `crm.api.pipeline` (`advance_deal_status`,
`dispatch_notification`); ten moduł tylko obsługuje panel konfiguracji.

Od ops#192 istnieje trzeci `typ` reguły, „Zadanie” (np. `zadanie_audyt_przeslany`,
`zadanie_audyt_cp_przeslany`): reguły tego typu korzystają z `odbiorcy`,
`odbiorca_handlowiec` i `termin_dni` tak samo jak reguły powiadomień, ale
ignorują flagi kanałów (`kanal_bell`/`kanal_email`/`kanal_sms`), bo zadanie
`CRM Task` nie ma pojęcia kanału, jego dzwoneczek idzie przez przypisanie
(`CRMTask.after_insert`), nie przez `_KANALY` w `crm.api.pipeline`. Logika
tworzenia zadań żyje w `crm.api.pipeline.dispatch_task`.

Model uprawnień
----------------
Dostęp wyłącznie dla `Volteo Core Admin` / `System Manager` — wzorzec
zaczerpnięty 1:1 z `crm.api.volteo_panele` (`frappe.only_for` jako pierwsza
instrukcja każdej metody, ta sama para ról).
"""

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint

from crm.volteo_kolejny_kontakt import PLACEHOLDERY, TRESCI_DOMYSLNE, tresc_reguly, waliduj_tresc
from crm.volteo_lead_bez_zmian import czy_prog_poprawny, czy_zakres_poprawny

DOCTYPE = "Volteo Automatyzacja"

# Kto może wołać którąkolwiek funkcję tego modułu — identyczny zestaw co
# crm.api.volteo_panele / crm.api.volteo_uzytkownicy.
DOPUSZCZONE_ROLE_WOLAJACEGO = ["Volteo Core Admin", "System Manager"]

_POLA_LISTY = (
	"klucz",
	"typ",
	"opis",
	"wlaczona",
	"odbiorca_handlowiec",
	"termin_dni",
	"kanal_bell",
	"kanal_email",
	"kanal_sms",
)

# Pola dokladane przez ops/crm-automatyzacja-lead-bez-zmian.py (ops#352): lista musi dzialac
# takze na bazie, w ktorej ich jeszcze nie ma, wiec czytamy je tylko, gdy sa w meta.
_POLA_OPCJONALNE = ("prog_godzin", "zakres_leadow", "tresc")  # tresc: ops#464


def _wiersz_do_dict(doc: "frappe.model.document.Document") -> dict[str, Any]:
	"""Kształt jednej reguły zwracany przez listę i zapis — te same klucze co
	`_POLA_LISTY` plus `odbiorcy` (lista e-maili z tabeli podrzędnej)."""
	wynik = {pole: doc.get(pole) for pole in _POLA_LISTY}
	meta = frappe.get_meta(DOCTYPE)
	for pole in _POLA_OPCJONALNE:
		wynik[pole] = doc.get(pole) if meta.has_field(pole) else None
	if doc.klucz in TRESCI_DOMYSLNE:  # ops#464: treść edytowalna, pusta znaczy domyślna
		wynik["tresc"] = tresc_reguly(doc.klucz, wynik["tresc"])
		wynik["tresc_domyslna"] = TRESCI_DOMYSLNE[doc.klucz]
		wynik["placeholdery"] = ["{" + p + "}" for p in PLACEHOLDERY]
	wynik["odbiorcy"] = [wiersz.uzytkownik for wiersz in (doc.get("odbiorcy") or [])]
	return wynik


@frappe.whitelist()
def volteo_automatyzacje_lista() -> list[dict[str, Any]]:
	"""Zwraca wszystkie reguły automatyzacji, posortowane po `typ`, potem `klucz`.

	Zwraca listę pustą, gdy doctype jeszcze nie istnieje (świeży dev-site,
	zanim odpowiedni skrypt ops go założy) — panel admina ma wtedy po prostu
	nic do pokazania, zamiast wywalać się błędem 500.
	"""
	frappe.only_for(DOPUSZCZONE_ROLE_WOLAJACEGO, True)

	if not frappe.db.table_exists(DOCTYPE):
		return []

	nazwy = frappe.get_all(DOCTYPE, pluck="name", order_by="typ asc, klucz asc")
	return [_wiersz_do_dict(frappe.get_doc(DOCTYPE, nazwa)) for nazwa in nazwy]


@frappe.whitelist()
def volteo_automatyzacja_zapisz(
	klucz: str,
	wlaczona: int = 0,
	odbiorcy: str | None = None,
	odbiorca_handlowiec: int = 0,
	kanal_bell: int = 1,
	kanal_email: int = 0,
	kanal_sms: int = 0,
	termin_dni: int = 0,
	prog_godzin: int | None = None,
	zakres_leadow: str | None = None,
	tresc: str | None = None,
) -> dict[str, Any]:
	"""Aktualizuje istniejącą regułę automatyzacji (flagi kanałów, odbiorca
	handlowiec, termin w dniach, lista odbiorców-użytkowników). NIGDY nie tworzy
	nowego wiersza, nieznany `klucz` jest błędem, reguły są seedowane wyłącznie
	skryptem ops.

	`odbiorcy` przychodzi jako string JSON (lista adresów e-mail użytkowników),
	tak wysyła go frontend (`createResource`/`fetch` z ciałem JSON zagnieżdżonym
	w formularzu); parsowane i walidowane tutaj, PRZED jakimkolwiek zapisem.

	`termin_dni` (dni do terminu zadania, 0 = brak terminu) dotyczy wyłącznie
	reguł typu „Zadanie” (ops#192), ale jest przyjmowany i zapisywany zawsze,
	razem z resztą pól, bez sprawdzania `typ`: reguła powiadomień po prostu
	nigdy go nie czyta (patrz `crm.api.pipeline.dispatch_task`).

	`prog_godzin` i `zakres_leadow` (ops#352, regula `lead_bez_zmian`) sa opcjonalne:
	`None` oznacza "nie ruszaj", wiec stare wywolania dzialaja bez zmian. Prog musi byc
	liczba calkowita 1 do 720, zakres jedna z trzech wartosci z `crm.volteo_lead_bez_zmian`.

	`tresc` (ops#464) dotyczy tylko regul przypomnien o kolejnym kontakcie; `None` znaczy "nie ruszaj",
	pusta treść zapisuje się jako pusta (= tekst domyślny), dla innych reguł jest ignorowana.
	"""
	frappe.only_for(DOPUSZCZONE_ROLE_WOLAJACEGO, True)

	klucz = (klucz or "").strip()
	if not klucz:
		frappe.throw(_("Klucz automatyzacji jest wymagany."))
	if not frappe.db.exists(DOCTYPE, klucz):
		frappe.throw(_("Reguła automatyzacji „{0}” nie istnieje — reguły zakłada wyłącznie skrypt ops.").format(klucz))

	lista_odbiorcow = _sparsuj_odbiorcow(odbiorcy)

	if prog_godzin is not None and not czy_prog_poprawny(prog_godzin):
		frappe.throw(_("Liczba godzin musi być liczbą całkowitą od 1 do 720."))
	if zakres_leadow is not None and not czy_zakres_poprawny(zakres_leadow):
		frappe.throw(_("Nieprawidłowy zakres leadów."))
	zapisz_tresc = tresc is not None and klucz in TRESCI_DOMYSLNE
	if zapisz_tresc:
		tresc, blad = waliduj_tresc(tresc)
		if blad:
			frappe.throw(blad)

	doc = frappe.get_doc(DOCTYPE, klucz)
	doc.wlaczona = cint(wlaczona)
	doc.odbiorca_handlowiec = cint(odbiorca_handlowiec)
	doc.kanal_bell = cint(kanal_bell)
	doc.kanal_email = cint(kanal_email)
	doc.kanal_sms = cint(kanal_sms)
	doc.termin_dni = max(0, cint(termin_dni))
	meta = frappe.get_meta(DOCTYPE)
	if prog_godzin is not None and meta.has_field("prog_godzin"):
		doc.prog_godzin = cint(prog_godzin)
	if zakres_leadow is not None and meta.has_field("zakres_leadow"):
		doc.zakres_leadow = zakres_leadow
	if zapisz_tresc and meta.has_field("tresc"):
		doc.tresc = tresc

	doc.set("odbiorcy", [])
	for email in lista_odbiorcow:
		doc.append("odbiorcy", {"uzytkownik": email})

	doc.save(ignore_permissions=True)

	return _wiersz_do_dict(doc)


def _sparsuj_odbiorcow(odbiorcy: str | None) -> list[str]:
	"""Parsuje i waliduje `odbiorcy` (string JSON — lista adresów e-mail).

	Puste/brakujące wejście daje pustą listę (dozwolone: reguła bez wyznaczonych
	odbiorców-użytkowników, np. gdy jedynym adresatem ma być właściciel deala
	przez `odbiorca_handlowiec`). Każdy nierozpoznany adres (brak konta `User`
	o tym e-mailu) odrzuca cały zapis z jedną, zbiorczą listą nieznanych adresów
	— żeby administrator poprawił literówkę zamiast dostawać błąd na pierwszym
	trafieniu i zgadywać, ile ich jeszcze zostało.
	"""
	if not odbiorcy:
		return []

	try:
		wartosc = json.loads(odbiorcy)
	except (TypeError, ValueError):
		frappe.throw(_("Nieprawidłowy format listy odbiorców."))

	if not isinstance(wartosc, list) or not all(isinstance(pozycja, str) for pozycja in wartosc):
		frappe.throw(_("Lista odbiorców musi być listą adresów e-mail."))

	nieznani = [email for email in wartosc if not frappe.db.exists("User", email)]
	if nieznani:
		frappe.throw(_("Nieznani użytkownicy: {0}").format(", ".join(nieznani)))

	return wartosc
