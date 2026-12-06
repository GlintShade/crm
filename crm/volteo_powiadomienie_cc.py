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


def _pigulki(lead: dict) -> list[str]:
	tokeny = {t.strip().upper() for t in (lead.get("custom_posiadane_produkty") or "").split("+")}
	pv, me = "PV" in tokeny, "ME" in tokeny
	if pv and me:
		pig = ["Ma PV z magazynem"]
	elif pv:
		pig = ["Ma PV bez magazynu"]
	elif me:
		pig = ["Ma magazyn bez PV"]
	else:
		pig = ["Bez PV"]
	if pv and lead.get("custom_zasady_dotacji"):
		pig.append(lead["custom_zasady_dotacji"])
	if lead.get("custom_produkt_procesu"):
		pig.append(f"Produkt reklamy: {lead['custom_produkt_procesu']}")
	return pig


def zbuduj_okienko(nazwa: str, lead: dict) -> dict:
	imie = " ".join(p for p in (lead.get("first_name"), lead.get("last_name")) if p).strip()
	return {
		"lead": nazwa,
		"imie": imie,
		"telefon": lead.get("mobile_no") or "",
		"pigulki": _pigulki(lead),
		"region": lead.get("custom_kampania_fb") or "",
	}


def tekst_dzwonka(okienko: dict) -> str:
	tekst = '<span class="font-medium text-ink-gray-9">Nowy lead z Facebooka:</span> '
	tekst += escape(okienko["imie"] or okienko["lead"])
	if okienko["region"]:
		tekst += ", " + escape(okienko["region"])
	return tekst
