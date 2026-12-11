# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Przypomnienie dla handlowca w dniu kolejnego kontaktu (ops#464): adapter Frappe.

Zadanie harmonogramu raz dziennie o 08:00 czasu witryny (`crm/hooks.py`). Dla reguł
`przypomnienie_decyzja_dzis` i `przypomnienie_odlozone_dzis` z `Volteo Automatyzacja` szuka
leadów ze statusem handlowym reguły i `custom_kolejny_kontakt` równym dzisiejszej dacie,
bez leadów ukrytych i przekonwertowanych, po czym wysyła odbiorcom (handlowiec leada, gdy
włączony, plus tabela reguły; tylko konta włączone, które widzą leada):

- dzwonek `CRM Notification` (typ `Assignment`, dokument `CRM Lead`: klik otwiera leada),
  jeden na odbiorcę, lead i dzień (dedup po treści i dacie utworzenia od północy);
- SMS przez SMSAPI, gdy reguła ma `kanal_sms` (domyślnie wyłączony): `User.mobile_no`,
  nie w ciszy nocnej, jeden na odbiorcę, lead i dzień (rezerwacja w Redis).

Logika w `crm.volteo_kolejny_kontakt` (bez Frappe). Nigdy nie rzuca na zewnątrz; Error Log
nie niesie numeru telefonu ani treści SMS.
"""

from datetime import datetime, time

import frappe
import redis
from frappe.utils import cint, getdate, now_datetime
from frappe.utils.password import get_decrypted_password

from crm.api.sms_dyzur import wyslij_sms_do_numeru
from crm.api.sms_powitalny import DOCTYPE_USTAWIEN
from crm.volteo_dyzury import normalizuj_numer_pl
from crm.volteo_kolejny_kontakt import (
	LIMIT_LEADOW_NA_PRZEBIEG,
	STATUS_REGULY,
	TTL_REZERWACJI_SMS_SEK,
	czy_lead_w_zakresie,
	klucz_rezerwacji_sms,
	nazwa_klienta,
	tresc_dzwonka,
	tresc_reguly,
	tresc_sms,
)
from crm.volteo_lead_bez_zmian import ogranicz_przebieg, zbierz_odbiorcow
from crm.volteo_sms import numer_do_smsapi
from crm.volteo_sms_handlowiec import czy_cisza_nocna

DOCTYPE_REGULY = "Volteo Automatyzacja"
TYTUL_BLEDU = "Volteo: przypomnienie o kolejnym kontakcie"


def wyslij_przypomnienia() -> None:
	"""Wejście dla harmonogramu: działa jako Administrator, commit na końcu, nigdy nie rzuca."""
	poprzedni = frappe.session.user
	try:
		frappe.set_user("Administrator")
		_przetworz()
		frappe.db.commit()
	except Exception:
		frappe.log_error(frappe.get_traceback(), TYTUL_BLEDU)
	finally:
		try:
			frappe.set_user(poprzedni)
		except Exception:
			pass


def _regula(klucz: str) -> dict | None:
	"""Reguła albo None, gdy brak doctype, wiersza albo jest wyłączona."""
	if not frappe.db.table_exists(DOCTYPE_REGULY):
		return None
	pola = ["wlaczona", "odbiorca_handlowiec", "kanal_bell", "kanal_sms"]
	if frappe.get_meta(DOCTYPE_REGULY).has_field("tresc"):
		pola.append("tresc")
	regula = frappe.db.get_value(DOCTYPE_REGULY, klucz, pola, as_dict=True)
	if not regula or not cint(regula.get("wlaczona")):
		return None
	return regula


def _aktywni(uzytkownicy: set[str]) -> set[str]:
	if not uzytkownicy:
		return set()
	return set(
		frappe.get_all("User", filters={"name": ["in", list(uzytkownicy)], "enabled": 1}, pluck="name")
	)


def _widzi(uzytkownik: str, lead: str) -> bool:
	"""Bezpiecznik jak w `crm.api.powiadomienie_cc._odbiorcy`: konto, które nie widzi leada, nic nie dostaje."""
	return bool(frappe.get_list("CRM Lead", filters={"name": lead}, user=uzytkownik, limit=1, pluck="name"))


def _dzwonek_dzienny(odbiorca: str, lead: str, tekst: str, od_polnocy: datetime) -> bool:
	"""Dzwonek z dedupem po dniu (nie wystarczy dedup `_dzwonek_lead`: ten sam lead z nową datą
	dostałby identyczny wiersz). Zwraca True, gdy utworzono nowy wiersz."""
	if frappe.db.exists(
		"CRM Notification",
		{
			"to_user": odbiorca,
			"reference_doctype": "CRM Lead",
			"reference_name": lead,
			"notification_text": tekst,
			"creation": [">=", od_polnocy],
		},
	):
		return False
	frappe.get_doc(
		{
			"doctype": "CRM Notification",
			"from_user": frappe.session.user,
			"to_user": odbiorca,
			"type": "Assignment",
			"message": tekst,
			"notification_text": tekst,
			"notification_type_doctype": "CRM Lead",
			"notification_type_doc": lead,
			"reference_doctype": "CRM Lead",
			"reference_name": lead,
		}
	).insert(ignore_permissions=True)
	return True


def _rezerwuj(klucz: str) -> bool | None:
	"""SET NX; None, gdy Redis niedostępny (fail open, jak SMS do handlowca)."""
	cache = frappe.cache()
	try:
		return bool(cache.set(cache.make_key(klucz), "1", nx=True, ex=TTL_REZERWACJI_SMS_SEK))
	except redis.exceptions.RedisError:
		return None


def _cofnij_rezerwacje(klucz: str) -> None:
	cache = frappe.cache()
	try:
		cache.delete(cache.make_key(klucz))
	except redis.exceptions.RedisError:
		pass


def _sms(odbiorca: str, lead: str, klucz: str, dzien, szablon: str, klient: str, kontekst: dict) -> str:
	"""Jeden SMS przypomnienia; zwraca wynik: wyslany, test, brak_numeru, duplikat, blad."""
	mobile = frappe.db.get_value("User", odbiorca, "mobile_no")
	numer = numer_do_smsapi(normalizuj_numer_pl(mobile))
	if not numer:
		return "brak_numeru"
	klucz_rez = klucz_rezerwacji_sms(klucz, lead, odbiorca, dzien)
	if _rezerwuj(klucz_rez) is False:
		return "duplikat"

	def _blad(powod: str) -> str:
		_cofnij_rezerwacje(klucz_rez)
		frappe.log_error(title=TYTUL_BLEDU, message=f"SMS: lead {lead}, odbiorca {odbiorca}: {powod}")
		return "blad"

	tresc, _ostrzezenie = tresc_sms(szablon, klient)
	if not tresc:
		return _blad("pusta treść SMS.")
	if "token" not in kontekst:
		kontekst["ustawienia"] = frappe.db.get_singles_dict(DOCTYPE_USTAWIEN) or {}
		kontekst["token"] = get_decrypted_password(
			DOCTYPE_USTAWIEN, DOCTYPE_USTAWIEN, "token_api", raise_exception=False
		)
	if not kontekst["token"]:
		return _blad("brak tokenu SMSAPI w Volteo SMS Ustawienia.")
	ok, powod, tryb_testowy = wyslij_sms_do_numeru(numer, tresc, kontekst["ustawienia"], kontekst["token"])
	if not ok:
		return _blad(powod)
	return "test" if tryb_testowy else "wyslany"


def _przetworz(teraz=None) -> dict:
	"""Jeden przebieg BEZ commita (sondy robią rollback). Zwraca liczniki."""
	wynik = {"leady": 0, "dzwonki": 0, "sms": {}, "pominiete_nadmiar": 0}
	meta = frappe.get_meta("CRM Lead")
	if not (meta.has_field("custom_kolejny_kontakt") and meta.has_field("custom_status_handlowy")):
		return wynik
	ma_ukryty = meta.has_field("custom_ukryty")

	teraz = teraz or now_datetime()
	dzien = getdate(teraz)
	od_polnocy = datetime.combine(dzien, time.min)
	sms_w_ciszy = czy_cisza_nocna(teraz)
	kontekst: dict = {}

	for klucz, status in STATUS_REGULY.items():
		regula = _regula(klucz)
		if not regula:
			continue
		bell, sms = cint(regula.get("kanal_bell")), cint(regula.get("kanal_sms")) and not sms_w_ciszy
		if not (bell or sms):
			continue
		szablon = tresc_reguly(klucz, regula.get("tresc"))

		leady = frappe.get_all(
			"CRM Lead",
			filters={"custom_kolejny_kontakt": dzien, "custom_status_handlowy": status},
			fields=["name", "lead_name", "lead_owner", "converted"] + (["custom_ukryty"] if ma_ukryty else []),
			order_by="name asc",
			limit_page_length=0,
		)
		leady = [w for w in leady if czy_lead_w_zakresie(w.get("custom_ukryty"), w.converted)]
		if not leady:
			continue

		z_tabeli = frappe.get_all(
			"Volteo Automatyzacja Odbiorca",
			filters={"parent": klucz, "parenttype": DOCTYPE_REGULY},
			pluck="uzytkownik",
		)
		handlowiec = cint(regula.get("odbiorca_handlowiec"))
		wlasciciele = {w.lead_owner for w in leady if w.lead_owner} if handlowiec else set()
		aktywni = _aktywni({u for u in z_tabeli if u} | wlasciciele)

		do_wyslania = []
		for w in leady:
			odbiorcy = zbierz_odbiorcow(z_tabeli, w.lead_owner, handlowiec, aktywni)
			if odbiorcy:
				do_wyslania.append((w, odbiorcy))
		do_wyslania, nadmiar = ogranicz_przebieg(do_wyslania, LIMIT_LEADOW_NA_PRZEBIEG)
		if nadmiar:
			wynik["pominiete_nadmiar"] += nadmiar
			frappe.log_error(
				f"Reguła {klucz}: limit {LIMIT_LEADOW_NA_PRZEBIEG} leadów na przebieg, pominięto {nadmiar}.",
				f"{TYTUL_BLEDU}, limit przebiegu",
			)

		for w, odbiorcy in do_wyslania:
			try:
				klient = nazwa_klienta(w.lead_name, w.name)
				tekst = tresc_dzwonka(szablon, klient)
				for odbiorca in odbiorcy:
					if not _widzi(odbiorca, w.name):
						continue
					if bell and _dzwonek_dzienny(odbiorca, w.name, tekst, od_polnocy):
						wynik["dzwonki"] += 1
					if sms:
						stan = _sms(odbiorca, w.name, klucz, dzien, szablon, klient, kontekst)
						wynik["sms"][stan] = wynik["sms"].get(stan, 0) + 1
				wynik["leady"] += 1
			except Exception:
				frappe.log_error(frappe.get_traceback(), f"{TYTUL_BLEDU}: lead {w.name}")
	return wynik
