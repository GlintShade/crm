# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""
Leady D2D — statystyki, przydział i mapa (b52, ops#24)
======================================================================

Trzecia noga cyklu leadów D2D, po `ops/crm-leady-pola.py` (issue #19, pola
adresowe/importowe na `CRM Lead`) i `ops/crm-leady-d2d.py` (issue #18,
uprawnienia D2D na `CRM Lead` + słownik siedmiu statusów: Nowy, W kontakcie,
Umówione spotkanie, Nie odbiera, Odmowa, Błędny numer, Skonwertowany). Ten
moduł jest jedyną ścieżką, przez którą admin czyta stan puli leadów i
przydziela paczki repom, oraz przez którą front renderuje mapę.

Frontend musi wołać te metody PEŁNĄ ścieżką kropkowaną
`crm.api.volteo_leady.<metoda>` — gołą nazwą tylko Server Script potrafi się
rozwiązać (patrz `AGENT-PLAYBOOK.md`); to samo dałoby zielone bramki lokalnie
i HTTP 417 w runtime.

Typy statusów, nigdy nazwy
------------------------------
`CRM Lead Status.type` (Open/Ongoing/On Hold/Won/Lost) jest jedynym źródłem
semantyki — nazwy (`lead_status`) to UI i mogą się zmienić bez ostrzeżenia.
Każda funkcja tu buduje mapę nazwa->type raz i rozstrzyga po niej; żadna nie
ma zaszytego literału `"Nowy"` / `"Umówiony"` w warunku SQL.

Definicje (zgodne z `ops/crm-leady-d2d.py`, docstring SEKCJI 2)
------------------------------------------------------------------------
- **nietknięty** (globalnie, w puli) = status typu Open AND
  `ifnull(lead_owner, '') = ''`.
- **nietknięty** (per rep, w `statystyki`) = lead PRZYDZIELONY temu repowi
  (`lead_owner = rep`), którego status wciąż jest typu Open — rep go
  jeszcze nie ruszył.
- **przerobiony** = status typu Won LUB Lost, LUB `converted = 1` (`converted`
  jest historycznym znacznikiem konwersji leada na szansę, funkcja usunięta
  w issue #115 -- pole zostaje na leadach sprzed tej zmiany).
- **w toku** = status typu Ongoing.

Model uprawnień
----------------
`statystyki`, `przydziel` i `przydziel_cc`: wyłącznie `System Manager` /
`Volteo Core Admin` (ten sam zestaw co `crm.api.volteo_uzytkownicy`),
bramkowane `frappe.only_for` jako pierwsza instrukcja. `mapa` jest dla
każdego zalogowanego z prawem odczytu `CRM Lead`, i dlatego MUSI wołać
`frappe.get_list`, nie `frappe.get_all`: `get_list` przepuszcza wynik przez
`crm/permissions/org_hierarchy.py` (permission query conditions już
podpięte w `hooks.py` dla `CRM Lead`), więc rep dostaje tylko swoje/mu
przypisane leady, a admin/backend (bypass w `org_hierarchy.py`) widzi
wszystkie. `get_all` ignoruje uprawnienia i byłby wyciekiem całej bazy
leadów do każdego repa D2D.

Statystyki per CC i kaskada powiatu (issue #104)
------------------------------------------------------------------------
`statystyki` zwraca teraz też klucz `cc`: per aktywna osoba CC liczniki
`przydzielone` (wszystkie leady z `custom_cc = ta osoba`), `obdzwonione`
(status inny niż typu Open, czyli inny niż jedyny status "Nowy" -- patrz
"Typy statusów, nigdy nazwy" powyżej), `umowione` (status typu Won, czyli
"Umówiony", jedyny status tego typu od issue #121) i `przekazane` (lead ma
już niepuste `lead_owner`). Jedno zapytanie `frappe.get_all` grupujące po
`custom_cc`, bez N+1 -- ten sam wzorzec co pętla `handlowcy` obok.

`powiaty(wojewodztwo)` daje frontowi (`LeadyPrzydzial.vue`) kaskadę selecta
Powiat od wybranego województwa: bez tego endpointu select powiatu byłby
albo niezależną globalną agregacją (stary stan, patrz komentarz w
`LeadyPrzydzial.vue`), albo front musiałby wołać strażnikowany
`frappe.client.get_list`/`get_count` z filtrem po `custom_voivodeship`, co
strażnik (`crm.api.volteo_filtry_guard`) i tak by przepuścił (pole jest na
allowliście), ale to dodatkowy niepotrzebny endpoint ogólnego przeznaczenia
zamiast wąskiego, celowego.

Dwupoziomowy przydział CC->handlowiec (ops#93, issue #88)
------------------------------------------------------------------------
`przekaz_handlowcowi` (detal, jeden lead na wywołanie) jest dostępny dla
Administratora/`BYPASS_ROLES` ORAZ dla CC (rola `Volteo Call Center`)
ustawionego jako `custom_cc` na TYM konkretnym leadzie, nie dla dowolnego
CC. `custom_cc` NIE jest zmieniane przy przekazaniu: CC zachowuje
widoczność leada (decyzja właściciela). `handlowcy` daje CC listę
handlowców D2D do wyboru w UI, bo `widoczni_uzytkownicy` (poddrzewo
hierarchii) dałby CC spoza hierarchii pustą listę. Oba zapisy (`przydziel_cc`,
`przekaz_handlowcowi`) wołają `crm.volteo_aktywnosc.zapisz_slad(...,
doctype="CRM Lead")`, żeby przydział/przekazanie zostawiały ślad w zakładce
Aktywność leada. `crm.api.activities.get_lead_activities` maskuje tożsamość
CC dla roli `Volteo D2D Sales` (patrz `crm.volteo_aktywnosc.tekst_widoczny_dla`),
bo handlowiec nie ma widzieć pola „Przypisany CC”.

Pułapka None-vs-0 na `custom_lat`/`custom_lng`
------------------------------------------------------------------------
Kolumna Float jest `NOT NULL DEFAULT 0` — nieustawiona współrzędna czyta się
jako `0.0`, nie `None` (patrz `ops/crm-leady-pola.py`, sekcja "Pułapka
None-vs-0"). `mapa()` filtruje `custom_lat != 0`, więc leady bez geokodu po
prostu nie trafiają na mapę zamiast renderować się w (0, 0).

`przydziel` — bramka flagi `custom_linia_leady` (issue #27)
------------------------------------------------------------------------
Od issue #27 `przydziel` odrzuca przydział, gdy docelowy handlowiec nie ma
flagi `custom_linia_leady` na koncie (analogicznie do
`custom_linia_oze`/`custom_linia_cp` z b51,
`crm.api.volteo_ma_linie`). Sprawdzenie idzie przez współdzielony helper
`crm.permissions.org_hierarchy._ma_linie_leady` — ten sam, który bramkuje
`get_lead_permission_query_conditions`/`has_lead_permission` — żeby "kto
może zostać przydzielony" i "kto widzi przydzielone leady" nigdy nie
rozjechały się w dwóch osobnych implementacjach tej samej reguły. Bramka
stoi tuż po walidacji roli `Volteo D2D Sales` poniżej: bez roli D2D handlowiec
i tak nie mógłby zobaczyć leada, więc kolejność (rola najpierw, potem linia)
daje czytelniejszy komunikat błędu.

Wzorzec zaczerpnięty z `crm.api.volteo_uzytkownicy` / `crm.api.volteo_panele`
--------------------------------------------------------------------------------
Bramka wejścia (`frappe.only_for`) jako pierwsza instrukcja, komunikaty
błędów po polsku przez `frappe.throw`, adnotacje typów na każdym parametrze
(wymóg `require_type_annotated_api_methods`). Parametry liczbowe (`ilosc`)
przychodzą jako stringi przy wywołaniu HTTP form-encoded — adnotacja `int`
sama NIE rzutuje, więc `cint()` jawnie w ciele funkcji, tak jak
`volteo_panele` robi dla wartości liczbowych karty.
"""

import frappe
from frappe import _
from frappe.utils import cint

from crm.api.doc import (
	KLUCZ_KATEGORII,
	_kategorie_leadow_teraz,
	_normalizuj_zakres_dnia,
	_podstaw_dzis,
	_podstaw_me,
	_rozwin_filtry_tagow,
	_sprawdz_filtry,
	convert_filter_to_tuple,
	rozwin_grupy,
)
from crm.api.komentarze import liczby_zmian_komentarzy
from crm.api.limit_zadan import rate_limit
from crm.permissions.org_hierarchy import (
	BYPASS_ROLES,
	_ma_linie_leady,
	cc_widzi_wszystkie_leady,
	czy_autor_ma_role_cc,
	filtry_bez_ukrytych,
	lead_ukryty_dla,
	sql_bez_ukrytych,
)
from crm.volteo_aktywnosc import czy_dokument_maskuje_cc, maskuj_autora_cc, tekst_sladu, zapisz_slad
from crm.volteo_kategorie import moze_widziec
from crm.volteo_leady_telefon import normalizuj_filtr_telefonu
from crm.volteo_przydzial import normalizuj_wartosci_geo
from crm.volteo_szansa_doradca import normalizuj_partie

DOPUSZCZONE_ROLE_WOLAJACEGO = ("System Manager", "Volteo Core Admin")
# Decyzja wlasciciela 2026-11-25 (ops#426): backoffice przypisuje leady do CC z listy; custom_cc to permlevel 2 bez zapisu dla Volteo Backend, wiec ta bramka API jest kontrola.
ROLE_PRZYDZIALU_CC = (*DOPUSZCZONE_ROLE_WOLAJACEGO, "Volteo Backend")
ROLA_D2D = "Volteo D2D Sales"
ROLA_CC = "Volteo Call Center"

ILOSC_MIN = 1
ILOSC_MAX = 100
ILOSC_DOMYSLNA = 20

#: Limit liczby leadów przydzielanych JEDNYM wywołaniem przydziel_cc (ops#93).
#: Wyższy niż ILOSC_MAX z przydziel powyżej, bo zapis idzie przez db.set_value
#: (bez doc.save) -- kontroler CRMLead nie ma tu nic do zrobienia dla custom_cc,
#: w odróżnieniu od lead_owner (share_with_agent/assign_agent w validate()).
LIMIT_PRZYDZIAL_CC = 2000


def _mapa_typow_statusow() -> dict[str, str]:
	"""Nazwa statusu -> type ('Open'/'Ongoing'/'On Hold'/'Won'/'Lost'), zbudowana
	raz na wywołanie. Jedyne miejsce, które czyta `CRM Lead Status.type` dla
	tego modułu — każda funkcja poniżej rozstrzyga semantykę przez to, nigdy
	po nazwie statusu."""
	return {
		row.name: row.type
		for row in frappe.get_all("CRM Lead Status", fields=["name", "type"])
	}


def _nazwy_statusow_typu(status_type_map: dict[str, str], typ: str) -> list[str]:
	return [name for name, t in status_type_map.items() if t == typ]


def _aktywni_d2d_reprezentanci() -> list[dict]:
	"""Userzy `enabled=1` z rolą `Volteo D2D Sales` i włączoną linią Leady
	(`custom_linia_leady`), posortowani po nazwisku. Filtr linii Leady jest
	bramkowany `has_field`, żeby strona bez tego pola (schemat jeszcze nie
	przeprowadzony) nie budowała zapytania po nieznanej kolumnie, tak jak
	`crm.permissions.org_hierarchy._permission_query_conditions` bramkuje
	`custom_cc`. Bez tego filtra ten helper karmił `handlowcy()` (lista w
	`PrzekazHandlowcowi.vue` i `LeadSzybkiPodglad.vue`) oraz panel „Przydział
	leadów" (Ustawienia) osobami bez dostępu do modułu Leady, mimo że
	`przydziel`/`przekaz_handlowcowi` i tak takiego handlowca odrzuca przez
	`_waliduj_handlowca`: widoczny na liście, ale odrzucany przy zapisie, co
	jest mylącym interfejsem (zgłoszenie właściciela 2026-09-10)."""
	nazwy = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ROLA_D2D},
		pluck="parent",
	)
	if not nazwy:
		return []
	filtry = {"name": ["in", nazwy], "enabled": 1}
	if frappe.get_meta("User").has_field("custom_linia_leady"):
		filtry["custom_linia_leady"] = 1
	return frappe.get_all(
		"User",
		filters=filtry,
		fields=["name", "full_name"],
		order_by="full_name asc",
	)


@frappe.whitelist()
def statystyki() -> dict:
	"""Per-rep liczniki (przydzielone/nietknięte/w_toku/przerobione) dla każdego
	aktywnego handlowca D2D, per-CC liczniki (przydzielone/obdzwonione/umowione/
	przekazane, issue #104) dla każdej aktywnej osoby CC, plus pula nieprzydzielonych
	nietkniętych leadów z rozkładem per województwo/powiat. Admin-only."""
	frappe.only_for(DOPUSZCZONE_ROLE_WOLAJACEGO, True)

	status_type_map = _mapa_typow_statusow()
	reprezentanci = _aktywni_d2d_reprezentanci()
	rep_names = [r.name for r in reprezentanci]

	liczniki = {
		name: {
			"przydzielone": 0,
			"nietkniete": 0,
			"w_toku": 0,
			"przerobione": 0,
		}
		for name in rep_names
	}

	if rep_names:
		leady_reprezentantow = frappe.get_all(
			"CRM Lead",
			filters={"lead_owner": ["in", rep_names], **filtry_bez_ukrytych()},
			fields=["lead_owner", "status", "converted"],
		)
		for lead in leady_reprezentantow:
			bucket = liczniki[lead.lead_owner]
			bucket["przydzielone"] += 1
			typ = status_type_map.get(lead.status)
			if typ == "Open":
				bucket["nietkniete"] += 1
			# ops#93 / L04 (issue #89): "Odłożony" (On Hold, wprowadzony w
			# migracji statusów CC) liczy się jako w toku, tak samo jak
			# Ongoing -- lead na tym statusie nie jest ani porzucony, ani
			# przerobiony, wciąż czeka na kolejny kontakt/spotkanie.
			if typ in ("Ongoing", "On Hold"):
				bucket["w_toku"] += 1
			# `converted = 1` przetrwa jako historyczny znacznik (issue #115),
			# leady sprzed usunięcia konwersji mogą go jeszcze nosić.
			if typ in ("Won", "Lost") or cint(lead.converted):
				bucket["przerobione"] += 1

	handlowcy = [
		{
			"user": r.name,
			"full_name": r.full_name,
			**liczniki[r.name],
		}
		for r in reprezentanci
	]

	# Statystyki per CC (issue #104), lustro pętli handlowców powyżej. Jedno
	# zapytanie frappe.get_all grupujące po custom_cc, bez N+1 -- patrz
	# docstring modułu "Statystyki per CC i kaskada powiatu".
	cc_reprezentanci = _aktywni_cc_reprezentanci()
	cc_names = [r.name for r in cc_reprezentanci]

	cc_liczniki = {
		name: {
			"przydzielone": 0,
			"obdzwonione": 0,
			"umowione": 0,
			"przekazane": 0,
		}
		for name in cc_names
	}

	if cc_names:
		leady_cc = frappe.get_all(
			"CRM Lead",
			filters={"custom_cc": ["in", cc_names], **filtry_bez_ukrytych()},
			fields=["custom_cc", "status", "lead_owner"],
		)
		for lead in leady_cc:
			bucket = cc_liczniki[lead.custom_cc]
			bucket["przydzielone"] += 1
			typ = status_type_map.get(lead.status)
			# "obdzwonione" = status INNY niż typu Open (jedyny status typu
			# Open to "Nowy") -- rozstrzygane po type, nigdy po literale, tak
			# jak reszta tego modułu (patrz "Typy statusów, nigdy nazwy").
			if typ != "Open":
				bucket["obdzwonione"] += 1
			# "umowione" = status typu Won (jedyny taki status to "Umówiony"
			# od issue #121, patrz ops/crm-leady-call-center.py sekcja VERIFY).
			if typ == "Won":
				bucket["umowione"] += 1
			if (lead.lead_owner or "").strip():
				bucket["przekazane"] += 1

	cc = [
		{
			"user": r.name,
			"full_name": r.full_name,
			**cc_liczniki[r.name],
		}
		for r in cc_reprezentanci
	]

	# Pula: nietknięte leady bez ownera, wg tej samej definicji co
	# ops/crm-leady-d2d.py — status typu Open AND ifnull(lead_owner,'')=''.
	open_status_names = _nazwy_statusow_typu(status_type_map, "Open")
	pula_wiersze = (
		frappe.db.sql(
			f"""
			select custom_voivodeship as wojewodztwo, custom_powiat as powiat
			from `tabCRM Lead`
			where status in %(statuses)s
			  and ifnull(lead_owner, '') = ''
			  {sql_bez_ukrytych()}
			""",
			{"statuses": open_status_names},
			as_dict=True,
		)
		if open_status_names
		else []
	)

	per_wojewodztwo: dict[str, int] = {}
	per_powiat: dict[str, int] = {}
	for wiersz in pula_wiersze:
		woj = wiersz.wojewodztwo or "(brak)"
		pow_ = wiersz.powiat or "(brak)"
		per_wojewodztwo[woj] = per_wojewodztwo.get(woj, 0) + 1
		per_powiat[pow_] = per_powiat.get(pow_, 0) + 1

	return {
		"handlowcy": handlowcy,
		"cc": cc,
		"pula": {
			"razem": len(pula_wiersze),
			"wojewodztwa": per_wojewodztwo,
			"powiaty": per_powiat,
		},
	}


def _normalizuj_liste_lub_string(wartosc: str | list | tuple | None) -> list[str]:
	"""Cienki adapter nad `crm.volteo_przydzial.normalizuj_wartosci_geo`
	(frappe-free, z realnym unittestem -- patrz `crm/test_volteo_przydzial.py`
	i docstring modułu dla pełnego wytłumaczenia podziału odpowiedzialności).

	NIE używa `frappe.parse_json` -- znaleziona w QA pułapka (2026-10-01):
	`frappe.parse_json` w Frappe 15 to zwykłe `json.loads(val)` na KAŻDYM
	stringu, więc `frappe.parse_json("mazowieckie")` rzuca
	`JSONDecodeError` zamiast zwrócić goły string bez zmian. Dekodowanie
	ewentualnego JSON-stringa listy (`'["mazowieckie","slaskie"]'`, kształt,
	w jakim `LeadyPrzydzial.vue` wysyła wielokrotny wybór przez
	`JSON.stringify` w `makeParams`) dzieje się więc wyłącznie wewnątrz
	`normalizuj_wartosci_geo` (rozpoznanie po `"["` na początku, patrz jej
	docstring), a ten adapter przekazuje `wartosc` do niej BEZ ŻADNEGO
	wstępnego przetwarzania. Jedyna rola tego adaptera: zamienić
	`ValueError` z modułu frappe-free na polski `frappe.throw`, żeby ten
	plik (który i tak importuje frappe) został jedynym miejscem, gdzie
	`crm.volteo_przydzial` styka się z frameworkiem."""
	try:
		return normalizuj_wartosci_geo(wartosc)
	except ValueError as exc:
		frappe.throw(_(str(exc)))


@frappe.whitelist()
def powiaty(wojewodztwo: str | list[str] | None = None) -> list[str]:
	"""Lista unikalnych powiatów występujących wśród leadów jednego lub kilku
	województw naraz, posortowana rosnąco -- kaskada selecta Powiat w
	`LeadyPrzydzial.vue` (issue #104, rozszerzone na wiele województw naraz
	w issue #216), niezależna od globalnej agregacji
	`statystyki().pula.powiaty` (patrz docstring modułu "Statystyki per CC i
	kaskada powiatu"). Admin-only, jak pozostałe funkcje w tym module poza
	`mapa`/`przekaz_handlowcowi`/`handlowcy`.

	`wojewodztwo` przyjmuje pojedynczy string (zgodność wsteczna -- tak woła
	dziś panel przy jednym zaznaczeniu, i tak prawdopodobnie zawoła
	przyszły pasek szybkich filtrów leadów, patrz issue "Powiat z listy
	wartości"), JSON-string listy albo listę -- patrz
	`_normalizuj_liste_lub_string` powyżej. Pusty/brakujący `wojewodztwo`
	zwraca pustą listę -- front wtedy pokazuje niezawężoną pulę powiatów
	zamiast pustego selecta (patrz `dostepnePowiaty` w `LeadyPrzydzial.vue`)."""
	frappe.only_for(DOPUSZCZONE_ROLE_WOLAJACEGO, True)

	wojewodztwa = _normalizuj_liste_lub_string(wojewodztwo)
	if not wojewodztwa:
		return []

	return frappe.get_list(
		"CRM Lead",
		filters={"custom_voivodeship": ["in", wojewodztwa], "custom_powiat": ["is", "set"]},
		pluck="custom_powiat",
		distinct=True,
		order_by="custom_powiat asc",
		limit_page_length=0,
	)


@frappe.whitelist()
def powiaty_filtra(wojewodztwa: str | list[str] | None = None) -> list[str]:
	"""Lista unikalnych powiatów WIDOCZNYCH WOŁAJĄCEMU leadów, opcjonalnie
	zawężona do jednego lub kilku województw naraz, posortowana rosnąco --
	zasila pole "Powiat" z wielokrotnym wyborem na pasku szybkich filtrów
	leadów i w popoverze "Filtr" (issue #218, konfiguracja w
	`crm.volteo_lista_szans.POLA_WARTOSCI_LEAD`), NIE kaskadę panelu
	przydziału (`powiaty` powyżej -- ten sam kształt parametru, inny model
	uprawnień, patrz niżej, i celowo osobna funkcja: `powiaty` zostaje
	admin-only i każda zmiana jej gatingu pod issue #216 nie ma wpływu na
	pasek filtrów widoczny handlowcom/CC).

	Model uprawnień, w odróżnieniu od `powiaty` (`DOPUSZCZONE_ROLE_WOLAJACEGO`,
	admin-only): dostępna dla KAŻDEGO zalogowanego z prawem odczytu `CRM
	Lead` (pasek filtrów widzą też handlowcy D2D i CC z flagą
	`custom_linia_leady` -- patrz "Model uprawnień" w docstringu modułu).
	Jak `mapa()` powyżej, MUSI wołać `frappe.get_list`, NIGDY `get_all`:
	`get_list` przepuszcza wynik przez permission query conditions
	(`crm/permissions/org_hierarchy.py`, już podpięte w `hooks.py` dla `CRM
	Lead`), które same w sobie już stosują bramkę `_ma_linie_leady` (przez
	`get_lead_permission_query_conditions` -- `1=0` dla D2D bez flagi,
	patrz jej docstring) -- więc, dokładnie jak w `mapa`, nie trzeba
	wołać `_ma_linie_leady` tutaj jeszcze raz wprost. Rep dostaje więc
	powiaty WYŁĄCZNIE swoich/mu przypisanych leadów, CC powiaty leadów ze
	swoim `custom_cc`, admin/backend (bypass) wszystkie. Jawny
	`frappe.has_permission` poniżej jest dodatkowym, czytelnym bezpiecznikiem
	wejścia (odrzuca użytkownika bez JAKIEGOKOLWIEK prawa odczytu `CRM
	Lead` z czytelnym błędem zamiast pustej listy) -- `mapa` nie ma takiej
	jawnej bramki i polega wyłącznie na niejawnym wymuszeniu `get_list`
	(patrz jej docstring "mapa jest dla każdego zalogowanego z prawem
	odczytu CRM Lead").

	`wojewodztwa` przyjmuje pojedynczy string, JSON-string listy albo listę
	-- patrz `_normalizuj_liste_lub_string`. Pusty/brakujący `wojewodztwa`
	zwraca WSZYSTKIE powiaty widoczne wołającemu (front wtedy pokazuje
	niezawężoną pulę, zgodnie z brzmieniem issue #218: "Bez województwa:
	wszystkie widoczne powiaty")."""
	if not frappe.has_permission("CRM Lead", "read"):
		frappe.throw(_("Brak uprawnień do odczytu leadów."), frappe.PermissionError)

	wojewodztwa_lista = _normalizuj_liste_lub_string(wojewodztwa)

	filters: dict = {"custom_powiat": ["is", "set"]}
	if wojewodztwa_lista:
		filters["custom_voivodeship"] = ["in", wojewodztwa_lista]

	return frappe.get_list(
		"CRM Lead",
		filters=filters,
		pluck="custom_powiat",
		distinct=True,
		order_by="custom_powiat asc",
		limit_page_length=0,
	)


@frappe.whitelist()
def kampanie_fb_filtra(wojewodztwa: str | list[str] | None = None) -> list[str]:
	"""Unikalne kampanie FB (`custom_kampania_fb`) WIDOCZNYCH wolajacemu leadow,
	posortowane, opcjonalnie zawezone do wojewodztw -- zasila pole "Kampania FB"
	na pasku szybkich filtrow leadow (ops#392, `POLA_WARTOSCI_LEAD`). Model
	uprawnien i `get_list` jak w `powiaty_filtra`; leady bez kampanii pomija."""
	if not frappe.has_permission("CRM Lead", "read"):
		frappe.throw(_("Brak uprawnień do odczytu leadów."), frappe.PermissionError)

	wojewodztwa_lista = _normalizuj_liste_lub_string(wojewodztwa)

	filters: dict = {"custom_kampania_fb": ["is", "set"]}
	if wojewodztwa_lista:
		filters["custom_voivodeship"] = ["in", wojewodztwa_lista]

	return frappe.get_list(
		"CRM Lead",
		filters=filters,
		pluck="custom_kampania_fb",
		distinct=True,
		order_by="custom_kampania_fb asc",
		limit_page_length=0,
	)


def _waliduj_handlowca(handlowiec: str) -> None:
	"""Waliduje, że `handlowiec` to istniejące, włączone konto z rolą `Volteo D2D
	Sales` i dostępem do modułu Leady (`custom_linia_leady`). Wydzielone z `przydziel`
	(ops#93), żeby `przydziel` i `przekaz_handlowcowi` rzucały identyczne komunikaty
	błędów zamiast dryfować w dwóch kopiach tej samej logiki."""
	if not handlowiec:
		frappe.throw(_("Handlowiec jest wymagany."))
	if not frappe.db.exists("User", handlowiec):
		frappe.throw(_("Użytkownik {0} nie istnieje.").format(handlowiec))
	if not frappe.db.get_value("User", handlowiec, "enabled"):
		frappe.throw(_("Konto {0} jest wyłączone.").format(handlowiec))
	if not frappe.db.exists(
		"Has Role", {"parent": handlowiec, "parenttype": "User", "role": ROLA_D2D}
	):
		frappe.throw(
			_("Użytkownik {0} nie ma roli {1}.").format(handlowiec, ROLA_D2D)
		)
	# Bramka flagi custom_linia_leady (issue #27) — patrz docstring modułu
	# "przydziel — bramka flagi custom_linia_leady". Współdzielony helper z
	# crm.permissions.org_hierarchy, ta sama reguła, która bramkuje widoczność
	# leadów dla tego handlowca.
	if not _ma_linie_leady(handlowiec):
		frappe.throw(
			_(
				"Użytkownik {0} nie ma dostępu do modułu Leady, włącz linię "
				"Leady w Ustawienia → Użytkownicy przed przydzieleniem."
			).format(handlowiec)
		)


def _waliduj_cc(cc: str) -> None:
	"""Waliduje, że `cc` to istniejące, włączone konto z rolą `Volteo Call Center`
	i dostępem do modułu Leady (`custom_linia_leady`), lustro `_waliduj_handlowca`
	powyżej, dla drugiej strony przydziału (ops#93, issue #88)."""
	if not cc:
		frappe.throw(_("CC jest wymagany."))
	if not frappe.db.exists("User", cc):
		frappe.throw(_("Użytkownik {0} nie istnieje.").format(cc))
	if not frappe.db.get_value("User", cc, "enabled"):
		frappe.throw(_("Konto {0} jest wyłączone.").format(cc))
	if not frappe.db.exists("Has Role", {"parent": cc, "parenttype": "User", "role": ROLA_CC}):
		frappe.throw(_("Użytkownik {0} nie ma roli {1}.").format(cc, ROLA_CC))
	if not _ma_linie_leady(cc):
		frappe.throw(
			_(
				"Użytkownik {0} nie ma dostępu do modułu Leady, włącz linię "
				"Leady w Ustawienia → Użytkownicy przed przydzieleniem."
			).format(cc)
		)


@frappe.whitelist()
def przydziel(
	handlowiec: str,
	ilosc: int = ILOSC_DOMYSLNA,
	wojewodztwo: str | list[str] | None = None,
	powiat: str | list[str] | None = None,
	miasto: str | None = None,
) -> dict:
	"""Przydziela paczkę geograficznie zwartych, nietkniętych leadów jednemu
	handlowcowi D2D. `ilosc` jest rzutowana i przycinana do 1..100 (parametry
	HTTP przychodzą jako stringi). Admin-only. Zapis idzie przez
	`doc.save(ignore_permissions=True)` na każdym leadzie z osobna, żeby
	kontroler (`crm/fcrm/doctype/crm_lead/crm_lead.py:86-96`) odpalił
	`assign_agent`/`share_with_agent`, to jedyny sposób, żeby rep dostał
	widoczność (ToDo + share) bez pisania nowego kodu uprawnień tutaj.

	`wojewodztwo`/`powiat` (issue #216): każdy przyjmuje pojedynczy string
	(zgodność wsteczna), JSON-string listy albo listę -- patrz
	`_normalizuj_liste_lub_string`. Warunek SQL dla każdego idzie jako
	`IN %(...)s` z listą jako wartość parametru (ten sam wzorzec, jakim
	ten sam warunek niżej już buduje `status in %(statuses)s`), NIGDY
	sklejanie wartości w string -- dopisywany tylko, gdy lista jest
	niepusta, więc pusty `IN ()` nigdy nie trafia do zapytania."""
	frappe.only_for(DOPUSZCZONE_ROLE_WOLAJACEGO, True)

	handlowiec = (handlowiec or "").strip()
	_waliduj_handlowca(handlowiec)

	ilosc = cint(ilosc)
	if ilosc < ILOSC_MIN:
		ilosc = ILOSC_MIN
	elif ilosc > ILOSC_MAX:
		ilosc = ILOSC_MAX

	status_type_map = _mapa_typow_statusow()
	open_status_names = _nazwy_statusow_typu(status_type_map, "Open")
	if not open_status_names:
		frappe.throw(
			_("Brak statusu leada typu Open — nie można wyznaczyć puli nieprzydzielonych.")
		)

	warunki = ["status in %(statuses)s", "converted = 0", "ifnull(lead_owner, '') = ''"]
	wartosci = {"statuses": open_status_names}

	wojewodztwa = _normalizuj_liste_lub_string(wojewodztwo)
	if wojewodztwa:
		warunki.append("custom_voivodeship in %(wojewodztwa)s")
		wartosci["wojewodztwa"] = wojewodztwa

	powiaty_lista = _normalizuj_liste_lub_string(powiat)
	if powiaty_lista:
		warunki.append("custom_powiat in %(powiaty)s")
		wartosci["powiaty"] = powiaty_lista

	miasto = (miasto or "").strip()
	if miasto:
		warunki.append("custom_install_city = %(miasto)s")
		wartosci["miasto"] = miasto

	gdzie = " and ".join(warunki) + sql_bez_ukrytych()  # ops#448

	# Paczka ma być geograficznie ZWARTA (sąsiednie kody pocztowe), nie
	# losowa próbka z całego województwa/powiatu. Dwustopniowy order by:
	# MariaDB sortuje NULL/'' PRZED wszystkim w ASC, więc bez pierwszego
	# klucza leady bez kodu pocztowego (~810 na produkcyjnym imporcie)
	# zawsze wygrywałyby paczkę jako pierwsze mimo bycia geograficznie
	# bezużyteczne — pierwszy klucz spycha puste/NULL kody na koniec,
	# drugi sortuje właściwe kody rosnąco jak dotychczas.
	kandydaci = frappe.db.sql(
		f"""
		select name
		from `tabCRM Lead`
		where {gdzie}
		order by (custom_install_postal_code is null or custom_install_postal_code = '') asc,
		         custom_install_postal_code asc
		limit %(limit)s
		""",
		{**wartosci, "limit": ilosc},
		pluck=True,
	)

	przydzielone_nazwy = []
	# VOLTEO (SMS do handlowca): pakiet nie wysyla SMS do handlowca (decyzja D7);
	# flaga czytana w crm.api.sms_handlowiec.zakolejkuj_sms_handlowca, poprzednia
	# wartosc przywracana zawsze, takze po wyjatku.
	poprzednia_flaga_sms = frappe.flags.get("volteo_bez_sms_handlowca")
	frappe.flags.volteo_bez_sms_handlowca = True
	try:
		for nazwa_leada in kandydaci:
			doc = frappe.get_doc("CRM Lead", nazwa_leada)
			doc.lead_owner = handlowiec
			doc.save(ignore_permissions=True)
			przydzielone_nazwy.append(nazwa_leada)
	finally:
		frappe.flags.volteo_bez_sms_handlowca = poprzednia_flaga_sms

	pozostalo_w_puli = frappe.db.sql(
		f"""
		select count(*) as cnt
		from `tabCRM Lead`
		where {gdzie}
		""",
		wartosci,
		as_dict=True,
	)[0].cnt

	return {
		"przydzielono": len(przydzielone_nazwy),
		"leady": przydzielone_nazwy,
		"pozostalo_w_puli": pozostalo_w_puli,
	}


@frappe.whitelist()
def mapa(
	filters: str | dict | None = None,
	default_filters: str | dict | None = None,
) -> list[dict]:
	"""Leady z geokodem dla widoku mapy. `frappe.get_list` (NIGDY `get_all` —
	patrz docstring modułu) przepuszcza wynik przez scoping z
	`crm/permissions/org_hierarchy.py`: rep dostaje tylko swoje/przypisane
	leady, admin/backend wszystkie. `custom_lat != 0` odcina leady bez
	geokodu (kolumna NOT NULL DEFAULT 0 — 0 znaczy "nie ustawiono", nie
	prawdziwą współrzędną).

	Issue #100 (jedna pozycja „Leady", przełącznik widoku Tabela/Mapa):
	`filters`/`default_filters` to DOKŁADNIE ten sam kontrakt, jaki
	`ViewControls.vue` wysyła do `crm.api.doc.get_data`, Mapa czyta je z
	`props.list.params` (ten sam zasób co Tabela) i przekazuje tu bez
	zmian, więc oba widoki dzielą filtry, quick filters i zapisane widoki.
	Oba parametry mogą przyjść jako JSON string (tak wysyła `createResource`)
	albo już jako dict/None. `@me` podstawiane przez `_podstaw_me` (ten sam
	moduł co `get_data`, patrz jego docstring) WYŁĄCZNIE w `filters`  -  zgodnie
	z zachowaniem `get_data`, `default_filters` scala się PO podstawieniu,
	bez własnego `@me` (statyczny filtr `{"converted": 0}` z `Leads.vue` i
	tak nigdy go nie zawiera). Issue #128: `@dzis` podstawiane analogicznie
	przez `_podstaw_dzis` (ten sam moduł, ten sam `filters`-only zakres, tuż
	po `@me`), dla dat pól CC (`custom_kolejny_kontakt`, Date) i handlowca
	(`custom_termin_spotkania`, Datetime) -- patrz widok „Kolejny kontakt do
	dziś" (`ops/crm-lista-leadow.py` KROK 4). Issue ops#220: `_normalizuj_zakres_dnia`
	(ten sam moduł, wołana TUŻ PO `_podstaw_dzis`) nadaje operatorom "<="/">"
	na `custom_termin_spotkania` (Datetime) semantykę "cały dzień" -- bez
	tego granica dnia w filtrze mapy liczyłaby się inaczej niż w liście/
	panelu „Szybki podgląd", mimo że to ten sam kontrakt filtrów (patrz
	akapit o issue #100 wyżej). `_sprawdz_filtry` (ten sam
	strażnik permlevel co `get_data`/`przydziel_cc`) rzuca `PermissionError`,
	jeśli scalone filtry odwołują się do pola bez uprawnienia odczytu (np.
	`custom_cc` dla `Volteo D2D Sales`)  -  sprawdzane PO scaleniu, tak jak w
	`get_data`.

	`convert_filter_to_tuple` (już istniejący w `crm.api.doc`, oparty o
	`frappe.utils.make_filter_tuple`) zamienia scalony dict na listę krotek
	`[doctype, pole, operator, wartość]`, ta sama funkcja, której rdzeń
	Frappe używa wszędzie indziej do tego samego celu, więc poprawnie
	rozumie zarówno skalarną wartość (operator "="), jak i wartość-listę
	`[operator, wartość]` (`"in"`, `"like"`, `"timespan"`, …) bez ręcznego
	przepisywania tej logiki tutaj. Warunek geokodu dokładany jest jako
	OSOBNA krotka na końcu (nie scalany do `filters` przed konwersją), żeby
	nigdy nie mógł zostać po cichu nadpisany, gdyby kiedyś `custom_lat`
	trafił na listę filtrowalnych pól leadów.

	Issue #97 (panel „Szybki podgląd"): dołożone pięć pól potrzebnych do
	dymka pinezki i nagłówka panelu (`custom_cc`, `custom_import_source`,
	`custom_posiadane_produkty`, `custom_status_zrodla`, `mobile_no`).
	`custom_cc` siedzi na permlevel 2 (`ops/crm-leady-call-center.py`), więc
	`get_list` i tak wytnie go dla `Volteo D2D Sales`, nie trzeba tego
	obsługiwać ręcznie tutaj.

	Issue #101 (ustawienia mapy, pole dymku "termin spotkania"): dołożone
	`custom_termin_spotkania`, bez zmiany reszty kontraktu.

	Issue #129 (grupy filtrów ORAZ/ALBO): `rozwin_grupy` (ten sam helper co
	`crm.api.doc.get_data`) rozwija ewentualny klucz `volteo_grupy` na
	`name in [...]` -- wołany PO scaleniu `default_filters` (tak samo jak
	w `get_data`), PRZED `_sprawdz_filtry`, żeby ten strażnik nie odrzucił
	klucza jako nieznane pole. Bez klucza w `filters` to no-op -- widok
	mapy dzieli DOKŁADNIE ten sam kontrakt filtrów co lista (patrz akapit
	o issue #100 wyżej), więc widok „Do obdzwonienia" (grupy) działa
	identycznie na obu."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	default_filters = (
		frappe.parse_json(default_filters)
		if isinstance(default_filters, str)
		else (default_filters or {})
	)

	filters = _podstaw_me(filters)
	filters = _podstaw_dzis(filters, "CRM Lead")
	filters = _normalizuj_zakres_dnia(filters, "CRM Lead")
	filters = {**filters, **default_filters}

	# VOLTEO (ops#393): mapa nie ukrywa leadow wg kategorii, tylko je przygasza po stronie
	# frontendu, wiec filtr `volteo_kategoria` (z `filters` i `default_filters`) jest tu
	# zawsze usuwany, takze dla uprawnionych.
	filters.pop(KLUCZ_KATEGORII, None)

	filters = rozwin_grupy("CRM Lead", filters)

	# VOLTEO (issue ops#150): rozwiniecie filtrow po polach "produktow
	# leada" (custom_posiadane_produkty/custom_produkt_procesu) na
	# "name in [...]" -- w tym samym miejscu co get_data (crm.api.doc), PO
	# rozwin_grupy, PRZED _sprawdz_filtry, zeby mapa i lista dzielily
	# identyczna semantyke filtrow tagow.
	filters = _rozwin_filtry_tagow("CRM Lead", filters)

	# VOLTEO (ops#311): ta sama normalizacja filtra telefonu co w get_data.
	filters = normalizuj_filtr_telefonu(filters)

	_sprawdz_filtry("CRM Lead", filters)

	filtry_tuples = convert_filter_to_tuple("CRM Lead", filters)
	filtry_tuples = [*filtry_tuples, ["CRM Lead", "custom_lat", "!=", 0]]

	fields = [
		"name",
		"lead_name",
		"status",
		"custom_lat",
		"custom_lng",
		"lead_owner",
		"custom_install_city",
		"custom_cc",
		"custom_import_source",
		"custom_posiadane_produkty",
		"custom_produkt_procesu",
		"custom_status_zrodla",
		"custom_termin_spotkania",
		"mobile_no",
	]
	# VOLTEO (issue #102): dokładność geokodu dla jittera pinezki i wiersza
	# "Dokładność" w dymku. Bramkowane has_field tak samo jak custom_cc w
	# crm/permissions/org_hierarchy.py -- pole tworzy osobny skrypt ops
	# (crm-leady-geokodowanie.py) i kod forka ma działać także na
	# środowisku, gdzie ten skrypt jeszcze nie poszedł (get_list z
	# nieistniejącym polem rzuca "Unknown column").
	if frappe.get_meta("CRM Lead").has_field("custom_geo_dokladnosc"):
		fields.append("custom_geo_dokladnosc")

	piny = frappe.get_list(
		"CRM Lead",
		fields=fields,
		filters=filtry_tuples,
		limit_page_length=0,
	)
	# VOLTEO (ops#393): `_kategoria` pinu tylko dla rol z `moze_widziec`; inni dostaja
	# odpowiedz bez zmian. Kategorie liczone raz na zadanie (nie per pin).
	if moze_widziec(frappe.get_roles()):
		kategorie = _kategorie_leadow_teraz()[0]
		for pin in piny:
			ks = list(kategorie.get(pin.get("name")) or ())
			pin["_kategoria"] = ks[0] if ks else ""
			pin["_kategorie"] = ks
	return piny


@frappe.whitelist()
def przydziel_cc(
	cc: str,
	leady: str | list | None = None,
	filters: str | dict | None = None,
	ilosc: int | None = None,
) -> dict:
	"""Hurtowy przydział leadów do CC (`custom_cc`, issue #88): jawna lista nazw
	ALBO wszystkie leady pasujące do `filters`. Tylko `ROLE_PRZYDZIALU_CC`
	(`System Manager` / `Volteo Core Admin` / `Volteo Backend`), bramkowane
	`frappe.only_for` jako pierwsza instrukcja.

	`ilosc` (issue #104, opcjonalny, TYLKO ze ścieżką `filters`): ogranicza
	liczbę leadów PRZYDZIELONYCH jednym wywołaniem (ops#426: limit liczy
	przydzielone, nie pobrane, więc kolejne uruchomienie przydziela następną
	paczkę, a nie pomija te same już przydzielone). Rzutowana (`cint`) i
	przycinana do 1..`LIMIT_PRZYDZIAL_CC`; `None`/pominięte zachowuje stare
	zachowanie (limit = `LIMIT_PRZYDZIAL_CC`). Ignorowana ze ścieżką `leady`
	-- tam liczba jest już jawna, podana przez wołającego.

	Leady, które mają już USTAWIONY `custom_cc` (dowolny, nie tylko inny niż `cc`),
	są pomijane (nie nadpisujemy istniejącego przydziału po cichu, ani cudzego, ani
	tego samego CC) i zliczane w `pominieto`, drugie wywołanie z tymi samymi
	parametrami jest więc no-opem (wszystko trafia do `pominieto`), zgodnie z
	kryterium akceptacji issue #93. Zmiana przydziału na innego CC idzie przez
	`przekaz_handlowcowi`/ręczną edycję pola, nigdy przez ponowne `przydziel_cc`.

	Zapis idzie przez `frappe.db.set_value` (BEZ `doc.save`): w odróżnieniu od
	`lead_owner` (którego zmiana odpala `share_with_agent`/`assign_agent` w
	`CRMLead.validate()`), `custom_cc` nie ma żadnej logiki kontrolera do
	przeprowadzenia, stąd LIMIT_PRZYDZIAL_CC może być dużo wyższy niż ILOSC_MAX
	w `przydziel` powyżej.

	`leady`, po `frappe.parse_json`, musi być pojedynczym stringiem albo listą/
	krotką samych niepustych stringów, inaczej `frappe.throw` z czytelnym
	komunikatem zamiast niejasnego błędu dalej w funkcji. Nazwy spoza bazy (lead
	usunięty, literówka) są pomijane i zliczane osobno w `nieznane`, zamiast
	trafiać do `pominieto` (które oznacza konkretnie "już przydzielony") albo
	wywoływać `DoesNotExistError` przy zapisie śladu. Zwraca
	`{przydzielono, pominieto, nieznane, limit, pozostalo}`; `pozostalo` to
	liczba pasujących leadów BEZ CC, których nie przetworzono przez limit
	(0, gdy limit nic nie uciął i zawsze 0 dla ścieżki `leady`).

	Issue #129 (grupy filtrów ORAZ/ALBO): ścieżka `filters` przechodzi
	przez `rozwin_grupy` (ten sam helper co `get_data`/`mapa`), więc admin
	może przydzielić CC "wszystkim pasującym do reguły Remigiusza"
	dokładnie tym samym widokiem, którego używa lista/mapa -- zamiast
	osobno odrzucać grupy tutaj polskim komunikatem (druga opcja z brief
	issue #129), wybrano spójność: jeden helper, jedno miejsce prawdy o
	tym, jak grupy się rozwijają.

	Issue ops#173: PO `rozwin_grupy`, `filters` przechodzi też przez
	`_rozwin_filtry_tagow` (ten sam helper co `get_data`/`mapa`) -- bez
	tego filtr po `custom_posiadane_produkty`/`custom_produkt_procesu`
	(w tym kształt złożony "zawiera i nie zawiera", `["volteo_tagi",
	{"ma": [...], "nie_ma": [...]}]`) trafiałby do `frappe.get_list`
	niżej dosłownie -- niepoprawny operator dla `volteo_tagi`, i myląca
	dokładna równość dla skalara/"in"/"not in" na stringu złączonym "+"."""
	frappe.only_for(ROLE_PRZYDZIALU_CC, True)

	cc = (cc or "").strip()
	_waliduj_cc(cc)

	limit = None  # ścieżka `leady`: bez limitu
	leady = frappe.parse_json(leady) if leady else None
	filters = frappe.parse_json(filters) if filters else None

	if leady:
		if isinstance(leady, str):
			nazwy = [leady]
		elif isinstance(leady, (list, tuple)):
			nazwy = list(leady)
		else:
			frappe.throw(_("Parametr leady musi być listą nazw albo pojedynczą nazwą."))
		if not all(isinstance(n, str) and n.strip() for n in nazwy):
			frappe.throw(_("Lista leadów musi zawierać wyłącznie niepuste nazwy (stringi)."))
	elif filters:
		# ops#268: ten sam lancuch @me/@dzis/"Jest w dniu" co lista i mapa,
		# zeby "Przydziel CC" z filtrem daty bral te same leady co widok.
		filters = _podstaw_me(filters)
		filters = _podstaw_dzis(filters, "CRM Lead")
		filters = _normalizuj_zakres_dnia(filters, "CRM Lead")
		filters = rozwin_grupy("CRM Lead", filters)
		# Issue ops#173: rozwija ewentualny filtr po polach "produktow
		# leada" (custom_posiadane_produkty/custom_produkt_procesu) na
		# zwykly filtr "name in [...]"/"name not in [...]" -- ten sam
		# rozwijacz co `get_data`/`mapa` (crm.api.doc), zeby "Przydziel CC"
		# z filtrem tagow (w tym zlozonym "ma"/"nie_ma") brala DOKLADNIE
		# te leady, ktore pokazuje lista/mapa z tym samym filtrem, zamiast
		# dostac cala tabele (`rozpoznaj_filtry_tagu`/`_rozwin_filtry_tagow`
		# nie sa wolane tu wczesniej -- bez tego wywolania `filters[pole]`
		# szedlby do `frappe.get_list` ponizej dosłownie, jako rownosc na
		# stringu zlaczonym "+", gubiac wielotagowe leady). PO rozwin_grupy
		# (moze dolozyc/zmienic filtr po "name", patrz jej docstring),
		# PRZED _sprawdz_filtry.
		filters = _rozwin_filtry_tagow("CRM Lead", filters)
		_sprawdz_filtry("CRM Lead", filters)
		limit = LIMIT_PRZYDZIAL_CC
		if ilosc is not None:
			limit = cint(ilosc)
			if limit < 1:
				limit = 1
			elif limit > LIMIT_PRZYDZIAL_CC:
				limit = LIMIT_PRZYDZIAL_CC
		nazwy = frappe.get_list(
			"CRM Lead", filters=filters, pluck="name", limit_page_length=0
		)
	else:
		frappe.throw(_("Podaj listę leadów albo filtry."))

	if not nazwy:
		return {
			"przydzielono": 0,
			"pominieto": 0,
			"nieznane": 0,
			"limit": LIMIT_PRZYDZIAL_CC,
			"pozostalo": 0,
		}

	istniejace = frappe.get_all(
		"CRM Lead", filters={"name": ["in", nazwy], **filtry_bez_ukrytych()}, fields=["name", "custom_cc"]
	)
	obecny_cc_wg_nazwy = {row.name: row.custom_cc for row in istniejace}

	cc_full_name = frappe.db.get_value("User", cc, "full_name") or cc

	przydzielono = 0
	pominieto = 0
	nieznane = 0
	pozostalo = 0
	for indeks, nazwa in enumerate(nazwy):
		# ops#426: limit liczy PRZYDZIELONE leady. Po jego osiagnieciu reszta
		# (tylko te bez CC) idzie do `pozostalo`; pominieto/nieznane liczą to,
		# co petla faktycznie obejrzala.
		if limit is not None and przydzielono >= limit:
			pozostalo = sum(
				1 for n in nazwy[indeks:] if n in obecny_cc_wg_nazwy and not obecny_cc_wg_nazwy[n]
			)
			break
		# Nazwa spoza istniejace: lead o tej nazwie nie istnieje (usunięty, literówka,
		# albo filtry/lista podane przez wołającego wskazują na coś nieistniejącego).
		# db.set_value byłby cichym no-opem, a zapisz_slad rzuciłby DoesNotExistError
		# przy wstawianiu Comment z referencją na nieistniejący dokument, więc taką
		# nazwę pomijamy jawnie i liczymy osobno, zamiast dawać jej wpaść do
		# pominieto (co sugerowałoby "już przydzielony", a nie "nie istnieje").
		if nazwa not in obecny_cc_wg_nazwy:
			nieznane += 1
			continue
		obecny_cc = obecny_cc_wg_nazwy[nazwa]
		if obecny_cc:
			pominieto += 1
			continue
		frappe.db.set_value("CRM Lead", nazwa, "custom_cc", cc, update_modified=False)
		zapisz_slad(
			nazwa,
			tekst_sladu("cc_przydzial", cc_full_name=cc_full_name),
			doctype="CRM Lead",
		)
		przydzielono += 1

	return {
		"przydzielono": przydzielono,
		"pominieto": pominieto,
		"nieznane": nieznane,
		"limit": LIMIT_PRZYDZIAL_CC,
		"pozostalo": pozostalo,
	}


def _uprawnienia_przekazania(doc, komunikat: str) -> tuple[str, bool, bool]:
	"""Jedna bramka dla `przekaz_handlowcowi` i `odepnij_handlowca` (ops#427):
	Administrator / `BYPASS_ROLES`, albo CC ustawiony jako `custom_cc` na tym leadzie
	albo z flagą "Wszystkie leady". Inaczej `frappe.PermissionError`. Zwraca
	`(caller, czy_bypass, czy_wlasny_cc)`."""
	caller = frappe.session.user
	caller_roles = set(frappe.get_roles(caller))
	czy_bypass = caller == "Administrator" or bool(caller_roles & BYPASS_ROLES)
	czy_wlasny_cc = ROLA_CC in caller_roles and (doc.custom_cc == caller or cc_widzi_wszystkie_leady(caller))
	if not (czy_bypass or czy_wlasny_cc):
		frappe.throw(komunikat, frappe.PermissionError)
	return caller, czy_bypass, czy_wlasny_cc


@frappe.whitelist()
def przekaz_handlowcowi(lead: str, handlowiec: str) -> dict:
	"""Przekazuje POJEDYNCZY lead od CC do handlowca (`lead_owner`). Dozwolone dla
	Administratora / ról `BYPASS_ROLES`, albo dla CC (rola `Volteo Call Center`)
	ustawionego jako `custom_cc` na TYM leadzie albo z flagą "Wszystkie leady"
	(`cc_widzi_wszystkie_leady`, ops#425; wtedy na dowolnym leadzie), w przeciwnym
	razie `frappe.PermissionError`. `custom_cc` NIE jest zmieniane: CC zachowuje
	widoczność leada po przekazaniu (decyzja właściciela).

	Zapis idzie przez `doc.save(ignore_permissions=True)`, dokładnie jak w
	`przydziel`, żeby kontroler odpalił `share_with_agent`/`assign_agent` na rzecz
	handlowca (ToDo + DocShare) bez pisania nowej logiki uprawnień tutaj."""
	lead = (lead or "").strip()
	if not lead:
		frappe.throw(_("Lead jest wymagany."))
	if not frappe.db.exists("CRM Lead", lead) or lead_ukryty_dla(lead):
		frappe.throw(_("Lead {0} nie istnieje.").format(lead))

	doc = frappe.get_doc("CRM Lead", lead)

	caller, czy_bypass, _wlasny_cc = _uprawnienia_przekazania(
		doc, _("Nie masz uprawnień do przekazania tego leada handlowcowi.")
	)

	handlowiec = (handlowiec or "").strip()
	_waliduj_handlowca(handlowiec)

	doc.lead_owner = handlowiec
	doc.save(ignore_permissions=True)

	# ops#425: slad niesie nazwe wywolujacego (CC albo, od ops#457, backoffice/admina), nie custom_cc.
	_slad_przypisania(lead, caller, handlowiec, czy_bypass)

	return {"lead": lead, "handlowiec": handlowiec}


def _pelne_imie(user: str) -> str:
	return frappe.db.get_value("User", user, "full_name") or user


def _slad_przypisania(lead: str, autor: str, handlowiec: str, czy_bypass: bool) -> None:
	"""Slad w Aktywnosci: CC zostawia `cc_przekazanie` (maskowane przed handlowcem, ops#359),
	backoffice i admin `przypisanie_handlowca` ze swoim imieniem (ops#457)."""
	if czy_bypass:
		tekst = tekst_sladu(
			"przypisanie_handlowca",
			kto_full_name=_pelne_imie(autor),
			handlowiec_full_name=_pelne_imie(handlowiec),
		)
	else:
		tekst = tekst_sladu(
			"cc_przekazanie",
			cc_full_name=_pelne_imie(autor),
			handlowiec_full_name=_pelne_imie(handlowiec),
		)
	zapisz_slad(lead, tekst, doctype="CRM Lead")


@frappe.whitelist()
@rate_limit(limit=10, seconds=60)
def przekaz_handlowcowi_zbiorczo(leady: list, handlowiec: str) -> dict:
	"""Zbiorcze "Przypisz do" z listy leadow (ops#457): ustawia `lead_owner` zaznaczonych
	leadow na `handlowiec`. Tylko `ROLE_PRZYDZIALU_CC` (admin + backoffice). Zapis jak w
	`przekaz_handlowcowi` (`doc.save`, ToDo + DocShare, `custom_cc` bez zmian), ale bez SMS
	do handlowca (decyzja wlasciciela 2026-12-10). Lead ukryty dla wolajacego, nieistniejacy
	albo juz z tym handlowcem jest pomijany z powodem; kazdy lead ma wlasny savepoint.
	Wynik: `{przypisano: int, pominieto: [{lead, powod}]}`."""
	frappe.only_for(ROLE_PRZYDZIALU_CC, True)

	if isinstance(leady, str):
		leady = frappe.parse_json(leady)
	try:
		nazwy = normalizuj_partie(
			leady,
			pusta="Zaznacz co najmniej jeden lead.",
			za_duza="Jednorazowo można przypisać najwyżej {limit} leadów.",
		)
	except ValueError as e:
		frappe.throw(_(str(e)))
	handlowiec = (handlowiec or "").strip()
	_waliduj_handlowca(handlowiec)

	autor = frappe.session.user
	przypisano = 0
	pominieto: list[dict] = []
	bledy: list[tuple[str, str]] = []
	poprzednia_flaga_sms = frappe.flags.get("volteo_bez_sms_handlowca")
	frappe.flags.volteo_bez_sms_handlowca = True
	try:
		for i, lead in enumerate(nazwy):
			sp = f"przypisz_handlowca_{i}"
			frappe.db.savepoint(sp)
			try:
				if not frappe.db.exists("CRM Lead", lead) or lead_ukryty_dla(lead):
					pominieto.append({"lead": lead, "powod": _("Lead nie istnieje.")})
					continue
				doc = frappe.get_doc("CRM Lead", lead)
				if doc.lead_owner == handlowiec:
					pominieto.append({"lead": lead, "powod": _("Ten handlowiec jest już przypisany.")})
					continue
				doc.lead_owner = handlowiec
				doc.save(ignore_permissions=True)
				_slad_przypisania(lead, autor, handlowiec, czy_bypass=True)
				przypisano += 1
			except Exception as e:
				frappe.db.rollback(save_point=sp)
				bledy.append((lead, frappe.get_traceback()))
				pominieto.append({"lead": lead, "powod": _("Błąd zapisu: {0}").format(str(e)[:200])})
	finally:
		frappe.flags.volteo_bez_sms_handlowca = poprzednia_flaga_sms

	for lead, slad in bledy:
		frappe.log_error(slad, f"Zbiorcze przypisanie handlowca: {lead}")
	return {"przypisano": przypisano, "pominieto": pominieto}


@frappe.whitelist()
def odepnij_handlowca(lead: str) -> dict:
	"""Odpina handlowca od leada (`lead_owner` puste), ops#427. Uprawnienia jak w
	`przekaz_handlowcowi` (`_uprawnienia_przekazania`). `custom_cc` i status zostają.
	Zapis przez `doc.save(ignore_permissions=True)`: `CRMLead.on_update` zdejmuje
	poprzedniemu handlowcowi ToDo i DocShare (b82), więc traci widoczność leada;
	pusty `lead_owner` nikogo nie wpuszcza (warunek `lead_owner == user` jest fałszywy).
	Decyzja właściciela 2026-11-28: odpięcie nie wysyła SMS do handlowca, odpinający informuje sam."""
	lead = (lead or "").strip()
	if not lead:
		frappe.throw(_("Lead jest wymagany."))
	if not frappe.db.exists("CRM Lead", lead) or lead_ukryty_dla(lead):
		frappe.throw(_("Lead {0} nie istnieje.").format(lead))

	doc = frappe.get_doc("CRM Lead", lead)
	_uprawnienia_przekazania(doc, _("Nie masz uprawnień do odpięcia handlowca od tego leada."))

	stary = doc.lead_owner
	if not stary:
		frappe.throw(_("Ten lead nie ma przypisanego handlowca."))

	doc.lead_owner = None
	# decyzja właściciela 2026-11-28: odpięcie nie wysyła SMS do handlowca, odpinający informuje sam
	poprzednia_flaga_sms = frappe.flags.get("volteo_bez_sms_handlowca")
	frappe.flags.volteo_bez_sms_handlowca = True
	try:
		doc.save(ignore_permissions=True)
	finally:
		frappe.flags.volteo_bez_sms_handlowca = poprzednia_flaga_sms

	stary_full_name = frappe.db.get_value("User", stary, "full_name") or stary
	zapisz_slad(lead, tekst_sladu("cc_odpiecie", handlowiec_full_name=stary_full_name), doctype="CRM Lead")

	return {"lead": lead, "poprzedni_handlowiec": stary}


@frappe.whitelist()
def handlowcy() -> list[dict]:
	"""Lista aktywnych handlowców D2D (`user`, `full_name`) dla ról `Volteo Call
	Center` / `System Manager` / `Volteo Core Admin` / `Volteo Backend`, potrzebne,
	bo `widoczni_uzytkownicy` (`Link.vue` `userScope`, `crm.api.volteo_uzytkownicy`)
	dałby osobie CC spoza jej gałęzi hierarchii pustą listę, mimo że CC MUSI móc
	przekazać leada dowolnemu handlowcowi D2D, nie tylko podwładnym. Inne role
	dostają `frappe.PermissionError`."""
	role_wolajacego = set(frappe.get_roles(frappe.session.user))
	dopuszczone = {ROLA_CC, "System Manager", "Volteo Core Admin", "Volteo Backend"}
	if not (role_wolajacego & dopuszczone):
		frappe.throw(_("Brak uprawnień."), frappe.PermissionError)
	# _aktywni_d2d_reprezentanci() zwraca wiersze frappe.get_all z kluczami
	# "name"/"full_name" (nazwy pol doctype User), nie "user". Przemapowane tutaj
	# na "user", zgodnie z docstringiem powyzej i z tym samym ksztaltem, jaki
	# statystyki() buduje z tych samych wierszy kilka funkcji dalej.
	return [
		{"user": rep["name"], "full_name": rep["full_name"]}
		for rep in _aktywni_d2d_reprezentanci()
	]


def _aktywni_cc_reprezentanci() -> list[dict]:
	"""Userzy `enabled=1` z rolą `Volteo Call Center` i włączoną linią Leady
	(`custom_linia_leady`), posortowani po nazwisku. Lustro
	`_aktywni_d2d_reprezentanci` powyżej, dla drugiej strony przydziału
	(issue #88/#93/#95): `osoby_cc` niżej daje adminowi listę CC do wyboru w
	modalu masowego przydziału `PrzydzielCCModal.vue`, tak jak
	`_aktywni_d2d_reprezentanci` daje listę handlowców w `przydziel`/
	`handlowcy`. Filtr linii Leady bramkowany tak samo `has_field`: CC bez
	tej linii i tak jest odrzucany przez `_waliduj_cc` w `przydziel_cc`, więc
	powinien też znikać z listy wyboru, nie tylko z zapisu."""
	nazwy = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ROLA_CC},
		pluck="parent",
	)
	if not nazwy:
		return []
	filtry = {"name": ["in", nazwy], "enabled": 1}
	if frappe.get_meta("User").has_field("custom_linia_leady"):
		filtry["custom_linia_leady"] = 1
	return frappe.get_all(
		"User",
		filters=filtry,
		fields=["name", "full_name"],
		order_by="full_name asc",
	)


@frappe.whitelist()
def osoby_cc() -> list[dict]:
	"""Lista aktywnych osób CC (`user`, `full_name`), posortowana po nazwisku,
	dla selecta w modalu masowego przydziału `PrzydzielCCModal.vue` (issue #95).
	Tylko `ROLE_PRZYDZIALU_CC` (admin + `Volteo Backend`), tak jak `przydziel_cc`,
	który tej listy jest źródłem wyboru, w odróżnieniu od `handlowcy()` powyżej
	(dostępnej też dla samego CC, żeby mógł przekazać lead handlowcowi),
	wołający tu musi mieć uprawnienia do PRZYDZIELANIA leadów osobom CC, nie
	tylko do przekazania pojedynczego leada dalej."""
	frappe.only_for(ROLE_PRZYDZIALU_CC, True)
	# Ten sam ksztalt co handlowcy(): klucz "user", nie "name" (modal czyta cc.user).
	return [
		{"user": cc["name"], "full_name": cc["full_name"]}
		for cc in _aktywni_cc_reprezentanci()
	]


DOCTYPES_KOMENTARZE = ("CRM Lead", "CRM Deal", "Volteo Audyt", "Volteo Audyt CP")


@frappe.whitelist()
def komentarze(doctype: str, name: str) -> list[dict]:
	"""Komentarze dokumentu dla `KomentarzeLeadaModal.vue` (reuzywanego tez przez
	`LeadSzybkiPodglad.vue` i `LeadsListView.vue`, pseudokolumna "Komentarze") oraz
	dla `AudytTab.vue` i `AudytCPTab.vue` (watek komentarzy w zakladce Audyt na
	szansie, doctype `Volteo Audyt` / `Volteo Audyt CP`, name == nazwa szansy;
	issue #118).

	Od b57 `crm.api.volteo_filtry_guard` bramkuje kazdy core endpoint
	przyjmujacy `filters` przez `crm.api.doc._pola_dozwolone`, a
	`get_permitted_fields("Comment", ...)` zwraca dla ról `Volteo Call
	Center` i `Volteo D2D Sales` wylacznie siedem `default_fields`
	(`name`/`owner`/`creation`/`modified`/`modified_by`/`docstatus`/`idx`),
	bez `reference_doctype`/`reference_name`/`comment_type`. Modal wolal
	wprost `frappe.client.get_list` filtrujac po tych trzech polach, wiec
	strażnik odrzucal zapytanie z komunikatem "Brak uprawnień do
	filtrowania po polu reference_doctype", mimo ze sam komentarz zapisywal
	sie poprawnie (zapis idzie inna sciezka, `crm.api.comment.add_comment`,
	nieobjeta tym strażnikiem, i byl widoczny w Aktywnosci na karcie leada).

	Ta funkcja NIE wola strażnikowanego `frappe.client.get_list` -- czyta
	`Comment` przez `frappe.get_all` (ktore ignoruje uprawnienia), dopiero
	PO jawnym sprawdzeniu `frappe.has_permission` na dokumencie nadrzednym,
	dokladnie tak jak `crm.api.activities.get_lead_activities` juz robi dla
	Aktywnosci. Komentarze nie niosa zadnej tajemnicy kosztow/prowizji --
	widzi je kazdy, kto widzi dokument nadrzedny, wiec brak tu dodatkowego
	filtrowania tresci."""
	if doctype not in DOCTYPES_KOMENTARZE:
		frappe.throw(_("Nieobsługiwany typ dokumentu."))

	# `Volteo Audyt`/`Volteo Audyt CP` maja autoname `field:deal` i nie istnieja,
	# dopoki audyt nie zostanie utworzony -- `frappe.has_permission` na
	# nieistniejacym dokumencie rzuca `frappe.DoesNotExistError`, a nie
	# `PermissionError`, wiec bez tego sprawdzenia zakladka Audyt dostawalaby
	# blad zamiast pustego watku komentarzy dla kazdej szansy bez jeszcze
	# utworzonego audytu. Dawne `frappe.client.get_list` po prostu zwracalo
	# pusta liste w tym przypadku (filtr po nieistniejacym reference_name nie
	# rzuca wyjatku) -- ten fallback zachowuje to samo zachowanie i nie
	# ujawnia nic o istnieniu dokumentu ponad to, co juz wiadomo wywolujacemu.
	if not frappe.db.exists(doctype, name):
		return []

	if not frappe.has_permission(doctype, "read", name):
		frappe.throw(
			_("Brak uprawnień do odczytu tego dokumentu."), frappe.PermissionError
		)

	wiersze = frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": doctype,
			"reference_name": name,
			"comment_type": "Comment",
		},
		fields=["name", "owner", "comment_by", "comment_email", "content", "creation"],
		order_by="creation asc",
		limit_page_length=200,
	)

	# 2026-09-10 (owner decision): komentarz dodany przez CC (rola Volteo Call
	# Center) na leadzie musi ukrywać tożsamość autora przed handlowcem (rola
	# Volteo D2D Sales, bez ról admin/backoffice/CC) -- ten sam problem i to
	# samo rozwiązanie co crm.api.activities.get_lead_activities dla zakładki
	# Aktywność (ops#93 + fix 2026-09-10): tam maskowany jest tekst śladu I
	# owner wpisu, tu nie ma znacznika tekstowego do zdjęcia (to zwykły
	# komentarz), więc maskowane jest wyłącznie pole tożsamości autora.
	# Decyzja właściciela 2026-11-16 (ops#359): maskowanie działa TYLKO na
	# leadach (CRM Lead). W CRM Deal, Volteo Audyt i Volteo Audyt CP handlowiec
	# zawsze widzi prawdziwego autora, także gdy konto ma rolę Volteo Call Center
	# obok np. Volteo Backend.
	# frappe.get_roles("Administrator") returns EVERY role defined on the
	# site (Frappe's superuser quirk, documented in
	# crm.api.activities.get_lead_activities and
	# crm.permissions.org_hierarchy.czy_autor_ma_role_cc) -- without the
	# Administrator/BYPASS_ROLES exclusion below, Administrator would get
	# maskuj=True and see "Call center" instead of the real CC on every
	# comment (caught live by a headless probe on 2026-09-10 before this
	# guard was added).
	role_wolajacego = frappe.get_roles()
	maskuj = (
		frappe.session.user != "Administrator"
		and not (set(role_wolajacego) & BYPASS_ROLES)
		and ROLA_D2D in role_wolajacego
		and czy_dokument_maskuje_cc(doctype)
	)
	autorzy_role_cache: dict[str, bool] = {}
	autorzy_cc = {
		wiersz["owner"]
		for wiersz in wiersze
		if wiersz.get("owner") and czy_autor_ma_role_cc(wiersz["owner"], autorzy_role_cache)
	}
	# ops#364: licznik zmian tresci (ikona historii przy edytowanym wpisie).
	liczby_zmian = liczby_zmian_komentarzy([wiersz["name"] for wiersz in wiersze])
	return [
		{**maskuj_autora_cc(wiersz, autorzy_cc, maskuj), "liczba_zmian": liczby_zmian.get(wiersz["name"], 0)}
		for wiersz in wiersze
	]
