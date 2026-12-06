# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""
Webhook leadów z Facebook Lead Ads przez Make.com (ops#296)
======================================================================

Scenariusz Make.com ("Facebook Lead Ads > Watch Leads") wysyła każdy nowy lead
jako POST JSON do `przyjmij`. Endpoint zakłada wyłącznie NOWEGO `CRM Lead`: bez
aktualizacji, bez przydziału (`lead_owner` i `custom_cc` zostają puste, lead
trafia do puli admina), bez geokodowania po adresie.

Make musi wołać tę metodę PEŁNĄ ścieżką kropkowaną:
`POST /api/method/crm.api.leady_webhook.przyjmij` (gołą nazwą rozwiązuje się
tylko Server Script).

Model uprawnień
----------------
Pierwszą instrukcją jest `frappe.only_for("Volteo Integracja")`: Guest i każda
inna rola dostają PermissionError (403); Administrator przechodzi (sonda).
Konto integracji (`ops/crm-integracja-make.py`) ma wyłącznie tę rolę i NIE ma
żadnego DocPerm na `CRM Lead`, dlatego insert idzie z `ignore_permissions=True`
(wzór upstreamowy `lead_syncing/.../facebook.py::sync_single_lead`). Bramka NDA
(`crm.api.oswiadczenie`) jest dla tej metody zdjęta w `_ALLOWLIST`.

Idempotencja i odrzucenia
----------------------------
- Ten sam `facebook_lead_id` drugi raz: HTTP 200 `{"status": "duplikat",
  "lead": <name>}`, bez insertu i bez wpisu w logu błędów (powtórka z Make to
  normalny retry).
- Ładunek nie do przyjęcia (zły telefon, brak `facebook_lead_id`): wiersz
  `Failed Lead Sync Log` i HTTP 200 `{"status": "odrzucony", "powod": ...}`.
  Celowo NIE `frappe.throw`: zły telefon nie naprawi się przy retry Make, a
  wyjątek cofnąłby wpis logu. Nieoczekiwane wyjątki lecą dalej (HTTP 500, Make
  ponawia).
- Ten sam numer telefonu, inny `facebook_lead_id` (ops#324): NIE zakładamy drugiego
  leada. Szukamy istniejącego `CRM Lead` o tym samym `mobile_no` (najnowszy wg
  `creation`, każde źródło, bez okna czasowego) i scalamy: dopisujemy linię
  "Ponowne zgłoszenie DD.MM: ... (lead FB <id>)" do `custom_uwagi_import`, uzupełniamy tylko puste pola
  tagów (`custom_posiadane_produkty`, `custom_zasady_dotacji`, `custom_produkt_procesu`),
  zostawiamy komentarz `Info` w Aktywności. Status, właściciel, CC, adres, imię i
  `facebook_lead_id` zostają bez zmian. Odpowiedź: HTTP 200 `{"status": "scalony",
  "lead": <name>}`. Retry Make tego samego zgłoszenia (Uwagi już zawierają
  `lead FB <id>)`) też daje `scalony`, bez zapisu i bez SMS.
- Sukces: `{"status": "utworzony", "lead": <name>}`.

Limit żądań
------------
Konto integracji może wywołać endpoint 3 razy na minutę (`LIMIT_ZADAN_NA_MINUTE`).
Licznik to stałe okno minuty kalendarzowej w Redis (`klucz_limitu`), liczone PO
bramce roli, więc wywołania niezalogowane nie zużywają budżetu. Czwarte żądanie w
minucie dostaje HTTP 429, więc Make ponowi je później. Liczy się KAŻDE wywołanie,
także duplikat i odrzucony. To hamulec przed zalaniem puli leadów przez wyciekły
klucz, a nie wartość przepustowości.

SMS powitalny (ops#305)
-----------------------
Po udanym insercie NOWEGO leada (status `utworzony`, nigdy duplikat, scalony ani odrzucony)
rejestrujemy callback `frappe.db.after_commit`, który kolejkuje
`crm.api.sms_powitalny.wyslij_sms_powitalny` (kolejka "short"). To jedyna ścieżka
wyzwalająca SMS. Awaria SMS nie cofa leada i nie zmienia odpowiedzi webhooka.
Funkcja sama sprawdza przełącznik `wlaczone` w `Volteo SMS Ustawienia` (domyślnie
wyłączony) i zapisuje wynik na leadzie.

SMS do dyżurnego (ops#313)
--------------------------
Tym samym wzorcem, drugim callbackiem `after_commit`, kolejkujemy
`crm.api.sms_dyzur.powiadom_dyzurnego`: powiadomienie dla osoby z backoffice, która
według grafiku `Volteo Dyzur SMS` ma teraz dyżur. Własny przełącznik `dyzur_wlaczone`.
Idzie przy `utworzony` oraz przy pierwszym `scalony` (klient ponownie zgłasza
zainteresowanie, SMS dotyczy istniejącego leada); powtórka scalenia go nie wysyła.

Przydział wg reguł obszaru (ops#347)
------------------------------------
Nowy lead, którego kod pocztowy daje współrzędne w obszarze aktywnej reguły
(`Volteo Regula Przydzialu`), dostaje od razu `lead_owner` i `custom_przydzial_bezposredni = 1`
(`crm.api.przydzial_bezposredni`). Przydział idzie już w insercie, więc `CRMLead.after_insert`
tworzy ToDo i DocShare dla handlowca. SMS o leadzie dostaje wtedy handlowiec
(`crm.api.sms_lead_bezposredni.powiadom_handlowca`) ZAMIAST dyżurnego CC; reszta leadów
idzie torem CC jak dotąd. Ponowne zgłoszenie numeru leada przydzielonego regułą idzie do
jego handlowca z prefiksem "Ponownie: ", bez ponownego dopasowania reguł i bez zmiany
właściciela. Każdy błąd w nowym kroku (dopasowanie, insert z właścicielem, ślad, kolejkowanie)
trafia do Error Log, a lead i odpowiedź webhooka zostają bez zmian: w razie wyjątku lead
idzie torem CC. Insert z właścicielem jest w savepoincie; gdy się nie uda, wstawiamy leada
tak jak dotąd, bez przydziału.

Dane adresowe z kodu pocztowego (ops#329)
-----------------------------------------
Nowy lead z poprawnym kodem dostaje województwo, powiat, gminę (gdy na leadzie jest
pole `custom_gmina`) i centroid z `crm.api.kod_pocztowy.dane_kodu` (cache `Postal Code`
uzupełniany z Adresy.app, timeout 5 s). Miejscowość tylko, gdy kod ma JEDNĄ; przy
kilku pole zostaje puste, a CC wybiera z listy w panelu leada. Błąd lookupu nie
blokuje leada: lead bez tych pól, notka w Uwagach, wpis w Error Log.

Cała logika mapowania jest w `crm/volteo_leady_webhook.py` (bez `frappe`).
"""

import json

import frappe
from frappe import _

from crm.api.kod_pocztowy import dane_kodu
from crm.api.przydzial_bezposredni import przydziel_wg_reguly, zapisz_slad_przydzialu
from crm.volteo_aktywnosc import zapisz_slad
from crm.volteo_leady_webhook import (
	LIMIT_ZADAN_NA_MINUTE,
	POLE_GMINY_LEADA,
	ROLA_INTEGRACJI,
	LadunekOdrzucony,
	dane_z_kodu_pocztowego,
	juz_scalone,
	klucz_limitu,
	limit_przekroczony,
	pola_do_scalenia,
	tresc_sladu_ponownego_zgloszenia,
	zbuduj_leada_z_webhooka,
)
from crm.volteo_reguly_przydzialu import POLE_ZNACZNIKA, czy_ponowne_do_handlowca

KOMUNIKAT_LIMITU = "Przekroczono limit %d żądań na minutę. Spróbuj ponownie za chwilę."


def _sprawdz_limit_zadan() -> None:
	"""Stałe okno minuty w Redis; wołać po `only_for`, by niezalogowani nie zużywali budżetu."""
	cache = frappe.cache()
	klucz = klucz_limitu(frappe.session.user, frappe.utils.now_datetime())
	licznik = cache.incr(klucz)
	if licznik == 1:
		cache.expire(klucz, 120)
	if limit_przekroczony(licznik):
		frappe.throw(_(KOMUNIKAT_LIMITU) % LIMIT_ZADAN_NA_MINUTE, frappe.RateLimitExceededError)


def _wczytaj_ladunek() -> dict:
	"""Kopia `frappe.form_dict` bez `cmd`/`data`; zagnieżdżony `ladunek` ma pierwszeństwo."""
	ladunek = {k: v for k, v in dict(frappe.form_dict).items() if k not in ("cmd", "data")}
	zagniezdzony = ladunek.get("ladunek")
	if isinstance(zagniezdzony, str):
		try:
			zagniezdzony = json.loads(zagniezdzony)
		except ValueError:
			raise LadunekOdrzucony("Pole 'ladunek' nie jest poprawnym JSON.") from None
	if isinstance(zagniezdzony, dict):
		return dict(zagniezdzony)
	return ladunek


def _zapisz_odrzucenie(ladunek: dict, powod: str) -> None:
	frappe.get_doc(
		{
			"doctype": "Failed Lead Sync Log",
			"type": "Failure",
			"lead_data": frappe.as_json(ladunek),
			"traceback": powod,
		}
	).insert(ignore_permissions=True)


def _z_centroidem_kodu(dane: dict) -> dict:
	"""Nowy słownik z danymi lookupu kodu (ops#329): centroid, województwo, powiat, gmina
	i miejscowość, gdy kod ma jedną.

	Lookup to `crm.api.kod_pocztowy.dane_kodu` (cache `Postal Code`, przy braku `cities`
	albo `gmina` Adresy.app z timeoutem 5 s). Każdy błąd lookupu daje leada bez tych pól,
	z notką w Uwagach jak przy nieznanym kodzie, nigdy wyjątek (wpis w Error Log).
	Gmina trafia na leada tylko, gdy istnieje pole `POLE_GMINY_LEADA`."""
	kod = dane.get("custom_install_postal_code")
	if not kod:
		return dane
	try:
		wiersz = dane_kodu(kod)
	except Exception:
		frappe.log_error(title="Webhook leadów: kod pocztowy", message=frappe.get_traceback())
		wiersz = None
	pole_gminy = POLE_GMINY_LEADA if frappe.get_meta("CRM Lead").has_field(POLE_GMINY_LEADA) else None
	return dane_z_kodu_pocztowego(dane, wiersz, pole_gminy)


def _zakolejkuj_sms_powitalny(lead: str) -> None:
	"""Kolejkuje SMS dopiero po commicie leada, z własnym try/except w callbacku.

	Nie używamy `enqueue_after_commit=True`: Frappe woła callbacki `after_commit` bez
	obsługi wyjątków, a `sync_database()` jest w `frappe/app.py` poza blokiem except,
	więc błąd Redis przy kolejkowaniu dałby gołe HTTP 500 po już zapisanym leadzie
	(Make ponowiłby żądanie i dostał `duplikat`). Własny callback łapie wszystko i
	zostawia wpis w Error Log.
	"""

	def _enqueue() -> None:
		try:
			frappe.enqueue("crm.api.sms_powitalny.wyslij_sms_powitalny", queue="short", lead=lead)
		except Exception:
			frappe.log_error(
				title="SMS powitalny",
				message=f"Lead {lead}: nie udało się zakolejkować\n{frappe.get_traceback()}",
			)

	try:
		frappe.db.after_commit.add(_enqueue)
	except Exception:
		frappe.log_error(
			title="SMS powitalny",
			message=f"Lead {lead}: nie udało się zarejestrować callbacku\n{frappe.get_traceback()}",
		)


def _zakolejkuj_sms_dyzurny(lead: str) -> None:
	"""SMS do dyżurnego backoffice (ops#313): ten sam wzorzec co `_zakolejkuj_sms_powitalny`.

	Osobny callback `after_commit` z własnym try/except i wpisem "SMS dyżurowy" w Error Log,
	żeby błąd jednego kanału nie zablokował drugiego ani odpowiedzi webhooka.
	"""

	def _enqueue() -> None:
		try:
			frappe.enqueue("crm.api.sms_dyzur.powiadom_dyzurnego", queue="short", lead=lead)
		except Exception:
			frappe.log_error(
				title="SMS dyżurowy",
				message=f"Lead {lead}: nie udało się zakolejkować\n{frappe.get_traceback()}",
			)

	try:
		frappe.db.after_commit.add(_enqueue)
	except Exception:
		frappe.log_error(
			title="SMS dyżurowy",
			message=f"Lead {lead}: nie udało się zarejestrować callbacku\n{frappe.get_traceback()}",
		)


def _zakolejkuj_powiadomienie_cc(lead: str) -> None:
	"""Dzwonek i okienko dla CC (ops#445): ten sam wzorzec co `_zakolejkuj_sms_dyzurny`."""

	def _enqueue() -> None:
		try:
			frappe.enqueue("crm.api.powiadomienie_cc.powiadom_cc", queue="short", lead=lead)
		except Exception:
			frappe.log_error(
				title="Powiadomienie CC",
				message=f"Lead {lead}: nie udało się zakolejkować\n{frappe.get_traceback()}",
			)

	try:
		frappe.db.after_commit.add(_enqueue)
	except Exception:
		frappe.log_error(
			title="Powiadomienie CC",
			message=f"Lead {lead}: nie udało się zarejestrować callbacku\n{frappe.get_traceback()}",
		)


def _zakolejkuj_sms_lead_bezposredni(lead: str, ponowne: bool = False) -> None:
	"""SMS do handlowca o leadzie z reguły (ops#347): ten sam wzorzec co `_zakolejkuj_sms_dyzurny`.

	Osobny callback `after_commit` z własnym try/except i wpisem "SMS lead bezpośredni" w
	Error Log, żeby błąd kolejkowania nie zablokował innych kanałów ani odpowiedzi webhooka.
	"""

	def _enqueue() -> None:
		try:
			frappe.enqueue(
				"crm.api.sms_lead_bezposredni.powiadom_handlowca", queue="short", lead=lead, ponowne=ponowne
			)
		except Exception:
			frappe.log_error(
				title="SMS lead bezpośredni",
				message=f"Lead {lead}: nie udało się zakolejkować\n{frappe.get_traceback()}",
			)

	try:
		frappe.db.after_commit.add(_enqueue)
	except Exception:
		frappe.log_error(
			title="SMS lead bezpośredni",
			message=f"Lead {lead}: nie udało się zarejestrować callbacku\n{frappe.get_traceback()}",
		)


def _sms_dla_scalonego(lead: str) -> None:
	"""Wybór SMS-a po ponownym zgłoszeniu: handlowiec leada z reguły albo dyżurny jak dotąd.

	Każdy wyjątek (także brak pola schematu) daje tor dyżurnego CC. Dopasowanie reguł nie
	jest uruchamiane od nowa, a właściciel leada nie jest zmieniany."""
	try:
		if frappe.get_meta("CRM Lead").has_field(POLE_ZNACZNIKA):
			wiersz = frappe.db.get_value("CRM Lead", lead, ["lead_owner", POLE_ZNACZNIKA], as_dict=True)
			if wiersz and czy_ponowne_do_handlowca(wiersz.get(POLE_ZNACZNIKA), wiersz.get("lead_owner")):
				_zakolejkuj_sms_lead_bezposredni(lead, ponowne=True)
				return
	except Exception:
		frappe.log_error(title="Webhook leadów: przydział", message=frappe.get_traceback())
	_zakolejkuj_sms_dyzurny(lead)
	_zakolejkuj_powiadomienie_cc(lead)


def _wstaw_leada(dane: dict) -> tuple["frappe.model.document.Document", dict | None]:
	"""Wstawia leada; przy dopasowanej regule od razu z właścicielem (ops#347).

	Zwraca (dokument, przydział albo None). Dopasowanie i insert z właścicielem są w
	`try/except` z savepointem: każdy wyjątek cofa tylko ten insert, idzie do Error Log, a
	lead jest wstawiany jak dotąd, bez przydziału (tor CC)."""
	przydzial = None
	try:
		przydzial = przydziel_wg_reguly(dane)
	except Exception:
		frappe.log_error(title="Webhook leadów: przydział", message=frappe.get_traceback())
	if przydzial is not None:
		savepoint = "webhook_przydzial"
		try:
			frappe.db.savepoint(savepoint)
			doc = frappe.get_doc({"doctype": "CRM Lead", **dane, **przydzial["pola"]}).insert(
				ignore_permissions=True
			)
			return doc, przydzial
		except Exception:
			frappe.log_error(title="Webhook leadów: przydział", message=frappe.get_traceback())
			try:
				frappe.db.rollback(save_point=savepoint)
			except Exception:
				frappe.log_error(title="Webhook leadów: przydział", message=frappe.get_traceback())
	return frappe.get_doc({"doctype": "CRM Lead", **dane}).insert(ignore_permissions=True), None


def _scal_z_istniejacym(dane: dict) -> str | None:
	"""Ponowne zgłoszenie tego samego numeru (ops#324): zwraca nazwę istniejącego leada albo None.

	Zapis przez `frappe.db.set_value`, nie `doc.save()`: konto integracji nie ma DocPerm na
	`CRM Lead`, a dotykamy wyłącznie Uwag i pól tagów, więc walidacje kontrolera (strażnik
	statusu CC, ops#265) nie mają tu nic do ochrony, a `set_value` ich nie uruchamia.
	`update_modified=True` zostawia ślad zmiany na leadzie."""
	nazwa = frappe.db.get_value(
		"CRM Lead", {"mobile_no": dane["mobile_no"]}, "name", order_by="creation desc"
	)
	if not nazwa:
		return None
	istniejacy = frappe.db.get_value(
		"CRM Lead",
		nazwa,
		[
			"custom_uwagi_import",
			"custom_posiadane_produkty",
			"custom_zasady_dotacji",
			"custom_produkt_procesu",
			"custom_kampania_fb",
		],
		as_dict=True,
	)
	if juz_scalone(istniejacy.get("custom_uwagi_import"), dane["facebook_lead_id"]):
		return nazwa
	frappe.db.set_value("CRM Lead", nazwa, pola_do_scalenia(istniejacy, dane), update_modified=True)
	zapisz_slad(nazwa, tresc_sladu_ponownego_zgloszenia(dane), doctype="CRM Lead")
	_sms_dla_scalonego(nazwa)
	return nazwa


@frappe.whitelist(methods=["POST"])
def przyjmij() -> dict:
	"""Zakłada `CRM Lead` z ładunku Make.com; patrz docstring modułu."""
	frappe.only_for(ROLA_INTEGRACJI)
	_sprawdz_limit_zadan()

	try:
		ladunek = _wczytaj_ladunek()
	except LadunekOdrzucony as blad:
		_zapisz_odrzucenie(dict(frappe.form_dict), blad.powod)
		return {"status": "odrzucony", "powod": blad.powod}
	return przyjmij_ladunek(ladunek)


def przyjmij_ladunek(ladunek: dict) -> dict:
	"""Wspólny środek `przyjmij` i powiadomień Meta (`crm.api.leady_meta`, ops#437), bez bramki
	roli i limitu, które należą do wywołującego. Odpowiedzi jak w docstringu modułu."""
	try:
		dane = zbuduj_leada_z_webhooka(ladunek, frappe.utils.today())
	except LadunekOdrzucony as blad:
		_zapisz_odrzucenie(ladunek, blad.powod)
		return {"status": "odrzucony", "powod": blad.powod}

	istniejacy = frappe.db.get_value("CRM Lead", {"facebook_lead_id": dane["facebook_lead_id"]}, "name")
	if istniejacy:
		return {"status": "duplikat", "lead": istniejacy}

	scalony = _scal_z_istniejacym(dane)
	if scalony:
		return {"status": "scalony", "lead": scalony}

	doc, przydzial = _wstaw_leada(_z_centroidem_kodu(dane))
	_zakolejkuj_sms_powitalny(doc.name)
	if przydzial is None:
		_zakolejkuj_sms_dyzurny(doc.name)
		_zakolejkuj_powiadomienie_cc(doc.name)
	else:
		try:
			zapisz_slad_przydzialu(doc.name, przydzial)
		except Exception:
			frappe.log_error(title="Webhook leadów: przydział", message=frappe.get_traceback())
		_zakolejkuj_sms_lead_bezposredni(doc.name)
	return {"status": "utworzony", "lead": doc.name}
