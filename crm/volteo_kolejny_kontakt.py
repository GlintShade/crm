# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Przypomnienie dla handlowca w dniu kolejnego kontaktu (ops#464, Discord 176 i 177): rdzeń bez Frappe.

Dwie reguły `Volteo Automatyzacja` (typ "Powiadomienie"): status handlowy leada "Decyzja" albo
"Odłożone" i `custom_kolejny_kontakt` równe dzisiejszej dacie dają dzwonek (i, gdy włączony,
SMS) dla handlowca leada i odbiorców z tabeli reguły. Treść edytuje admin na stronie
Automatyzacje; jedyny placeholder to `{klient}`. Adapter: `crm/api/przypomnienie_kolejny_kontakt.py`.
"""

from html import escape
from typing import Any

from crm.volteo_sms import waliduj_szablon, wypelnij_szablon

KLUCZ_DECYZJA = "przypomnienie_decyzja_dzis"
KLUCZ_ODLOZONE = "przypomnienie_odlozone_dzis"

STATUS_REGULY: dict[str, str] = {
	KLUCZ_DECYZJA: "Decyzja",
	KLUCZ_ODLOZONE: "Odłożone",
}

TRESCI_DOMYSLNE: dict[str, str] = {
	KLUCZ_DECYZJA: (
		"Dziś jest dzień decyzji! Klient {klient} miał podjąć decyzję w sprawie Twojej oferty. "
		"Zadzwoń, ustal wynik i zaktualizuj status."
	),
	KLUCZ_ODLOZONE: (
		"Czas wrócić do rozmowy! Umówiłeś się z klientem {klient} na kontakt właśnie dziś. "
		"Zadzwoń i ustal dalsze kroki."
	),
}

PLACEHOLDERY: tuple[str, ...] = ("klient",)
MAKS_DLUGOSC_TRESCI = 500
LIMIT_LEADOW_NA_PRZEBIEG = 500
TTL_REZERWACJI_SMS_SEK = 36 * 3600


def tresc_reguly(klucz: str, tresc: Any) -> str:
	"""Zapisana treść reguły albo tekst domyślny, gdy pusta."""
	if isinstance(tresc, str) and tresc.strip():
		return tresc.strip()
	return TRESCI_DOMYSLNE.get(klucz, "")


def waliduj_tresc(tresc: Any) -> tuple[str, str | None]:
	"""(treść do zapisu, błąd po polsku albo None). Pusta treść zapisuje się jako "" (tekst domyślny)."""
	if tresc is None:
		return "", None
	if not isinstance(tresc, str):
		return "", "Treść musi być tekstem."
	czysta = tresc.strip()
	if not czysta:
		return "", None
	if len(czysta) > MAKS_DLUGOSC_TRESCI:
		return "", f"Treść może mieć najwyżej {MAKS_DLUGOSC_TRESCI} znaków."
	blad = waliduj_szablon(czysta, PLACEHOLDERY)
	if blad:
		return "", blad.replace("Treść SMS", "Treść")
	return czysta, None


def nazwa_klienta(lead_name: Any, nazwa_leada: str) -> str:
	return lead_name.strip() if isinstance(lead_name, str) and lead_name.strip() else nazwa_leada


def tresc_dzwonka(szablon: str, klient: str) -> str:
	"""Treść dzwonka: cały tekst (szablon admina i dane klienta) escape'owany, bo idzie do `v-html`."""
	return escape((szablon or "").replace("{klient}", klient or ""))


def tresc_sms(szablon: str, klient: str) -> tuple[str, str | None]:
	"""(treść SMS po transliteracji GSM-7, ostrzeżenie o liczbie części albo None)."""
	return wypelnij_szablon(szablon, {"klient": klient}, PLACEHOLDERY)


def czy_lead_w_zakresie(ukryty: Any, przekonwertowany: Any) -> bool:
	"""Lead ukryty albo przekonwertowany na szansę nie dostaje przypomnienia (decyzja Jana 4)."""
	return not _prawda(ukryty) and not _prawda(przekonwertowany)


def klucz_rezerwacji_sms(klucz: str, lead: str, odbiorca: str, dzien: Any) -> str:
	"""Klucz Redis: jeden SMS na regułę, lead, odbiorcę i dzień."""
	return f"volteo:przypomnienie_sms:{klucz}:{lead}:{odbiorca}:{dzien}"


def _prawda(wartosc: Any) -> bool:
	try:
		return int(wartosc or 0) != 0
	except (TypeError, ValueError):
		return False
