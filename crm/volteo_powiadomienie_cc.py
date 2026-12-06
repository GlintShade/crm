# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Powiadomienie CC o nowym leadzie z Meta (ops#445): logika czysta, bez frappe.

Adapter `crm/api/powiadomienie_cc.py` czyta bazę i wysyła; ten moduł wybiera odbiorców
i buduje treść okienka oraz wpisu w dzwonku.
"""

from html import escape


def wybierz_odbiorcow(kandydaci, wykonawca=None):
	"""Unikalne, aktywne konta bez Administratora, Guesta i wykonawcy; kolejność zachowana.

	`kandydaci`: iterowalne pary (user, enabled)."""
	wynik: list[str] = []
	for user, enabled in kandydaci:
		if not user or not enabled or user in ("Administrator", "Guest", wykonawca) or user in wynik:
			continue
		wynik.append(user)
	return wynik


def _produkty(lead: dict) -> list[str]:
	"""Tokeny `custom_posiadane_produkty` jak kolumna listy leadów; bez PV i ME jeden znacznik "BRAK PV"."""
	tokeny = [t.strip() for t in (lead.get("custom_posiadane_produkty") or "").split("+") if t.strip()]
	return tokeny if {t.upper() for t in tokeny} & {"PV", "ME"} else ["BRAK PV"]


def zbuduj_okienko(nazwa: str, lead: dict) -> dict:
	imie = " ".join(p for p in (lead.get("first_name"), lead.get("last_name")) if p).strip()
	produkty = _produkty(lead)
	return {
		"lead": nazwa,
		"imie": imie,
		"telefon": lead.get("mobile_no") or "",
		"produkty": produkty,
		# zasady rozliczeń tylko przy PV; frontend rysuje je przez utils/zasadyDotacji.js
		"zasady": (lead.get("custom_zasady_dotacji") or "") if "PV" in {t.upper() for t in produkty} else "",
		"produkt_reklamy": lead.get("custom_produkt_procesu") or "",
		"region": lead.get("custom_kampania_fb") or "",
	}


def tekst_dzwonka(okienko: dict) -> str:
	tekst = '<span class="font-medium text-ink-gray-9">Nowy lead z Facebooka:</span> '
	tekst += escape(okienko["imie"] or okienko["lead"])
	if okienko["region"]:
		tekst += ", " + escape(okienko["region"])
	return tekst
