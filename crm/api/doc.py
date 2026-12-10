import json

import frappe
from frappe import _
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.desk.form.assign_to import set_status
from frappe.model import get_permitted_fields, no_value_fields
from frappe.model.delete_doc import get_dynamic_linked_docs, get_linked_docs
from frappe.model.document import get_controller
from frappe.utils import add_days, make_filter_tuple, nowdate
from pypika import Criterion

from crm.api.views import get_views
from crm.fcrm.doctype.crm_form_script.crm_form_script import get_form_script
from crm.utils import is_frappe_version
from crm.volteo_filtry_szybkie import (
	klucz_domyslnej_uzytkownika,
	parsuj_json_listy,
	scal_globalne,
	waliduj_liste,
	wybierz_kolejnosc,
)
from crm.volteo_grupowanie import (
	LIMIT_LEADOW,
	czy_ponad_limit,
	filtr_grupy,
	lista_pol,
	uloz_grupy,
	zlicz,
)
from crm.volteo_grupowanie import pole as pole_grupowania
from crm.volteo_grupy_filtrow import klucze_z_grup, waliduj_grupy, wydziel_grupy
from crm.volteo_kategorie import KATEGORIE, kategorie_leadow, moze_widziec
from crm.volteo_leady_telefon import normalizuj_filtr_telefonu
from crm.volteo_lista_szans import (
	POLA_TAGOW_LEAD,
	POLA_TAGOW_LEAD_DYNAMICZNE,
	POLA_WARTOSCI_LEAD,
	POLA_ZAWSZE_DOZWOLONE,
	WSZYSTKIE_POLA_TAGOW_LEAD,
	niedozwolone_klucze_filtrow,
	normalizuj_zakres_dnia,
	podstaw_dzis,
	podstaw_me,
	polacz_zbiory_nazw,
	rozloz_tokeny_dynamicznego_slownika,
	rozpoznaj_filtry_tagu,
	tokeny_bezpieczne,
	wzory_tagu,
)
from crm.volteo_pipeline import parsuj_podzadania, podsumowanie_szansy
from crm.volteo_usuwanie import AUTENTI_STATUSY_BLOKADY, OFERTA_STATUSY_BLOKADY
from crm.volteo_zadania_lista import (
	DOCTYPE_DW,
	DOCTYPE_ZADANIA,
	KLUCZ_DW,
	KLUCZ_KLIENTA,
	KLUCZ_ROLA_JA,
	KLUCZE_PSEUDO_FILTRA,
	LIMIT_POWIAZAN,
	LIMIT_ZADAN,
	filtr_dw,
	klient_zadania,
	nazwy_powiazan,
	polacz_filtr_name,
	role_z_filtra,
	tekst_filtra_klienta,
	uklad_paska_z_klientem,
)

# Bezpiecznik rozmiaru unii w `rozwin_grupy` (issue #129): patrz jej
# docstring. Chroni zapytanie `name in [...]` przed nieograniczonym
# kosztem, gdyby grupy filtrów dopasowały praktycznie całą tabelę.
LIMIT_UNIA_GRUP = 20000

# Pola standardowe, ktore SA typu Datetime w rdzeniu Frappe mimo ze nie maja
# wlasnego wpisu w `meta.fields` (`frappe.get_meta(doctype).get_field(...)`
# zwraca `None` dla nich): bezpiecznik dla `_podstaw_dzis` (issue #128),
# zeby filtr `{"modified": ["<=", "@dzis"]}` (obecny w FILTER_FIELDS_DEAL
# i FILTER_FIELDS_LEAD, `crm/volteo_lista_szans.py`) dostal ten sam
# caly-dzien-Datetime traktowanie co pole custom Datetime, zamiast cicho
# przejsc jako "nie-Datetime" i objac tylko polnoc dnia dzisiejszego.
_STANDARDOWE_POLA_DATETIME = frozenset({"creation", "modified"})

try:
	# Nazwy pol tabeli podrzednej ("parent", "parentfield", "parenttype"),
	# ktore `get_permitted_fields` dokleja SAM tylko wtedy, gdy dostanie
	# `parenttype` (patrz `_pola_dozwolone` nizej i ops#80 follow-up).
	# `crm.volteo_lista_szans.POLA_ZAWSZE_DOZWOLONE` juz zawiera te same
	# trzy nazwy jako literalny backstop (modul jest frappe-free) — ten
	# import dokleja je jeszcze raz wprost z frameworka, zeby przemianowanie
	# stalej w Frappe nie rozjechalo sie cicho z literalami.
	from frappe.model import child_table_fields as _CHILD_TABLE_FIELDS
except ImportError:  # pragma: no cover - tylko gdyby framework usunal stala
	_CHILD_TABLE_FIELDS = ()

COUNT_NAME = (
	{"COUNT": "name", "as": "total_count"}
	if is_frappe_version("16", above=True)
	else "count(name) as total_count"
)

COUNT_GRUPY = {"COUNT": "name", "as": "n"} if is_frappe_version("16", above=True) else "count(name) as n"

# Standardowe/opcjonalne pola, ktore musza zostac dozwolone do filtrowania
# niezaleznie od tego, co zwroci get_permitted_fields dla danego doctype'u —
# bezpiecznik na wypadek, gdyby framework kiedys ich stamtad nie zwrocil
# (patrz ops#79). get_permitted_fields juz je zwraca w normalnym przypadku
# (default_fields + optional_fields z frappe/model/__init__.py), ale ta
# lista jest tania do policzenia i nie zalezy od wersji frameworka. Zrodlo
# prawdy to `crm.volteo_lista_szans.POLA_ZAWSZE_DOZWOLONE` (frappe-free, wiec
# testowalne bez frameworka) — tutaj dokladamy jeszcze
# `frappe.model.child_table_fields` wprost, na wypadek gdyby framework kiedys
# przemianowal `parent`/`parentfield`/`parenttype` (ops#80 follow-up).
_POLA_ZAWSZE_DOZWOLONE = POLA_ZAWSZE_DOZWOLONE | frozenset(_CHILD_TABLE_FIELDS)

# Pseudo-pola listy (issue #117): NIE sa prawdziwymi DocFieldami (wiec
# get_permitted_fields ich nie zwroci), ale musza przezyc filtrowanie
# columns/rows w get_data ponizej. "_comment_count" dzieli klucz kolumny
# "Komentarze" z default_list_data() na CRM Lead (ops#94); "_klient" dzieli
# klucz kolumny "Klient" z default_list_data() na CRM Task (ops#357). Reszta
# pseudo-pol (name, _assign, _liked_by, _comments...) jest juz w
# _POLA_ZAWSZE_DOZWOLONE powyzej.
# ops#384: licznik pozycji podprocesu OZE doklejany do wierszy listy szans.
KLUCZ_PODZADAN = "_podzadania"
_POLA_LISTY_ZAWSZE_DOZWOLONE = _POLA_ZAWSZE_DOZWOLONE | frozenset({"_comment_count", KLUCZ_KLIENTA, KLUCZ_DW, KLUCZ_PODZADAN})


def _pola_dozwolone(doctype: str, parenttype: str | None = None) -> set[str]:
	"""Zbior nazw pol doctype'u dostepnych BIEZACEMU uzytkownikowi do odczytu.

	Pole permlevel > 0 bez uprawnienia read na tym poziomie jest wylaczone —
	to jest zbior, po ktorym wolno filtrowac/sortowac/grupowac (patrz modul
	`crm.volteo_lista_szans` i ops#79). Liczony raz na wywolanie whitelisted
	metody, nie w petli.

	`parenttype` (ops#80 follow-up): dla TABELI PODRZEDNEJ (child table)
	`get_permitted_fields` doklada `parent`/`parentfield`/`parenttype` oraz
	DocFieldy wiersza WYLACZNIE gdy dostanie `parenttype` (nazwe doctype'u
	rodzica) — bez niego zwraca tylko `default_fields` (7 pol: name, owner,
	creation, modified, modified_by, docstatus, idx), co bez tej poprawki
	odrzucalo kazdy filtr typu `{parenttype: "CRM Deal", parent: <deal>}`
	uzywany przez froncikowe odczyty tabel podrzednych (np.
	`ZestawTab.vue`'s `Volteo Zestaw Item`). Wywolujacy, ktorzy znaja
	rodzica (np. `crm.api.volteo_filtry_guard.get_list`, ktory dostaje
	argument `parent`), przekazuja go tutaj; wywolania bez znanego rodzica
	(np. `get_data` w tym module) dostaja fallback nizej.
	"""
	permitted = get_permitted_fields(
		doctype, parenttype=parenttype, user=frappe.session.user, permission_type="read"
	)
	dozwolone = set(permitted) | _POLA_ZAWSZE_DOZWOLONE

	# Fallback dla tabeli podrzednej BEZ podanego parenttype: `permitted`
	# powyzej jest wtedy prawie puste (patrz docstring), wiec bez tego
	# dokladamy WLASNE pola tego doctype'u na permlevel 0 — zeby nie
	# blokowac uzasadnionych filtrow po zwyklych polach wiersza (np.
	# `kategoria`). Pola permlevel > 0 zostaja zablokowane tak jak
	# dotychczas — nie sa tu dodawane.
	meta = frappe.get_meta(doctype)
	if meta.istable and not parenttype:
		dozwolone |= {field.fieldname for field in meta.fields if not field.get("permlevel")}

	return dozwolone


def _pola_istniejace_do_paska(meta) -> set[str]:
	"""Nazwy pol, z ktorych pasek szybkich filtrow faktycznie da sie
	zbudowac wpis (issue #219): prawdziwe DocFieldy `meta.fields` plus
	pseudo-pole "name" (obsluzone specjalnie nizej w `get_quick_filters`,
	nie jest DocFieldem).

	W odroznieniu od `_pola_dozwolone` (uprawnienia odczytu), to jest
	ISTNIENIE: pole permlevel 0 spoza tego zbioru (np. "owner", "_assign",
	czesci `_POLA_ZAWSZE_DOZWOLONE`/`POLA_ZAWSZE_DOZWOLONE`) przechodzi
	`_pola_dozwolone`, ale `get_quick_filters` i tak nie ma z czego zbudowac
	dla niego etykiety/fieldtype (nie jest zadeklarowane jako DocField tego
	doctype'u), dotychczasowy kod je wiec cicho pomijal przy odczycie
	(`next((f for f in meta.fields ...), None)` zwraca `None`). Ten zbior
	stosuje ten sam warunek WCZESNIEJ, w `wybierz_kolejnosc` (odczyt) i w
	`zapisz_filtry_szybkie_uzytkownika`/`update_quick_filters` (zapis), zeby
	taka proba zapisu skoncze sie komunikatem, a nie cichym pominieciem przy
	kolejnym odczycie.
	"""
	return {field.fieldname for field in meta.fields} | {"name"} | _pola_pseudo_paska(meta.name)


def _pola_pseudo_paska(doctype: str) -> frozenset[str]:
	"""Pseudo-pola (nie DocFieldy), ktore pasek szybkich filtrow danego doctype'u
	moze zawierac: `_klient` na liscie Zadan (ops#357). Zawsze dozwolone do
	ulozenia na pasku (nie maja permlevel), bo filtr jest rozwijany do
	`name in [...]` PRZED strazniczym `_sprawdz_filtry`, patrz
	`_rozwin_filtr_klienta`."""
	return frozenset({KLUCZ_KLIENTA}) if doctype == DOCTYPE_ZADANIA else frozenset()


def _pola_dozwolone_paska(doctype: str) -> set[str]:
	"""`_pola_dozwolone` plus pseudo-pola paska (`_pola_pseudo_paska`). Tylko
	dla ukladu paska szybkich filtrow: `_sprawdz_filtry` nadal uzywa gołego
	`_pola_dozwolone` i `_klient` NIE jest dla niego dozwolonym polem."""
	return _pola_dozwolone(doctype) | _pola_pseudo_paska(doctype)


def _odczytaj_globalny_uklad_paska(doctype: str, meta) -> list[str]:
	"""Aktualny globalny (dla wszystkich uzytkownikow bez wlasnego ukladu)
	uklad paska szybkich filtrow, jako lista nazw pol w kolejnosci
	prezentacji: z `CRM Global Settings` (type="Quick Filters"), a gdy taki
	dokument jeszcze nie istnieje, fallback do `in_standard_filter=1` na
	meta doctype'u (dotychczasowe zachowanie `get_quick_filters` sprzed
	issue #219, patrz ops#79).

	Nie filtruje po uprawnieniach/istnieniu, to robi wolajacy
	(`_pola_dozwolone`/`_pola_istniejace_do_paska`, zazwyczaj przez
	`crm.volteo_filtry_szybkie.wybierz_kolejnosc`).
	"""
	if global_settings := frappe.db.exists("CRM Global Settings", {"dt": doctype, "type": "Quick Filters"}):
		raw = frappe.db.get_value("CRM Global Settings", global_settings, "json")
		lista = json.loads(raw) or []
		return [pole for pole in lista if isinstance(pole, str)]

	return [field.fieldname for field in meta.fields if field.in_standard_filter]


# Role, ktore moga zapisac GLOBALNY (dla wszystkich) uklad paska szybkich
# filtrow (issue #219), patrz `update_quick_filters` nizej. Kazdy inny
# uzytkownik moze zapisac wylacznie WLASNY uklad, patrz
# `zapisz_filtry_szybkie_uzytkownika`. Osobny, wezszy zbior od
# `crm.permissions.org_hierarchy.BYPASS_ROLES` (ktory dodaje jeszcze Volteo
# Backend), zgodnie z konwencja tego pliku, zebranej w CLAUDE.md pod
# "delete_lockdown.py i kalkulator_guard.py... nie zbiegaj", role do zapisu
# domyslnego paska to wlasna, wezsza lista.
ROLE_GLOBALNEGO_PASKA_SZYBKICH_FILTROW = frozenset({"System Manager", "Volteo Core Admin", "Sales Manager"})


def _wymagaj_prawa_do_globalnego_paska() -> None:
	if frappe.session.user == "Administrator":
		return
	if set(frappe.get_roles(frappe.session.user)) & ROLE_GLOBALNEGO_PASKA_SZYBKICH_FILTROW:
		return
	frappe.throw(
		_("Brak uprawnień do zmiany domyślnego paska szybkich filtrów dla wszystkich."),
		frappe.PermissionError,
	)


def _podstaw_me(filters: dict) -> dict:
	"""Podstawia frappe.session.user za literal "@me" (takze wewnatrz "%@me%"
	w filtrach LIKE, uzywanych przez operator LIKE, i wewnatrz list
	operatorow "in"/"not in", issue #214) w wartosciach `filters`. Wyciagnieta
	z `get_data` (issue #100), zeby `crm.api.volteo_leady.mapa` mogla
	podstawiac "@me" identycznie jak SPA forka zamiast duplikowac te sama
	logike osobno dla mapy leadow.

	Cienki wrapper (issue #214): cala logika zamiany mieszka teraz we
	frappe-free `crm.volteo_lista_szans.podstaw_me` (testowalna bez `frappe`,
	patrz `crm.test_volteo_lista_szans`) -- ta funkcja tylko wstrzykuje
	`frappe.session.user` jako wartosc podstawiana."""
	return podstaw_me(filters, frappe.session.user)


def _czy_pole_datetime(meta, fieldname: str) -> bool:
	"""Sprawdza, czy `fieldname` jest typu Datetime na doctype'ie opisanym
	przez `meta` (`frappe.get_meta(doctype)`) -- wydzielone z `_podstaw_dzis`
	(issue #128), zeby `_normalizuj_zakres_dnia` nizej (issue ops#220) uzywala
	TEJ SAMEJ logiki sprawdzania typu pola, zamiast duplikowac ja jako druga
	zagniezdzona funkcje `czy_datetime`.

	`_STANDARDOWE_POLA_DATETIME` (modul, wyzej) to bezpiecznik dla pol
	standardowych bez wlasnego DocField (np. "modified"/"creation", ktore
	`FILTER_FIELDS_DEAL`/`FILTER_FIELDS_LEAD` udostepniaja jako filtrowalne,
	patrz `crm/volteo_lista_szans.py`) -- `meta.get_field` zwraca dla nich
	`None`, mimo ze SA Datetime w rdzeniu."""
	if fieldname in _STANDARDOWE_POLA_DATETIME:
		return True
	field = meta.get_field(fieldname)
	return bool(field) and field.fieldtype == "Datetime"


def _podstaw_dzis(filters: dict, doctype: str) -> dict:
	"""Podstawia literal "@dzis" za dzisiejsza date (issue #128, analogicznie
	do `_podstaw_me` powyzej dla "@me"). Cienki wrapper: liczy `dzis`
	(`frappe.utils.nowdate()`, data w strefie site), `jutro` (dzien pozniej,
	uzywany WYLACZNIE dla operatora "<=" na polu Datetime -- patrz docstring
	`crm.volteo_lista_szans.podstaw_dzis`) i funkcje `czy_datetime`
	(`_czy_pole_datetime` powyzej, z `meta` juz wstrzyknietym), po czym oddaje
	cala robote frappe-free rdzeniowi `podstaw_dzis`. Wywolywany w tym samym
	miejscu co `_podstaw_me`, w `get_data` ponizej i w
	`crm.api.volteo_leady.mapa`."""
	dzis = nowdate()
	jutro = add_days(dzis, 1)
	meta = frappe.get_meta(doctype)

	def czy_datetime(fieldname: str) -> bool:
		return _czy_pole_datetime(meta, fieldname)

	return podstaw_dzis(filters, dzis, jutro, czy_datetime)


def _normalizuj_zakres_dnia(filters: dict, doctype: str) -> dict:
	"""Nadaje operatorom "<="/">" na polach Datetime semantyke "caly dzien"
	(issue ops#220) -- cienki wrapper analogiczny do `_podstaw_dzis` powyzej:
	liczy `meta`/`czy_datetime` (`_czy_pole_datetime`, DOKLADNIE ta sama
	funkcja, zadnej drugiej kopii logiki) i oddaje robote frappe-free
	rdzeniowi `crm.volteo_lista_szans.normalizuj_zakres_dnia`.

	Wolac PO `_podstaw_dzis` (ktora podstawia literal "@dzis" za konkretna
	date -- ta funkcja juz nie rozumie "@dzis", tylko goly/polnocny
	znacznik daty, patrz docstring rdzenia). Wywolywana w tych samych
	miejscach co `_podstaw_dzis`: w `get_data` ponizej, w `rozwin_grupy`
	(dla warunkow WEWNATRZ grup "volteo_grupy") i w
	`crm.api.volteo_leady.mapa`."""
	meta = frappe.get_meta(doctype)

	def czy_datetime(fieldname: str) -> bool:
		return _czy_pole_datetime(meta, fieldname)

	return normalizuj_zakres_dnia(filters, czy_datetime)


def _sprawdz_filtry(doctype: str, filters, parenttype: str | None = None) -> None:
	"""Rzuca PermissionError, jesli `filters` odwoluje sie do pola spoza
	`_pola_dozwolone(doctype, parenttype)`. `filters` moze byc dict-em
	(typowy przypadek w `get_data`) albo pojedynczym polem opakowanym w
	`{pole: None}` — patrz wywolania dla `column_field`/`group_by_field` w
	`get_data`. `parenttype` patrz `_pola_dozwolone` — domyslnie `None`,
	istniejace wywolania w tym module (`get_data` i pochodne) go nie
	przekazuja i zostaja bez zmian. `doctype` jedzie dalej do
	`niedozwolone_klucze_filtrow` (ops#124) wylacznie po to, zeby wpisy
	listowe wskazujace INNY doctype w elemencie [0] (JOIN po tabeli
	podrzednej w widoku Report) byly zawsze odrzucane, patrz docstring tej
	funkcji w `crm.volteo_lista_szans`."""
	permitted = _pola_dozwolone(doctype, parenttype=parenttype)
	niedozwolone = niedozwolone_klucze_filtrow(filters, permitted, doctype=doctype)
	if niedozwolone:
		frappe.throw(
			_("Brak uprawnień do filtrowania po polu {0}").format(niedozwolone[0]),
			frappe.PermissionError,
		)


def rozwin_grupy(doctype: str, filters: dict) -> dict:
	"""Rozwija zarezerwowany klucz `volteo_grupy` (issue #129, grupy filtrów
	ORAZ/ALBO w oknie „Filtr" listy leadów) na zwykły filtr `name in
	[...]`, żeby `get_data`/`crm.api.volteo_leady.mapa`/`przydziel_cc`
	mogły dalej operować na płaskim słowniku filtrów bez świadomości grup.

	Wołać PO `_podstaw_me`/`_podstaw_dzis` i PO scaleniu `default_filters`
	do `filters` (tak jak w `get_data` niżej), PRZED `_sprawdz_filtry`:
	ten strażnik nie zna klucza `volteo_grupy` i odrzuciłby go jak każde
	inne nieznane pole (fail closed - patrz `crm.volteo_grupy_filtrow`,
	docstring `KLUCZ_GRUP`, celowo NIE zmieniony przez ten issue, żeby ta
	sama bramka nadal odrzucała klucz na endpointach rdzenia,
	`crm.api.volteo_filtry_guard`, gdzie grupy pozostają NIEDOZWOLONE).

	`crm.volteo_grupy_filtrow.wydziel_grupy` wydziela `(filtry_bez_grup,
	grupy)` z `filters` (frappe-free, testowalne osobno). Pusta lista grup
	(albo brak klucza) zwraca `filtry_bez_grup` bez zmian - "Pusta lista
	grup = brak wpływu" (kontrakt issue #129), stare widoki bez klucza
	przechodzą przez tę funkcję identycznie jak dotąd.

	Dla NIEPUSTEJ listy grup: `waliduj_grupy` (kształt - lista słowników,
	limity `MAX_GRUP`/`MAX_WARUNKOW_W_GRUPIE`, zakaz zagnieżdżenia) rzuca
	`ValueError` przy złym kształcie, złapane tu i przekazane do
	`frappe.throw` (domyślnie `frappe.ValidationError`). `klucze_z_grup`
	daje jeden łączny pre-check permlevel na kluczach ZE WSZYSTKICH grup
	naraz, PRZED wykonaniem jakiegokolwiek zapytania dla pojedynczej grupy
	- fail fast, bez efektów ubocznych zapytań do wcześniejszych grup,
	gdyby dopiero któraś PÓŹNIEJSZA grupa odwoływała się do niedozwolonego
	pola. Potem, dla KAŻDEJ grupy z osobna: `_sprawdz_filtry` (ten sam
	strażnik, tym razem na samej tej grupie) i `frappe.get_list(doctype,
	filters=grupa ORAZ filtry_bez_grup, pluck="name", limit_page_length=0)`
	- `filtry_bez_grup` (już zawiera scalone `default_filters`, patrz wyżej)
	jest doklejany do KAŻDEJ grupy, nie tylko do finalnego wyniku: to
	czysto wydajnościowe (np. `custom_cc="ja"` zawęża zapytanie KAŻDEJ
	grupy zamiast dociągać wszystkie pasujące wiersze WSZYSTKICH
	użytkowników i dopiero na końcu je odcinać) - algebraicznie unia
	wyników z tym zawężeniem w każdej grupie i bez niego (a potem
	odcięcie na końcu) daje IDENTYCZNY finalny zbiór `name`, bo
	`custom_cc=ja ORAZ (A LUB B)` == `(custom_cc=ja ORAZ A) LUB
	(custom_cc=ja ORAZ B)` (rozdzielność ORAZ względem LUB). Wartość
	pola współdzielonego między grupą a `filtry_bez_grup` (rzadki
	przypadek - czemu użytkownik miałby filtrować to samo pole i wspólnie,
	i w grupie - kontrakt tego nie precyzuje): grupa wygrywa jako
	bardziej szczegółowa (`{**filtry_bez_grup, **grupa}`).

	`frappe.get_list` (NIE `get_all`): permission query conditions
	(`crm/permissions/org_hierarchy.py` i pokrewne) działają automatycznie
	dla każdej grupy z osobna, tak samo jak dla głównego zapytania.

	Unia nazw ze wszystkich grup (zbiór, bez duplikatów) > `LIMIT_UNIA_GRUP`
	(20000) -> `frappe.throw` po polsku - bezpiecznik rozmiaru zapytania
	`name in [...]` w wyniku. Pusta unia (żadna grupa nic nie dopasowała)
	daje świadomie `name in [""]` (0 wyników), NIE brak filtra w ogóle -
	inaczej brak dopasowań w grupach cicho zamieniłby się w "pokaż
	wszystko", odwrotność zamierzonej semantyki ALBO.

	Zwraca NOWY dict (immutability): `filtry_bez_grup` z dodanym kluczem
	`"name"`. Jeśli `filtry_bez_grup` miało już własny filtr po `name`
	(rzadkie w praktyce - UI nie oferuje filtrowania po `name` w oknie
	„Filtr" grup), zostaje on NADPISANY przez unię grup - kontrakt issue
	#129 opisuje to wprost jako "dokładany", bez rozstrzygania takiego
	konfliktu, więc zachowanie jest zgodne z brzmieniem issue.

	Fix (issue #129, po scaleniu): `_podstaw_me`/`_podstaw_dzis` wołane w
	`get_data`/`mapa` PRZED tą funkcją podstawiają placeholdery WYŁĄCZNIE
	na najwyższym poziomie `filters` - nie schodzą w głąb listy pod
	`volteo_grupy`, więc "@me"/"@dzis" WEWNĄTRZ warunku grupy (np. widok
	"Do obdzwonienia", `{"custom_kolejny_kontakt": ["<=", "@dzis"]}` w
	grupie) docierały do `frappe.get_list` jako litera string: dla pola
	Date/Datetime rdzeń Frappe rzucał `ValidationError` z `getdate()`, dla
	"@me" po cichu nie dopasowywał żadnego wiersza. Dlatego każda grupa
	jest tutaj przepuszczana przez TE SAME dwie funkcje, PO walidacji
	kształtu (`waliduj_grupy` już zagwarantowała, że każda grupa jest
	słownikiem): `_podstaw_dzis(_podstaw_me(grupa), doctype)`. Grupa jest
	płaskim słownikiem identycznym w kształcie do `filters` najwyższego
	poziomu (zakaz zagnieżdżenia w `waliduj_grupy`), więc te same funkcje
	są tu bezpiecznie stosowane ponownie bez żadnej zmiany w nich samych.

	Fix (issue ops#220, tą samą drogą co #129 wyżej): `_normalizuj_zakres_dnia`
	wołana TUTAJ, PO `_podstaw_dzis`, na każdej grupie z osobna -- z tego
	samego powodu co #129: operator "<="/">" na polu Datetime WEWNĄTRZ
	warunku grupy (np. ten sam widok "Do obdzwonienia") inaczej nigdy nie
	dostałby semantyki "cały dzień", tylko na najwyższym poziomie `filters`.

	Fix (issue ops#173): przed `frappe.get_list` każdej grupy, `{**filtry_bez_grup,
	**grupa}` przechodzi jeszcze przez `_rozwin_filtry_tagow` (ten sam
	rozwijacz filtrów tagów co na najwyższym poziomie `filters` w
	`get_data`) - bez tego pole tagów wewnątrz grupy trafiało do
	`frappe.get_list` dosłownie (`{"custom_posiadane_produkty": "PV"}` jako
	dokładna równość na stringu złączonym "+"), gubiąc leady typu
	"PV+PC" i myląc "PV" z "PVME"."""
	filtry_bez_grup, grupy = wydziel_grupy(filters)
	if not grupy:
		return filtry_bez_grup

	try:
		waliduj_grupy(grupy)
	except ValueError as e:
		frappe.throw(str(e))

	grupy = [
		_normalizuj_zakres_dnia(_podstaw_dzis(_podstaw_me(grupa), doctype), doctype)
		for grupa in grupy
	]

	_sprawdz_filtry(doctype, dict.fromkeys(klucze_z_grup(grupy)))

	nazwy: set = set()
	for grupa in grupy:
		_sprawdz_filtry(doctype, grupa)
		# Issue ops#173: tagi produktow leada (`custom_posiadane_produkty`/
		# `custom_produkt_procesu`) WEWNATRZ grupy ALBO przechodza przez
		# TEN SAM rozwijacz co na najwyzszym poziomie `filters` --
		# `_rozwin_filtry_tagow` (zamiast pojechac do `frappe.get_list`
		# jako dosłowne LIKE/rownosc na stringu zlaczonym "+", ktore nie
		# rozroznia "PV" od "PVME"). Zamyka asymetrie sprzed tej zmiany,
		# gdzie tag na najwyzszym poziomie byl rozpoznawany poprawnie, a
		# w grupie -- nie.
		grupa_polaczona = _rozwin_filtry_tagow(doctype, {**filtry_bez_grup, **grupa})
		# ops#311: telefon w grupie normalizowany jak na najwyzszym poziomie.
		if doctype == "CRM Lead":
			grupa_polaczona = normalizuj_filtr_telefonu(grupa_polaczona)
		nazwy.update(
			frappe.get_list(doctype, filters=grupa_polaczona, pluck="name", limit_page_length=0)
		)

	if len(nazwy) > LIMIT_UNIA_GRUP:
		frappe.throw(
			_("Zbyt wiele wyników pasujących do grup filtrów (limit {0}).").format(LIMIT_UNIA_GRUP)
		)

	wynik = dict(filtry_bez_grup)
	wynik["name"] = ["in", sorted(nazwy) if nazwy else [""]]
	return wynik


def _nazwy_istniejacego_filtra_name(wartosc: object) -> tuple[str, set] | None:
	"""Rozpoznaje ksztalt istniejacego filtra po polu `name` (np. dolozony
	przez `rozwin_grupy` jako `["in", [...]]`) jako `(rodzaj, zbior_nazw)`,
	do przeciecia z ograniczeniami z filtrow tagow w `_rozwin_filtry_tagow`
	nizej. Rozpoznaje skalar (`"PRO/..."` -> `("in", {"PRO/..."})`),
	`["=", wartosc]`, `["in", [...]]` i `["not in", [...]]`. Kazdy inny
	ksztalt (`["like", ...]`, inny operator) zwraca `None` -- wywolujaca
	wtedy NIE probuje przecinac, zeby nie zgubic/nie nadpisac filtra po
	`name` o ksztalcie, ktorego nie da sie bezpiecznie zredukowac do
	skonczonego zbioru nazw (udokumentowane ograniczenie, patrz docstring
	`_rozwin_filtry_tagow`)."""
	if isinstance(wartosc, str):
		return ("in", {wartosc})
	if isinstance(wartosc, (list, tuple)) and len(wartosc) == 2:
		operator, argument = wartosc
		operator_l = operator.lower() if isinstance(operator, str) else operator
		if operator_l == "=" and isinstance(argument, str):
			return ("in", {argument})
		if operator_l == "in" and isinstance(argument, (list, tuple)):
			return ("in", set(argument))
		if operator_l == "not in" and isinstance(argument, (list, tuple)):
			return ("not in", set(argument))
	return None


def _rozwin_filtry_tagow(doctype: str, filters: dict) -> dict:
	"""Rozwija filtry po polach "produktow leada" (`POLA_TAGOW_LEAD`,
	`custom_posiadane_produkty`/`custom_produkt_procesu` na `CRM Lead`,
	issue ops#150) na zwykly filtr `name in [...]`/`name not in [...]`,
	tak jak `rozwin_grupy` robi to dla klucza `volteo_grupy` -- wolac PO
	`rozwin_grupy` i `_podstaw_dzis` (te dwie moga same dolozyc/zmienic
	filtr po `name`), PRZED `_sprawdz_filtry` (ktora i tak nie musi znac
	tych dwoch pol wprost, bo po tej funkcji nie ma juz po nich sladu w
	`filters` -- zastapione przez `name`, ktore jest zawsze dozwolone,
	patrz `POLA_ZAWSZE_DOZWOLONE`).

	Tylko `doctype == "CRM Lead"` -- POLA_TAGOW_LEAD to pola tego jednego
	doctype'u, no-op dla kazdego innego (m.in. `CRM Deal`, gdzie `get_data`
	tez woła te funkcje).

	Dla kazdego klucza z `filters`, ktory jest w `POLA_TAGOW_LEAD`:
	`rozpoznaj_filtry_tagu` normalizuje wartosc do LISTY par `(rodzaj,
	tokeny)` albo `None` (ksztalt spoza kontraktu in/not in/rownosc/skalar/
	zlozony "volteo_tagi", np. "like" -- ten filtr zostaje WTEDY bez zmian,
	nie usuwany). Rozpoznany klucz jest zawsze usuwany z wyniku (zastapiony
	przez `name` na koncu funkcji). Pusta lista tokenow (`["in", []]`) =
	ograniczenie z tego pola usuniete calkowicie (nie wplywa na `name`).

	Issue ops#173, filtr zlozony "zawiera i nie zawiera" JEDNYM warunkiem
	na jedno pole (`["volteo_tagi", {"ma": [...], "nie_ma": [...]}]`,
	scenariusz wlasciciela: ma PV, nie ma AUDYT ani ME): `rozpoznaj_filtry_tagu`
	zwraca dla niego DO DWOCH wpisow naraz, `("in", ma)` i `("not in",
	nie_ma)` -- petla ponizej je rozwija jak dwa niezalezne warunki tego
	samego pola, kazdy dokladajacy WLASNY zbior nazw do wspolnej puli
	(dokladnie ta sama mechanika co "kilka pol tagow naraz" opisana
	nizej, tylko w obrebie jednego pola zamiast dwoch).

	Dla NIEPUSTEJ listy tokenow: `wzory_tagu(pole, token)` dla kazdego
	tokenu daje 4 warunki dokladnego dopasowania (patrz jej docstring w
	`crm.volteo_lista_szans` -- usuwa hazard PV/PVME), splaszczone do
	jednej listy `or_filters`. `frappe.get_all` (NIE `get_list`): to
	zapytanie sluzy WYLACZNIE do wyliczenia zbioru nazw pasujacych do
	wzorca tagu, bez zadnego scopingu uprawnien -- wlasciwy odczyt
	dokumentow (nizej w `get_data`/`crm.api.volteo_leady.mapa`) i tak idzie
	przez `frappe.get_list` z filtrem `name in [...]` zbudowanym tutaj, ktory
	scoping `crm/permissions/org_hierarchy.py` zawezi normalnie -- rozszerzenie
	nazwy o leady spoza zasiegu wolajacego na tym etapie nie jest wyciekiem
	danych, bo zaden dokument nie jest tu jeszcze odczytywany, tylko jego
	nazwa (`name`, ktora i tak jest zawsze dozwolonym polem filtrowania).

	`kind == "in"` -> nazwy TRAFIAJA do zbioru DOZWOLONYCH (lead ma
	KTORYKOLWIEK z tokenow). `kind == "not in"` -> nazwy TRAFIAJA do
	zbioru WYKLUCZONYCH (lead nie ma ZADNEGO z tokenow) -- to unika
	drugiego zapytania z odwroconym warunkiem: "dozwolone minus wykluczone"
	daje dokladnie te sama semantyke.

	Kilka pol tagow filtrowanych naraz (`custom_posiadane_produkty` I
	`custom_produkt_procesu` w tym samym `filters`): kazde pole dokłada
	WŁASNY zbior do wspolnej puli -- DOZWOLONE to PRZECIECIE wszystkich
	zbiorow "in" (lead musi pasowac do KAZDEGO z filtrowanych pol), zbior
	WYKLUCZONYCH to SUMA wszystkich zbiorow "not in".

	Jesli `filters` mial juz wlasny filtr po `name` (np. dolozony przez
	`rozwin_grupy` z grup ALBO) o ksztalcie rozpoznanym przez
	`_nazwy_istniejacego_filtra_name` (skalar/"="/"in"/"not in"): dolaczany
	do tej samej puli -- "polaczyc przez przeciecie zbiorow" (brief
	ops#150). Ksztalt NIEROZPOZNANY (np. `["like", ...]`): udokumentowane,
	swiadome ograniczenie -- ten pre-existing filtr po `name` zostaje BEZ
	ZMIAN, tagi w tym samym wywolaniu (rzadki, praktycznie niespotykany
	przypadek dwoch niezaleznych filtrow po `name` naraz) nie sa wtedy w
	stanie go zawezic; nie jest to luka bezpieczenstwa (filtrowanie, nie
	uprawnienia), tylko rzadki naroznik UX zgloszony w raporcie koncowym
	agenta.

	Brak JAKIEGOKOLWIEK filtra tagow do zastosowania (np. wszystkie
	rozpoznane wpisy mialy puste listy tokenow, i nie bylo wczesniej
	filtra po `name`): `filters` wraca BEZ ZMIAN (klucz `name`, jesli
	istnial w nierozpoznanym ksztalcie, zostaje nietkniety).

	Zwraca NOWY dict (immutability, coding-style.md) -- `filters` nie jest
	mutowany."""
	if doctype != "CRM Lead":
		return filters

	# VOLTEO (issue #217): rozpoznanie "czy to pole tagow" idzie przez
	# WSZYSTKIE_POLA_TAGOW_LEAD (stale POLA_TAGOW_LEAD + dynamiczne
	# POLA_TAGOW_LEAD_DYNAMICZNE, np. custom_import_source) -- slownik
	# tokenow samych pol dynamicznych NIE jest tu potrzebny wcale, bo
	# `wzory_tagu` buduje wzorce z dowolnego tokenu bez sprawdzania go
	# wzgledem zadnego slownika (slownik sluzy wylacznie do zbudowania
	# opcji checkboxow w UI, patrz `_dolacz_tagi_lead` nizej).
	klucze_tagow = [pole for pole in filters if pole in WSZYSTKIE_POLA_TAGOW_LEAD]
	if not klucze_tagow:
		return filters

	wynik = dict(filters)
	zbiory_dozwolonych: list[set] = []
	zbiory_wykluczonych: list[set] = []

	for pole in klucze_tagow:
		rozpoznane = rozpoznaj_filtry_tagu(pole, filters[pole])
		if rozpoznane is None:
			# Ksztalt spoza kontraktu (np. "like") -- filtr tego pola
			# zostaje w wyniku BEZ ZMIAN, nie rozwijamy go na name.
			continue

		del wynik[pole]

		# Ksztalt zlozony "volteo_tagi" (issue ops#173) daje TU do dwoch
		# wpisow naraz ("ma" i "nie_ma" tego samego pola) -- kazdy
		# doklada WLASNY zbior nazw do wspolnej puli, dokladnie tak samo
		# jak dwa RÓZNE pola tagow filtrowane jednoczesnie ponizej.
		for kind, tokeny in rozpoznane:
			# VOLTEO (issue #217): token zawierajacy "+"/"%"/"_" jest
			# odrzucany PRZED zbudowaniem wzorcow LIKE -- patrz docstring
			# `crm.volteo_lista_szans.token_bezpieczny`. Dotyczy KAZDEGO
			# pola tagow (stalego i dynamicznego): nawet dla pola o
			# slowniku stalym wartosc filtra przychodzi z wejscia wywolania
			# bez wczesniejszej walidacji wzgledem tego slownika.
			tokeny = tokeny_bezpieczne(tokeny)
			if not tokeny:
				continue

			warunki = [warunek for token in tokeny for warunek in wzory_tagu(pole, token)]
			nazwy = set(
				frappe.get_all(doctype, pluck="name", or_filters=warunki, limit_page_length=0)
			)

			if kind == "not in":
				zbiory_wykluczonych.append(nazwy)
			else:
				zbiory_dozwolonych.append(nazwy)

	if "name" in wynik:
		istniejacy = _nazwy_istniejacego_filtra_name(wynik["name"])
		if istniejacy is not None:
			kind, zbior = istniejacy
			if kind == "not in":
				zbiory_wykluczonych.append(zbior)
			else:
				zbiory_dozwolonych.append(zbior)
		# Ksztalt nierozpoznany: `wynik["name"]` zostaje nietkniety (patrz
		# docstring wyzej) -- ponizszy blok nadpisuje `wynik["name"]`
		# TYLKO gdy jest przynajmniej jeden rozpoznany zbior do polaczenia.

	if zbiory_dozwolonych or zbiory_wykluczonych:
		polaczony = polacz_zbiory_nazw(zbiory_dozwolonych, zbiory_wykluczonych)
		if polaczony is not None:
			kind, nazwy_wynik = polaczony
			wynik["name"] = [kind, nazwy_wynik]
		else:
			# Wszystkie zbiory "not in" okazaly sie puste (zaden lead nie ma
			# zadnego z filtrowanych tokenow) -- brak faktycznego
			# ograniczenia, wiec nie zostawiamy po sobie sztucznego filtra.
			wynik.pop("name", None)

	return wynik


def _rozwin_filtr_klienta(doctype: str, filters: dict) -> dict:
	"""Rozwija filtr `_klient` listy Zadan (ops#357, pole "Klient" paska
	szybkich filtrow) na zwykly filtr `name in [...]`, tak jak
	`_rozwin_filtry_tagow` robi to dla tagow leada. Wolac PRZED
	`_sprawdz_filtry` (po tej funkcji `_klient` nie ma juz sladu w
	`filters`, wiec straznik nie musi go znac i dla zadnego innego klucza ani
	doctype'u nie jest oslabiany).

	Tylko `doctype == "CRM Task"` i tylko gdy `_klient` jest w `filters`;
	inaczej zwraca `filters` bez zmian. Klucz jest zawsze usuwany; gdy tekst
	jest pusty albo w nieobslugiwanym ksztalcie (`tekst_filtra_klienta` daje
	None), filtr po prostu znika. Inaczej: szanse (`CRM Deal`) i leady
	(`CRM Lead`) z `lead_name like %tekst%` (limit `LIMIT_POWIAZAN` kazdy), potem
	zadania powiazane z tymi rodzicami (limit `LIMIT_ZADAN`), wynik trafia do
	`filters["name"] = ["in", nazwy]`. Brak dopasowan = `[""]`, ta sama
	wartownicza lista co w `polacz_zbiory_nazw` (pusty `in` pasowalby do
	wszystkiego). Nazwy zadan zostaja liczbami, tak jak je zwraca `get_all`.

	Istniejacy filtr po `name` (skalar, "=", "in", "not in", rozpoznawany przez
	`_nazwy_istniejacego_filtra_name`) jest przecinany/odejmowany
	(`zawez_nazwy_zadan`); inny ksztalt (np. "like") nie da sie bezpiecznie
	polaczyc, wiec zamiast po cichu zgubic warunek rzucamy czytelny blad.

	`frappe.get_all` (bez uprawnien) jest tu bezpieczne z tego samego powodu co
	w `_rozwin_filtry_tagow`: te zapytania tylko wyliczaja zbior NAZW pasujacych
	do tekstu; wlasciwy odczyt zadan nadal idzie przez `frappe.get_list` z
	uprawnieniami uzytkownika (`crm/permissions/child_visibility.py`), wiec
	rozwiniecie moze wylacznie ZAWEZIC to, co uzytkownik i tak widzi.

	Zwraca NOWY dict, `filters` nie jest mutowany."""
	if doctype != DOCTYPE_ZADANIA or not any(k in filters for k in KLUCZE_PSEUDO_FILTRA):
		return filters

	wynik = dict(filters)
	tekst = tekst_filtra_klienta(wynik.pop(KLUCZ_KLIENTA, None))
	if tekst is not None:
		_zastosuj_nazwy_zadan(wynik, "in", _nazwy_zadan_klienta(tekst), "po kliencie")

	# ops#411: "Do wiadomosci" (`_dw`) i suma rol (`_rola_ja`). Oba klucze znikaja
	# z wyniku (pseudo-pole nigdy nie trafia do SQL), zastepuje je `name in/not in`.
	dw = filtr_dw(wynik.pop(KLUCZ_DW, None))
	if dw is not None:
		rodzaj, uzytkownicy = dw
		_zastosuj_nazwy_zadan(wynik, rodzaj, _nazwy_zadan_dw(uzytkownicy), "po „Do wiadomości”")
	role = role_z_filtra(wynik.pop(KLUCZ_ROLA_JA, None))
	if role:
		# Zawsze biezacy uzytkownik sesji, nigdy wartosc od klienta (ta niesie
		# tylko wlaczone role, ops#443): unia "assigned_to = ja", "jestem w Do
		# wiadomosci" i "owner = ja" to warunek ALBO, ktorego AND-owane filtry
		# nie wyraza, wiec serwer wylicza zbior nazw.
		ja = frappe.session.user
		nazwy: list = []
		for rola, pole in (("moje", "assigned_to"), ("utworzone", "owner")):
			if rola in role:
				nazwy += frappe.get_all(
					DOCTYPE_ZADANIA, filters={pole: ja}, pluck="name", limit_page_length=LIMIT_ZADAN
				)
		if "dw" in role:
			nazwy += _nazwy_zadan_dw([ja])
		_zastosuj_nazwy_zadan(wynik, "in", nazwy, "„Moje”")
	return wynik


def _nazwy_zadan_klienta(tekst: str) -> list:
	"""Nazwy zadan powiazanych z szansami i leadami, ktorych `lead_name` zawiera `tekst`."""
	wzorzec = f"%{tekst}%"
	nazwy_zadan: list = []
	for doctype_rodzica in ("CRM Deal", "CRM Lead"):
		rodzice = frappe.get_all(
			doctype_rodzica,
			filters={"lead_name": ["like", wzorzec]},
			pluck="name",
			limit_page_length=LIMIT_POWIAZAN,
		)
		if not rodzice:
			continue
		nazwy_zadan += frappe.get_all(
			DOCTYPE_ZADANIA,
			filters={"reference_doctype": doctype_rodzica, "reference_docname": ["in", rodzice]},
			pluck="name",
			limit_page_length=LIMIT_ZADAN,
		)
	return nazwy_zadan


def _nazwy_zadan_dw(uzytkownicy: list[str]) -> list:
	"""Nazwy zadan, w ktorych ktorykolwiek z `uzytkownicy` jest "Do wiadomosci" (ops#411).
	`get_all` bez uprawnien: tylko wylicza zbior nazw, odczyt wierszy idzie nadal przez
	`get_list` z uprawnieniami, wiec rozwiniecie moze wylacznie ZAWEZIC widok. Tabela
	moze jeszcze nie istniec (obraz przed `bench migrate`): wtedy pusty zbior."""
	if not frappe.db.table_exists(DOCTYPE_DW):
		return []
	return list(
		dict.fromkeys(
			frappe.get_all(
				DOCTYPE_DW,
				filters={"parenttype": DOCTYPE_ZADANIA, "user": ["in", uzytkownicy]},
				pluck="parent",
				limit_page_length=LIMIT_ZADAN,
			)
		)
	)


def _zastosuj_nazwy_zadan(wynik: dict, rodzaj: str, nazwy: list, opis: str) -> None:
	"""Dokleja `name in/not in nazwy` do `wynik` (mutuje ten lokalny dict), przecinajac z
	istniejacym filtrem po `name` (`polacz_filtr_name`). Pusty wynik `in` to `[""]` (pusty
	`in` pasowalby do wszystkiego). Nieobslugiwany ksztalt istniejacego filtra po `name`
	(np. "like") rzuca czytelny blad zamiast po cichu zgubic warunek."""
	istniejacy = None
	if "name" in wynik:
		istniejacy = _nazwy_istniejacego_filtra_name(wynik["name"])
		if istniejacy is None:
			frappe.throw(_("Filtra {0} nie można połączyć z innym filtrem po nazwie zadania.").format(opis))
	rodzaj_wyniku, zbior = polacz_filtr_name(istniejacy, rodzaj, nazwy)
	wynik["name"] = [rodzaj_wyniku, zbior or [""]]


# ops#393: kategoria handlowca na liscie leadow. Klucz filtra (pseudo-pole, nie DocField)
# i klucz kolumny "Handlowiec terenu" doklejanej do odpowiedzi tylko uprawnionym rolom.
KLUCZ_KATEGORII = "volteo_kategoria"
KLUCZ_HANDLOWCA_TERENU = "_handlowiec_terenu"


def _kategorie_leadow_teraz() -> tuple[dict, dict]:
	"""`({lead: {kategoria: handlowiec}}, {user: pelna nazwa})` dla nieskonwertowanych leadow.

	Jedno `get_all` plus jedno `wczytaj_tereny()` na zadanie (nie per wiersz). `get_all` bez
	uprawnien jest tu bezpieczne: to tylko mapa nazw na kategorie, a wiersze listy i tak
	czyta `get_list`; wolac wylacznie po `moze_widziec`. Import lokalny, bo
	`kategorie_handlowcow` importuje `volteo_leady`, ktore importuje ten modul."""
	from crm.api.kategorie_handlowcow import wczytaj_tereny

	tereny = wczytaj_tereny()
	leady = frappe.get_all(
		"CRM Lead",
		filters={"converted": 0},
		fields=["name", "custom_lat", "custom_lng", "custom_kampania_fb", "lead_owner"],
		limit_page_length=0,
	)
	return kategorie_leadow(leady, tereny), {t.handlowiec: t.nazwa_handlowca for t in tereny}


def _wybrane_kategorie(wartosc) -> list[str]:
	"""Wartosc filtra `volteo_kategoria` (tekst, `['=', x]`, `['in', lista]` albo sama lista)
	na liste kategorii w kolejnosci `KATEGORIE`. Nieznana kategoria rzuca blad."""
	if isinstance(wartosc, (list, tuple)) and len(wartosc) == 2 and wartosc[0] in ("=", "in"):
		wartosc = wartosc[1]
	wybrane = list(wartosc) if isinstance(wartosc, (list, tuple, set)) else [wartosc]
	if any(k not in KATEGORIE for k in wybrane):
		frappe.throw(_("Nieznana kategoria handlowca."))
	return [k for k in KATEGORIE if k in wybrane]


def _rozwin_filtr_kategorii(filters: dict, kategorie: tuple[dict, dict] | None) -> dict:
	"""Rozwija filtr `volteo_kategoria` (CRM Lead) na `name in [...]`: lead pasuje, gdy
	nalezy do ktorejkolwiek z wybranych kategorii (ops#406/#407); wolac PRZED
	`_sprawdz_filtry`. Klucz jest zawsze usuwany. `kategorie` None (uzytkownik bez roli
	z `moze_widziec`) oznacza ciche pominiecie filtra. Pusta lista daje `[""]`, nie
	wszystkie wiersze. Istniejacy filtr po `name` jest przecinany; nierozpoznany
	ksztalt rzuca blad zamiast po cichu zgubic warunek. Zwraca nowy dict."""
	if KLUCZ_KATEGORII not in filters:
		return filters
	wynik = dict(filters)
	wartosc = wynik.pop(KLUCZ_KATEGORII)
	if kategorie is None:
		return wynik
	wybrane = set(_wybrane_kategorie(wartosc))
	nazwy = {n for n, ks in kategorie[0].items() if wybrane & ks.keys()}
	if "name" in wynik:
		istniejacy = _nazwy_istniejacego_filtra_name(wynik["name"])
		if istniejacy is None:
			frappe.throw(_("Filtra kategorii nie można połączyć z innym filtrem po nazwie leada."))
		rodzaj, zbior = istniejacy
		nazwy = nazwy & zbior if rodzaj == "in" else nazwy - zbior
	wynik["name"] = ["in", sorted(nazwy) or [""]]
	return wynik


def _dolacz_kategorie_leadow(
	data: list, kategorie: tuple[dict, dict], wybrane: list[str] | None = None
) -> None:
	"""Dopisuje `_kategoria` (kategoria glowna) i `_handlowiec_terenu` do wierszy listy
	leadow. Przy aktywnym filtrze (`wybrane`) handlowiec terenu to najlepszy z wybranych
	kategorii, bez filtra najlepszy ogolnie. Kolumna "Handlowiec terenu" jest zwykla kolumna
	widoku (ops#453: uzytkownik ja usuwa i przesuwa, jest w `default_list_data`); jej klucz
	przezywa `_odfiltruj_niedozwolone_*` tylko dla rol z `moze_widziec`."""
	mapa, nazwy = kategorie
	for d in data:
		ks = mapa.get(d.get("name")) or {}
		d["_kategoria"] = next(iter(ks), "")
		pasujace = [k for k in (wybrane or ks) if k in ks]
		d[KLUCZ_HANDLOWCA_TERENU] = nazwy.get(ks[pasujace[0]], "") if pasujace else ""


def _pola_listy_dozwolone(doctype: str) -> set[str]:
	"""Klucze kolumn i wierszy listy dostepne biezacemu uzytkownikowi: pola z odczytem
	permlevel, pseudo-pola listy oraz (ops#453) `_handlowiec_terenu` na CRM Lead dla rol
	z `moze_widziec`. Jeden zbior dla `get_data` i `pola_dozwolone` (okno "Kolumny")."""
	dozwolone = _pola_dozwolone(doctype) | _POLA_LISTY_ZAWSZE_DOZWOLONE
	if doctype == "CRM Lead" and moze_widziec(frappe.get_roles()):
		dozwolone = dozwolone | {KLUCZ_HANDLOWCA_TERENU}
	return dozwolone


def _odfiltruj_niedozwolone_klucze(doctype: str, klucze: list) -> list:
	"""Zwraca `klucze` (nazwy pol z `rows`/`kanban_fields` w `get_data`) bez
	tych, do ktorych biezacy uzytkownik nie ma odczytu na poziomie permlevel
	(issue #117), pseudo-pola listy (`_POLA_LISTY_ZAWSZE_DOZWOLONE`) zawsze
	przezywaja. Kolejnosc zachowana."""
	dozwolone = _pola_listy_dozwolone(doctype)
	return [klucz for klucz in klucze if klucz in dozwolone]


def _odfiltruj_niedozwolone_kolumny(doctype: str, columns: list) -> list:
	"""Jak `_odfiltruj_niedozwolone_klucze`, ale dla `columns` w `get_data`
	(lista dictow z kluczem "key"), zeby handlowiec dostal calkowity brak
	naglowka kolumny pola permlevel > 0 (np. "Przypisany CC" na CRM Lead),
	nie tylko pusta wartosc w komorkach (issue #117)."""
	dozwolone = _pola_listy_dozwolone(doctype)
	return [column for column in columns if column.get("key") in dozwolone]


@frappe.whitelist()
def sort_options(doctype: str):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	fields = frappe.get_meta(doctype).fields
	fields = [field for field in fields if field.fieldtype not in no_value_fields]
	fields = [
		{
			"label": _(field.label),
			"value": field.fieldname,
			"fieldname": field.fieldname,
		}
		for field in fields
		if field.label and field.fieldname
	]

	standard_fields = [
		{"label": "Name", "fieldname": "name"},
		{"label": "Created On", "fieldname": "creation"},
		{"label": "Last Modified", "fieldname": "modified"},
		{"label": "Modified By", "fieldname": "modified_by"},
		{"label": "Owner", "fieldname": "owner"},
	]

	for field in standard_fields:
		field["label"] = _(field["label"])
		field["value"] = field["fieldname"]
		fields.append(field)

	# Nie oferuj sortowania po polu, po ktorym i tak nie wolno filtrowac
	# (permlevel > 0 bez uprawnienia read) — patrz ops#79.
	permitted = _pola_dozwolone(doctype)

	# Allowlista sortowania (np. CRM Deal, ops#81) — jesli kontroler ja
	# udostepnia, zwracamy WYLACZNIE te pola, w podanej kolejnosci, z
	# etykietami nadpisanymi tam, gdzie krotka je podaje. Pola nieobecne w
	# meta/liscie standardowej (np. `custom_etap_nr` przed skryptem ops z
	# issue 3) albo niedozwolone permlevelem sa po cichu pomijane.
	controller = get_controller(doctype)
	if hasattr(controller, "volteo_sort_fields"):
		by_fieldname = {field["fieldname"]: field for field in fields}
		allowlisted = []
		for fieldname, etykieta in controller.volteo_sort_fields():
			if fieldname not in by_fieldname or fieldname not in permitted:
				continue
			label = _(etykieta) if etykieta is not None else by_fieldname[fieldname]["label"]
			allowlisted.append({"label": label, "value": fieldname, "fieldname": fieldname})
		return allowlisted

	fields = [field for field in fields if field["fieldname"] in permitted]

	return fields


def _slownik_dynamicznego_pola_tagow(doctype: str, fieldname: str) -> tuple[str, ...]:
	"""Wylicza slownik tokenow dla JEDNEGO pola tagow o slowniku DYNAMICZNYM
	(`POLA_TAGOW_LEAD_DYNAMICZNE`, issue #217, np. `custom_import_source`):
	DISTINCT wartosci kolumny `fieldname` na `doctype` (NULL/pusty string
	pominiete przez filtr `["is", "set"]`), rozbite na pojedyncze tokeny
	przez frappe-free `crm.volteo_lista_szans.rozloz_tokeny_dynamicznego_
	slownika` -- ten modul dostarcza jej surowe wartosci z bazy, ona sama o
	bazie nic nie wie (patrz docstring modulu `crm.volteo_lista_szans`).

	`frappe.get_all` (NIE `get_list`), celowo, tak samo jak w
	`_rozwin_filtry_tagow` nizej: ten odczyt sluzy WYLACZNIE do zbudowania
	slownika OPCJI widocznych w UI filtra (checkboxy), nie do odczytu samych
	dokumentow, wiec normalny scoping uprawnien (`crm/permissions/
	org_hierarchy.py`, ktory zawezalby DISTINCT do leadow widocznych
	wolajacemu) jest tu swiadomie pominiety. Zrodlo importu nie jest polem
	tajnym (sama nazwa tokenu "ARG"/"SD"/"CC" nie jest danymi wrazliwymi,
	w odroznieniu od tresci dokumentu), a slownik MA byc identyczny dla
	kazdego uzytkownika -- inaczej handlowiec widzacy tylko wlasna galaz
	hierarchii dostalby wezszy, niespojny slownik filtra niz administrator,
	co dla samego katalogu mozliwych wartosci (nie danych) nie ma uzasadnienia.

	Zwraca krotke (moze byc pusta, gdy w bazie nie ma jeszcze ani jednej
	niepustej wartosci -- `_dolacz_tagi_lead` wtedy nie dokleja flagi tagow,
	tak samo jak dla kazdego innego falszywego slownika)."""
	surowe = frappe.get_all(
		doctype,
		pluck=fieldname,
		distinct=True,
		filters={fieldname: ["is", "set"]},
	)
	return tuple(rozloz_tokeny_dynamicznego_slownika(surowe))


def _dolacz_tagi_lead(doctype: str, field: dict) -> dict:
	"""Dla pol z `POLA_TAGOW_LEAD` (slownik staly, issue ops#150) i
	`POLA_TAGOW_LEAD_DYNAMICZNE` (slownik wyliczony z bazy, issue #217) na
	`CRM Lead` doklada do slownika pola `"options"` (slownik tokenow tego
	pola, zlaczony `"\\n"`, dokladnie tak jak Frappe przechowuje opcje pola
	Select) i `"volteo_tagi": 1`, po ktorym front
	(`frontend/src/utils/tagiProduktow.js::czyPoleTagow`) rozpoznaje pole
	tagow bez duplikowania slownika w JS -- `field.fieldtype` zostaje
	`"Data"` bez zmian (te pola SA Data, model A+ z briefu ops#150 celowo
	nie zmienia schematu), wiec galezie kodu zalezne wprost od
	`fieldtype == "Select"` (np. w tej samej funkcji nizej, albo
	`get_quick_filters`) same z siebie NIE obejma tych pol -- front
	dostaje osobna galaz zaleznosc od flagi `volteo_tagi` (patrz
	`Filter.vue`/`filtrWielokrotny.js`/`QuickFilterField.vue`).

	Ta flaga (`field.volteo_tagi`) rzadzi WYLACZNIE filtrowaniem (popover
	"Filtr" i pasek szybkich filtrow, jedyni konsumenci wynikow
	`get_filterable_fields`/`get_quick_filters`) -- NIE wyswietlaniem ani
	edycja. Kolumna listy leadow (`crm/fcrm/doctype/crm_lead/crm_lead.py`)
	i chipy w kolumnie (`LeadsListView.vue`/`Leads.vue`) sa kluczowane
	doslownie po `column.key`/`row === 'custom_posiadane_produkty'` itd.,
	a panel boczny (`SidePanelLayout.vue`) idzie przez fallback
	`NAZWY_POL_TAGOW` w `tagiProduktow.js` (osobna, czysto frontowa lista
	dwoch nazw pol -- `custom_import_source` tam CELOWO nie jest, patrz
	brief issue #217 pkt 3) -- zaden z tych trzech konsumentow displayu nie
	czyta `field.volteo_tagi` wcale, wiec dolozenie tej flagi tutaj dla
	`custom_import_source` zmienia WYLACZNIE zachowanie filtrow, zgodnie z
	twardym warunkiem briefu.

	Uzywana zarowno w `get_filterable_fields` nizej (gdzie wpisy w
	`fields` sa juz plain dictami, bo `meta = frappe.get_meta(doctype).
	as_dict()`), jak i w `get_quick_filters` (gdzie wpisy MOGA byc
	prawdziwymi obiektami `DocField`, `meta = frappe.get_meta(doctype,
	cached)` bez `.as_dict()`) -- `field.as_dict()` (gdy dostepne) najpierw
	sprowadza wpis do plain dicta, zeby `**field` nizej dzialalo
	bezpiecznie w obu przypadkach.

	Zwraca `field` BEZ ZMIAN dla kazdego innego doctype'u/pola, i dla pole
	ze slownikiem dynamicznym, ktory akurat wyszedl pusty (zero niepustych
	wartosci w bazie -- nie ma czego oferowac w checkboxach)
	(immutability: gdy faktycznie doklada atrybuty, zwraca NOWY dict, nie
	mutuje `field`)."""
	if doctype != "CRM Lead":
		return field

	fieldname = field.get("fieldname")
	slownik = POLA_TAGOW_LEAD.get(fieldname)
	if slownik is None and fieldname in POLA_TAGOW_LEAD_DYNAMICZNE:
		slownik = _slownik_dynamicznego_pola_tagow(doctype, fieldname)
	if not slownik:
		return field

	if hasattr(field, "as_dict"):
		field = field.as_dict()

	return {**field, "options": "\n".join(slownik), "volteo_tagi": 1}


def _dolacz_wartosci_serwera_lead(doctype: str, field: dict) -> dict:
	"""Dla pol z `POLA_WARTOSCI_LEAD` (issue #218, np. `custom_powiat` na
	`CRM Lead`) dokladla do slownika pola `"volteo_wartosci"`
	(`{url, zalezy_od, parametr}`, kopia konfiguracji z
	`crm.volteo_lista_szans.POLA_WARTOSCI_LEAD`), po ktorej front
	(`QuickFilterCheckList.vue`, przez `QuickFilterField.vue`/`Filter.vue`)
	rozpoznaje pole jako liste wartosci pobieranych Z SERWERA, zawezana do
	aktualnego zaznaczenia pola `zalezy_od` -- analogicznie do
	`_dolacz_tagi_lead` powyzej (ta sama zasada: front nie zna ani nazwy
	pola, ani adresu endpointu na sztywno, rozpoznaje WYLACZNIE obecnosc
	flagi w odpowiedzi).

	W odroznieniu od `_dolacz_tagi_lead`, NIE doklada `options` -- katalog
	wartosci (306 roznych powiatow na produkcji) jest zbyt duzy/zmienny,
	zeby wysylac go przy kazdym odczycie `get_quick_filters`/
	`get_filterable_fields`; front dociaga go sam, dopiero przy otwarciu
	popovera/paska, przez endpoint z konfiguracji (`powiaty_filtra` w
	`crm.api.volteo_leady` dla `custom_powiat`).

	Uzywana w tych samych dwoch miejscach co `_dolacz_tagi_lead`
	(`get_filterable_fields`, `get_quick_filters`) -- `field` moze byc
	plain dictem albo prawdziwym `DocField`, stad to samo `as_dict()`
	zabezpieczenie.

	Zwraca `field` BEZ ZMIAN dla kazdego innego doctype'u/pola
	(immutability: gdy faktycznie doklada atrybut, zwraca NOWY dict, nie
	mutuje `field`)."""
	if doctype != "CRM Lead":
		return field

	konfiguracja = POLA_WARTOSCI_LEAD.get(field.get("fieldname"))
	if konfiguracja is None:
		return field

	if hasattr(field, "as_dict"):
		field = field.as_dict()

	return {**field, "volteo_wartosci": dict(konfiguracja)}


@frappe.whitelist()
def get_filterable_fields(doctype: str, scope: str = "list"):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	allowed_fieldtypes = [
		"Check",
		"Data",
		"Float",
		"Int",
		"Currency",
		"Dynamic Link",
		"Link",
		"Long Text",
		"Select",
		"Small Text",
		"Text Editor",
		"Text",
		"Duration",
		"Rating",
		"Date",
		"Datetime",
	]

	c = get_controller(doctype)
	restricted_fields = []
	if hasattr(c, "get_non_filterable_fields"):
		restricted_fields = c.get_non_filterable_fields()

	fields = []

	meta = frappe.get_meta(doctype).as_dict()

	# append standard fields (getting error when using frappe.model.std_fields)
	standard_fields = [
		{"fieldname": "name", "fieldtype": "Link", "label": "Name", "options": doctype},
		{"fieldname": "owner", "fieldtype": "Link", "label": "Created By", "options": "User"},
		{
			"fieldname": "modified_by",
			"fieldtype": "Link",
			"label": "Last Updated By",
			"options": "User",
		},
		{"fieldname": "_user_tags", "fieldtype": "Data", "label": "Tags"},
		{"fieldname": "_liked_by", "fieldtype": "Data", "label": "Like"},
		{"fieldname": "_comments", "fieldtype": "Text", "label": "Comments"},
		{"fieldname": "_assign", "fieldtype": "Text", "label": "Assigned To"},
		{"fieldname": "creation", "fieldtype": "Datetime", "label": "Created On"},
		{"fieldname": "modified", "fieldtype": "Datetime", "label": "Last Updated On"},
	]

	for field in standard_fields + meta.get("fields", []):
		if field.get("fieldname") not in restricted_fields and field.get("fieldtype") in allowed_fieldtypes:
			fields.append(
				{
					**field,
					"name": field.get("fieldname"),
					"label": _(field.get("label")),
					"value": field.get("fieldname"),
				}
			)

	# Nie oferuj filtrowania po polu, po ktorym i tak nie wolno filtrowac
	# (permlevel > 0 bez uprawnienia read) — patrz ops#79.
	permitted = _pola_dozwolone(doctype)

	# Allowlista filtrow listy szans (np. CRM Deal, ops#81) — tylko dla
	# scope="list" (widok listy). `scope="conditions"` (reguly przypisan,
	# SLA — `ConditionsFilter`) i kazdy inny doctype dostaja pelna liste jak
	# dotychczas, zeby nie stracic pol w tych ustawieniach.
	if scope == "list" and hasattr(c, "volteo_filter_fields"):
		by_fieldname = {field["fieldname"]: field for field in fields}
		allowlisted = []
		for fieldname, etykieta in c.volteo_filter_fields():
			if fieldname not in by_fieldname or fieldname not in permitted:
				continue
			entry = by_fieldname[fieldname]
			if etykieta is not None:
				entry = {**entry, "label": _(etykieta)}
			# VOLTEO (issue ops#150): pola "produktow leada" dostaja tutaj
			# "options" (slownik tokenow zlaczony "\n") i "volteo_tagi": 1,
			# zeby front rozpoznal je jako pole tagow bez duplikowania
			# slownika w JS -- patrz docstring _dolacz_tagi_lead. No-op dla
			# kazdego innego pola/doctype'u.
			entry = _dolacz_tagi_lead(doctype, entry)
			# VOLTEO (issue #218): pola z wartosciami z serwera (np.
			# custom_powiat) dostaja tutaj "volteo_wartosci" -- patrz
			# docstring _dolacz_wartosci_serwera_lead. No-op dla kazdego
			# innego pola/doctype'u.
			entry = _dolacz_wartosci_serwera_lead(doctype, entry)
			allowlisted.append(entry)
		return allowlisted

	fields = [
		_dolacz_wartosci_serwera_lead(doctype, _dolacz_tagi_lead(doctype, field))
		for field in fields
		if field.get("fieldname") in permitted
	]

	# ops#411: pseudo-pole "Do wiadomosci" (nie DocField): filtr rozwijany na `name in/not in`
	# w `_rozwin_filtr_klienta`, PRZED strazniczym `_sprawdz_filtry`.
	if doctype == DOCTYPE_ZADANIA and scope == "list":
		fields = [
			*fields,
			{
				"fieldname": KLUCZ_DW,
				"fieldtype": "Link",
				"options": "User",
				"label": "Do wiadomości",
				"name": KLUCZ_DW,
				"value": KLUCZ_DW,
			},
		]

	return fields


@frappe.whitelist()
def get_group_by_fields(doctype: str):
	"""Pola menu "Grupuj" (ops#413): krotka lista z `crm.volteo_grupowanie.POLA`
	przycieta do pol, ktore biezacy uzytkownik moze czytac (permlevel, to samo
	sito co filtry i `get_group_counts`)."""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)
	permitted = _pola_dozwolone(doctype)
	return [field for field in lista_pol(doctype) if field["fieldname"] in permitted]


def _wymagaj_pola_grupowania(doctype: str, nazwa: str | None) -> dict:
	"""Pole musi byc na allowliscie grupowania I czytelne dla roli uzytkownika.
	Serwer odmawia tak samo przy bezposrednim wywolaniu API (ops#79, ops#413)."""
	opis = pole_grupowania(doctype, nazwa)
	if opis is None or nazwa not in _pola_dozwolone(doctype):
		frappe.throw(_("Brak uprawnień do grupowania po polu {0}").format(nazwa), frappe.PermissionError)
	return opis


def _zastosuj_grupe(doctype: str, filters: dict, grupa: str | dict, view_type: str | None) -> list:
	"""Zawęza przygotowane `filters` do jednej grupy listy (ops#413). Zwraca liste
	filtrow (nie dict), bo warunek grupy moze dotyczyc pola, po ktorym lista juz
	filtruje; dwa warunki na tym samym polu sa wtedy po prostu ANDowane."""
	grupa = frappe.parse_json(grupa) or {}
	if view_type == "kanban":
		frappe.throw(_("Grupowanie nie działa w widoku Kanban."), frappe.ValidationError)
	nazwa = grupa.get("pole")
	_wymagaj_pola_grupowania(doctype, nazwa)
	try:
		warunek = filtr_grupy(doctype, nazwa, grupa.get("klucz"))
	except ValueError:
		frappe.throw(_("Nieprawidłowa grupa listy."), frappe.ValidationError)
	wynik = [*convert_filter_to_tuple(doctype, filters), [doctype, *warunek]]
	_sprawdz_filtry(doctype, wynik)
	return wynik


def _opcje_grupowania(doctype: str, opis: dict, pokaz_puste: bool) -> list[str] | None:
	"""Opcje pola Select (kolejnosc grup) albo, dla statusu-linku, nazwy statusow
	(tylko do "Pokaz puste grupy"). `get_list` zeby nie obchodzic uprawnien."""
	df = frappe.get_meta(doctype).get_field(opis["fieldname"])
	if df is None:
		return None
	if df.fieldtype == "Select":
		return [o for o in (df.options or "").split("\n") if o]
	if df.fieldtype == "Link" and opis["kind"] == "status" and pokaz_puste:
		return frappe.get_list(df.options, pluck="name", limit_page_length=0)
	return None


@frappe.whitelist()
def get_group_counts(
	doctype: str,
	filters: dict,
	group_field: str,
	show_empty: bool = False,
	default_filters: dict | None = None,
):
	"""Grupy listy z prawdziwymi licznikami (ops#413): jedno zapytanie `group_by`
	po CALYM wyniku listy (filtry jak w `get_data` przez `_przygotuj_filtry`, w tym
	grupy ALBO, pigulka kategorii i uprawnienia `frappe.get_list`). Leady: powyzej
	`LIMIT_LEADOW` rekordow odmowa z `odmowa="limit"` zamiast grup."""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)
	opis = _wymagaj_pola_grupowania(doctype, group_field)
	# "kanban": liczniki nie doklejaja kategorii do wierszy, wiec mapa kategorii liczy sie tylko przy filtrze
	filters, _kategorie, _wybrane = _przygotuj_filtry(doctype, frappe._dict(filters), default_filters, "kanban")

	razem = frappe.get_list(doctype, filters=filters, fields=[COUNT_NAME])[0].total_count
	rodzaj = opis["kind"]
	if czy_ponad_limit(doctype, razem):
		return {"odmowa": "limit", "limit": LIMIT_LEADOW, "razem": razem, "grupy": [], "rodzaj": rodzaj}

	# shortcut: pola dat grupujemy po pelnym znaczniku czasu i sklejamy w dni/miesiace
	# w Pythonie (funkcja SQL w `fields` get_list nie jest gwarantowana); wierszy jest
	# tyle co roznych znacznikow, upgrade gdy lista przekroczy ~50 tys. rekordow.
	wiersze = frappe.get_list(
		doctype,
		filters=filters,
		fields=[group_field, COUNT_GRUPY],
		group_by=group_field,
		order_by=f"{group_field} asc",
		limit_page_length=0,
	)
	liczniki = zlicz(rodzaj, [{"wartosc": w.get(group_field), "n": w.get("n")} for w in wiersze])
	etykiety = {}
	if rodzaj == "user":
		for k in liczniki:
			if k:
				etykiety[k] = frappe.get_cached_value("User", k, "full_name") or k
	opcje = _opcje_grupowania(doctype, opis, bool(show_empty))
	grupy = uloz_grupy(doctype, group_field, liczniki, opcje=opcje, pokaz_puste=bool(show_empty), etykiety=etykiety)
	return {"odmowa": None, "limit": LIMIT_LEADOW, "razem": razem, "grupy": grupy, "rodzaj": rodzaj}


@frappe.whitelist()
def get_quick_filters(doctype: str, cached: bool = True):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	meta = frappe.get_meta(doctype, cached)
	quick_filters = []

	# VOLTEO (issue #219): kazdy uzytkownik moze teraz miec WLASNY uklad
	# paska, obok globalnego (dla wszystkich, `CRM Global Settings`).
	# `wybierz_kolejnosc` (frappe-free, `crm.volteo_filtry_szybkie`)
	# rozstrzyga, ktory ostatecznie wygrywa: wlasny, jesli po filtrze
	# uprawnien/istnienia cokolwiek z niego zostaje, inaczej globalny.
	permitted = _pola_dozwolone_paska(doctype)
	istniejace = _pola_istniejace_do_paska(meta)
	# ops#357: pseudo-pole `_klient` (lista Zadan) trafia do WSPOLNEGO ukladu
	# paska bez zapisu danych, gdy zapisany uklad go nie wymienia.
	globalny_uklad = uklad_paska_z_klientem(_odczytaj_globalny_uklad_paska(doctype, meta), doctype)
	wlasny_uklad = parsuj_json_listy(frappe.defaults.get_user_default(klucz_domyslnej_uzytkownika(doctype)))

	kolejnosc = wybierz_kolejnosc(globalny_uklad, wlasny_uklad, permitted, istniejace)

	fields = []
	for filter in kolejnosc:
		if filter == "name":
			fields.append({"label": "Name", "fieldname": "name", "fieldtype": "Data"})
		elif filter == KLUCZ_KLIENTA:
			fields.append({"label": _("Klient"), "fieldname": KLUCZ_KLIENTA, "fieldtype": "Data"})
		else:
			field = next((f for f in meta.fields if f.fieldname == filter), None)
			if field:
				fields.append(field)

	for field in fields:
		# VOLTEO (issue ops#150): pola "produktow leada" dostaja tutaj
		# "options" (slownik tokenow zlaczony "\n") i "volteo_tagi": 1 --
		# patrz docstring _dolacz_tagi_lead. `field` moze byc prawdziwym
		# obiektem `DocField` (galaz `in_standard_filter` powyzej) albo
		# plain dictem (galaz "name"/Global Settings powyzej) -- oba
		# obslugiwane przez _dolacz_tagi_lead. No-op dla kazdego innego
		# pola/doctype'u.
		field = _dolacz_tagi_lead(doctype, field)
		# VOLTEO (issue #218): pola z wartosciami z serwera (np.
		# custom_powiat) dostaja tutaj "volteo_wartosci" -- patrz docstring
		# _dolacz_wartosci_serwera_lead. No-op dla kazdego innego
		# pola/doctype'u.
		field = _dolacz_wartosci_serwera_lead(doctype, field)
		options = field.get("options")
		if field.get("fieldtype") == "Select" and options and isinstance(options, str):
			options = options.split("\n")
			options = [{"label": option, "value": option} for option in options]
			if not any([not option.get("value") for option in options]):
				options.insert(0, {"label": "", "value": ""})
		quick_filters.append(
			{
				"label": _(field.get("label")),
				"fieldname": field.get("fieldname"),
				"fieldtype": field.get("fieldtype"),
				"options": options,
				**({"volteo_tagi": 1} if field.get("volteo_tagi") else {}),
				# VOLTEO (issue #218): przeniesienie "volteo_wartosci" do
				# wynikowego dicta -- ten slownik wyzej buduje odpowiedz od
				# zera, wiec bez tego front nigdy by nie zobaczyl flagi
				# dolozonej przez _dolacz_wartosci_serwera_lead powyzej.
				**({"volteo_wartosci": field.get("volteo_wartosci")} if field.get("volteo_wartosci") else {}),
			}
		)

	if doctype == "CRM Lead":
		quick_filters = [filter for filter in quick_filters if filter.get("fieldname") != "converted"]

	return quick_filters


@frappe.whitelist()
def update_quick_filters(quick_filters: str, doctype: str):
	"""Zapisuje GLOBALNY (dla wszystkich uzytkownikow bez wlasnego ukladu)
	uklad paska szybkich filtrow. Tylko Sales Manager, Volteo Core Admin,
	System Manager (albo Administrator wprost), issue #219, dotychczas bez
	zadnej bramki roli.

	`old_filters` (parametr, ktory ta funkcja miala wczesniej) zostal
	usuniety: liczyl sie na tym, co front WCZYTAL jako `quickFilters.data`,
	a to jest juz przefiltrowane do pol widocznych EDYTUJACEMU, wiec nie
	moglo sluzyc jako wiarygodny poprzedni stan globalny. Poprzedni stan
	czytamy teraz na nowo z bazy (`_odczytaj_globalny_uklad_paska`) i scalamy
	z nowym przez `scal_globalne` (frappe-free, `crm.volteo_filtry_szybkie`),
	zeby edytujacy z ograniczonymi uprawnieniami (np. Sales Manager bez
	permlevel 2) nie usuwal z globalnego ukladu pol, ktorych po prostu nie
	widzi, tylko tych, ktore widzial i swiadomie usunal.
	"""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)
	_wymagaj_prawa_do_globalnego_paska()

	meta = frappe.get_meta(doctype)
	permitted = _pola_dozwolone_paska(doctype)
	istniejace = _pola_istniejace_do_paska(meta)

	try:
		nowe_widoczne = waliduj_liste(frappe.parse_json(quick_filters), permitted & istniejace)
	except ValueError as e:
		frappe.throw(str(e))

	stare_globalne = _odczytaj_globalny_uklad_paska(doctype, meta)
	scalone = scal_globalne(nowe_widoczne, stare_globalne, permitted)

	create_update_global_settings(doctype, scalone)

	# Przelacznik Property Setter `in_standard_filter` (fallback, gdy
	# `CRM Global Settings` jeszcze nie istnial) flipuje WYLACZNIE pola,
	# ktore scalony wynik faktycznie dodal/usunal wzgledem PRAWDZIWEGO
	# poprzedniego stanu globalnego, nigdy pole, ktore przetrwalo scalenie
	# tylko dlatego, ze edytujacy go nie widzial (patrz docstring wyzej).
	# Pseudo-pola (`_klient`) nie sa DocFieldami: Property Setter nie ma dla
	# nich sensu, wiec pomijamy je w obu petlach (ops#357).
	pseudo = _pola_pseudo_paska(doctype)
	for fieldname in stare_globalne:
		if fieldname not in scalone and fieldname not in pseudo:
			update_in_standard_filter(fieldname, doctype, 0)
	for fieldname in scalone:
		if fieldname not in stare_globalne and fieldname not in pseudo:
			update_in_standard_filter(fieldname, doctype, 1)


@frappe.whitelist()
def zapisz_filtry_szybkie_uzytkownika(doctype: str, pola: str) -> None:
	"""Zapisuje WLASNY uklad paska szybkich filtrow BIEZACEGO uzytkownika
	dla `doctype` (issue #219), przechowywany jako User Default
	(`frappe.defaults`), osobno od globalnego ukladu w `CRM Global
	Settings`. Dziala dla sesyjnego uzytkownika, nie przyjmuje parametru
	"dla kogo": kazdy, kto moze czytac `doctype`, moze zapisac swoj wlasny
	uklad paska dla niego.
	"""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	meta = frappe.get_meta(doctype)
	dozwolone = _pola_dozwolone_paska(doctype) & _pola_istniejace_do_paska(meta)

	try:
		lista = waliduj_liste(frappe.parse_json(pola), dozwolone)
	except ValueError as e:
		frappe.throw(str(e))

	frappe.defaults.set_user_default(klucz_domyslnej_uzytkownika(doctype), json.dumps(lista))


@frappe.whitelist()
def resetuj_filtry_szybkie_uzytkownika(doctype: str) -> None:
	"""Usuwa WLASNY uklad paska szybkich filtrow biezacego uzytkownika dla
	`doctype` (issue #219): po usunieciu pasek wraca do globalnego ukladu
	(`wybierz_kolejnosc` w `get_quick_filters`, gdy wlasny uklad jest
	`None`).
	"""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	frappe.defaults.clear_user_default(klucz_domyslnej_uzytkownika(doctype))


@frappe.whitelist()
def ma_wlasne_filtry_szybkie(doctype: str) -> bool:
	"""Czy biezacy uzytkownik ma zapisany WLASNY uklad paska szybkich
	filtrow dla `doctype`: steruje widocznoscia przycisku "Przywroc
	domyslny" we froncie (`ViewControls.vue`).

	Zwraca `True`, gdy pod kluczem uzytkownika zyje POPRAWNA (sparsowalna)
	lista, niezaleznie od tego, czy jest ona TERAZ skuteczna (patrz
	`wybierz_kolejnosc`: moze zostac calkowicie odfiltrowana po zmianie
	uprawnien i wtedy pasek i tak pokazuje globalny uklad). "Przywroc
	domyslny" ma usunac zapisany wpis niezaleznie od tego, czy jest
	aktualnie widoczny. Osobny, maly endpoint (nie pole na kazdym wpisie
	`get_quick_filters`) jest najmniej inwazyjny: `get_quick_filters` zwraca
	PLASKA liste wpisow paska, nie obiekt, i wiele miejsc frontu juz na tym
	polega (`quickFilterList`, `setupNewQuickFilters`); zmiana jej na
	`{filters, wlasny}` byla by zmiana lamiaca kontrakt dla zera realnej
	korzysci, gdy wystarczy jedno dodatkowe, tanie wywolanie.
	"""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	wlasny = parsuj_json_listy(frappe.defaults.get_user_default(klucz_domyslnej_uzytkownika(doctype)))
	return wlasny is not None


def create_update_global_settings(doctype, quick_filters):
	if global_settings := frappe.db.exists("CRM Global Settings", {"dt": doctype, "type": "Quick Filters"}):
		frappe.db.set_value("CRM Global Settings", global_settings, "json", json.dumps(quick_filters))
	else:
		# create CRM Global Settings doc
		doc = frappe.new_doc("CRM Global Settings")
		doc.dt = doctype
		doc.type = "Quick Filters"
		doc.json = json.dumps(quick_filters)
		doc.insert()


def update_in_standard_filter(fieldname, doctype, value):
	if property_name := frappe.db.exists(
		"Property Setter",
		{"doc_type": doctype, "field_name": fieldname, "property": "in_standard_filter"},
	):
		frappe.db.set_value("Property Setter", property_name, "value", value)
	else:
		make_property_setter(
			doctype,
			fieldname,
			"in_standard_filter",
			value,
			"Check",
			validate_fields_for_doctype=False,
		)


def _dolacz_pola_decyzyjne_lead(doctype: str, rows: list) -> None:
	"""ops#351: dolacza do `rows` pola, od ktorych zalezy mozliwosc zmiany statusu CC.

	Frontend decyduje (pigulka, przeciaganie w Kanbanie, komorka listy), czy
	handlowiec moze zmienic status danego leada, a do tego potrzebuje
	`lead_owner` i `custom_przydzial_bezposredni`. Dopisujemy je do `rows`
	(w miejscu) tylko, gdy pole istnieje i wolajacy ma do niego odczyt;
	domyslne kolumny listy sie nie zmieniaja. ops#439: tak samo
	`custom_wymaga_uwagi`, od ktorego zalezy czerwone tlo wiersza.
	"""
	if doctype != "CRM Lead":
		return
	meta = frappe.get_meta(doctype)
	dodatkowe = [
		f for f in ("lead_owner", "custom_przydzial_bezposredni", "custom_wymaga_uwagi")
		if meta.has_field(f) and f not in rows
	]
	rows.extend(_odfiltruj_niedozwolone_klucze(doctype, dodatkowe))


def _dolacz_podzadania_szans(doctype: str, data: list) -> None:
	"""ops#384: dolacza do wierszy listy `CRM Deal` klucz `_podzadania` ({ok, err, razem} albo None).

	Jedno `get_all` po nazwach wierszy strony (nazwy pochodza z zapytania, ktore juz przeszlo
	uprawnienia, wiec to nie rozszerza widocznosci). Surowy JSON nie trafia do wiersza. Gdy
	ktores z pol custom nie istnieje w meta, kazdy wiersz dostaje None; blad jednego wiersza
	nie psuje listy.
	"""
	if doctype != "CRM Deal":
		return
	meta = frappe.get_meta(doctype)
	zrodlo: dict = {}
	nazwy = [d.get("name") for d in data if d.get("name")]
	if nazwy and meta.has_field("custom_podzadania_json") and meta.has_field("custom_finansowanie_forma"):
		for wiersz in frappe.get_all(
			doctype,
			filters={"name": ["in", nazwy]},
			fields=[
				"name",
				"status",
				"custom_rodzaj_umowy",
				"custom_podzadania_json",
				"custom_finansowanie_forma",
			],
		):
			zrodlo[wiersz.name] = wiersz
	for d in data:
		wiersz = zrodlo.get(d.get("name"))
		podsumowanie = None
		if wiersz is not None:
			try:
				podsumowanie = podsumowanie_szansy(
					wiersz.get("custom_rodzaj_umowy"),
					wiersz.get("status"),
					parsuj_podzadania(wiersz.get("custom_podzadania_json")),
					wiersz.get("custom_finansowanie_forma") or None,
				)
			except Exception:
				podsumowanie = None
		d[KLUCZ_PODZADAN] = podsumowanie


def _przygotuj_filtry(
	doctype: str, filters: dict, default_filters: dict | None, view_type: str | None
) -> tuple[dict, tuple[dict, dict] | None, list[str] | None]:
	"""Wspolny potok filtrow listy: `get_data` i `get_group_counts` (ops#413) liczą
	WYLACZNIE przez te funkcje, wiec lista i liczniki grup nie moga sie rozjechac.
	Zwraca `(filters, kategorie, wybrane_kategorie)`; kolejnosc krokow jak w komentarzach."""
	filters = frappe._dict(_podstaw_me(filters))
	filters = frappe._dict(_podstaw_dzis(filters, doctype))
	filters = frappe._dict(_normalizuj_zakres_dnia(filters, doctype))

	if default_filters:
		default_filters = frappe.parse_json(default_filters)
		filters.update(default_filters)

	# VOLTEO (ops#393, ops#409): filtr kategorii handlowca (`volteo_kategoria`) na `name in [...]`.
	# MUSI isc PRZED rozwin_grupy: ta dokleja filtry spoza grup do kazdej grupy i
	# wola frappe.get_list, wiec pseudo-pole trafiloby do SQL (blad 1054). Po
	# rozwinieciu grupy dostaja zwykle `name in [...]`, a unia grup zostaje przecieta.
	# Mapa kategorii liczona raz na zadanie, tylko dla uprawnionych rol; dla pozostalych
	# klucz jest po cichu usuwany. Kanban nie pokazuje kategorii, wiec liczy tylko filtr.
	kategorie = None
	wybrane_kategorie = None
	if doctype == "CRM Lead":
		if moze_widziec(frappe.get_roles()) and (KLUCZ_KATEGORII in filters or view_type != "kanban"):
			kategorie = _kategorie_leadow_teraz()
			if KLUCZ_KATEGORII in filters:
				wybrane_kategorie = _wybrane_kategorie(filters[KLUCZ_KATEGORII])
		filters = frappe._dict(_rozwin_filtr_kategorii(filters, kategorie))

	# VOLTEO (issue #129): rozwija ewentualny klucz "volteo_grupy" (grupy
	# filtrów ORAZ/ALBO) na zwykly filtr "name in [...]" -- PO scaleniu
	# default_filters i PO rozwinieciu filtra kategorii (ops#409) (rozwin_grupy dokleja "filtry_bez_grup", ktore juz je
	# zawiera, do KAZDEJ grupy, patrz jej docstring), PRZED _sprawdz_filtry
	# nizej (ktora nie zna tego klucza i odrzucilaby go jak kazde inne
	# nieznane pole). Bez klucza w filters ta funkcja jest no-opem.
	filters = frappe._dict(rozwin_grupy(doctype, filters))

	# VOLTEO (issue ops#150): rozwija filtry po polach "produktow leada"
	# (custom_posiadane_produkty/custom_produkt_procesu na CRM Lead) na
	# zwykly filtr "name in [...]"/"name not in [...]" -- PO rozwin_grupy
	# (moze sama dolozyc/zmienic filtr po "name", patrz docstring
	# _rozwin_filtry_tagow), PRZED _sprawdz_filtry nizej. No-op dla kazdego
	# doctype'u innego niz CRM Lead.
	filters = frappe._dict(_rozwin_filtry_tagow(doctype, filters))

	# VOLTEO (ops#357): filtr "Klient" listy Zadan (`_klient`, nie jest
	# DocFieldem) rozwijany na `name in [...]` w tym samym miejscu i z tego
	# samego powodu co filtry tagow powyzej: PRZED `_sprawdz_filtry`, wiec
	# obie galezie (lista i kanban) dostaja juz rozwiniety filtr. No-op dla
	# kazdego doctype'u innego niz CRM Task.
	filters = frappe._dict(_rozwin_filtr_klienta(doctype, filters))

	# VOLTEO (ops#311): filtr LIKE po telefonie leada ignoruje spacje,
	# myslniki i "+" we wpisanym numerze (w bazie: +48XXXXXXXXX). PRZED
	# _sprawdz_filtry nizej.
	if doctype == "CRM Lead":
		filters = frappe._dict(normalizuj_filtr_telefonu(filters))

	# Blokada filtrowania po polu bez uprawnien odczytu (permlevel > 0) — patrz
	# ops#79. Walidujemy PO scaleniu default_filters i podstawieniu @me/@dzis,
	# zeby objac kazdy filtr, ktory trafi do frappe.get_list nizej (l.374/437/448/554
	# w wersji sprzed tej zmiany) — filters jest jedynym zrodlem tych wywolan.
	_sprawdz_filtry(doctype, filters)
	return filters, kategorie, wybrane_kategorie


@frappe.whitelist()
def get_data(
	doctype: str,
	filters: dict,
	order_by: str,
	page_length: int = 20,
	page_length_count: int = 20,
	column_field: str | None = None,
	title_field: str | None = None,
	columns: str | list | None = None,
	rows: str | list | None = None,
	kanban_columns: str | list | None = None,
	kanban_fields: str | list | None = None,
	view: str | dict | None = None,
	default_filters: dict | None = None,
	grupa: str | dict | None = None,
):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	custom_view = False
	filters = frappe._dict(filters)
	rows = frappe.parse_json(rows or "[]")
	columns = frappe.parse_json(columns or "[]")
	kanban_fields = frappe.parse_json(kanban_fields or "[]")
	kanban_columns = frappe.parse_json(kanban_columns or "[]")

	custom_view_name = view.get("custom_view_name") if view else None
	view_type = view.get("view_type") if view else None
	group_by_field = view.get("group_by_field") if view else None

	# Blokada grupowania po polu bez uprawnien odczytu (permlevel > 0), patrz
	# ops#79. Walidujemy natychmiast po ekstrakcji, przed jakimkolwiek uzyciem
	# group_by_field (dopisanie do rows nizej, potem do fields=rows w
	# frappe.get_list).
	if group_by_field:
		_sprawdz_filtry(doctype, {group_by_field: None})

	filters, kategorie, wybrane_kategorie = _przygotuj_filtry(doctype, filters, default_filters, view_type)
	if grupa:
		filters = _zastosuj_grupe(doctype, filters, grupa, view_type)

	is_default = True
	data = []
	_list = get_controller(doctype)
	default_rows = []
	if hasattr(_list, "default_list_data"):
		default_rows = _list.default_list_data().get("rows")

	meta = frappe.get_meta(doctype)

	if view_type != "kanban":
		if columns or rows:
			custom_view = True
			is_default = False
			columns = frappe.parse_json(columns)
			rows = frappe.parse_json(rows)

		if not columns:
			columns = [
				{"label": "Name", "type": "Data", "key": "name", "width": "16rem"},
				{"label": "Last Modified", "type": "Datetime", "key": "modified", "width": "8rem"},
			]

		if not rows:
			rows = ["name"]

		default_view_filters = {
			"dt": doctype,
			"type": view_type or "list",
			"is_standard": 1,
			"user": frappe.session.user,
		}

		if not custom_view and frappe.db.exists("CRM View Settings", default_view_filters):
			list_view_settings = frappe.get_doc("CRM View Settings", default_view_filters)
			columns = frappe.parse_json(list_view_settings.columns)
			rows = frappe.parse_json(list_view_settings.rows)
			is_default = False
		elif not custom_view or (is_default and hasattr(_list, "default_list_data")):
			rows = default_rows
			columns = _list.default_list_data().get("columns")

		# VOLTEO (issue #117): filtrowanie po permlevel TUTAJ, na finalnych
		# columns/rows, niezaleznie od zrodla (custom_view przeslany przez
		# klienta, zapisany CRM View Settings, albo default_list_data()) --
		# bez tego pole permlevel > 0 bez odczytu (np. custom_cc na CRM Lead
		# dla Volteo D2D Sales) renderowalo sie jako naglowek kolumny z pusta
		# wartoscia zamiast znikac calkowicie. Zapisane widoki NIE sa
		# modyfikowane, filtr dziala wylacznie przy odczycie.
		columns = _odfiltruj_niedozwolone_kolumny(doctype, columns)
		rows = _odfiltruj_niedozwolone_klucze(doctype, rows)

		# check if rows has all keys from columns if not add them
		for column in columns:
			if column.get("key") not in rows:
				rows.append(column.get("key"))
			column["label"] = _(column.get("label"))

			if column.get("key") == "_liked_by" and column.get("width") == "10rem":
				column["width"] = "50px"

			# remove column if column.hidden is True
			column_meta = meta.get_field(column.get("key"))
			if column_meta and column_meta.get("hidden"):
				columns.remove(column)

		# check if rows has group_by_field if not add it
		if group_by_field and group_by_field not in rows:
			rows.append(group_by_field)

		_dolacz_pola_decyzyjne_lead(doctype, rows)

		# VOLTEO (ops#94): "_comment_count" nie jest prawdziwym DocFieldem, wiec
		# psulby zapytanie SQL wprost w `fields`. Wycinamy je z listy pol PRZED
		# `frappe.get_list`, a po pobraniu danych doliczamy JEDNYM zapytaniem
		# grupowanym po "reference_name" (nie N+1 per wiersz). `rows` samo w
		# sobie zostaje nietkniete, bo jest zwracane wprost do frontendu.
		chce_licznik_komentarzy = "_comment_count" in rows
		sql_rows = [row for row in rows if row not in ("_comment_count", KLUCZ_HANDLOWCA_TERENU)]

		# VOLTEO (ops#357): "_klient" (kolumna "Klient" listy Zadan) tez nie jest
		# DocFieldem. Wycinamy go z pol SQL, a gdy kolumna jest w widoku,
		# dopilnowujemy pol powiazania, z ktorych liczymy klienta po zapytaniu.
		chce_klienta = doctype == "CRM Task" and KLUCZ_KLIENTA in rows
		sql_rows = [row for row in sql_rows if row != KLUCZ_KLIENTA]
		if chce_klienta:
			for pole in ("reference_doctype", "reference_docname"):
				if pole not in sql_rows:
					sql_rows.append(pole)

		# VOLTEO (ops#411): "_dw" (kolumna "Do wiadomosci" listy Zadan) to osoby z
		# tabeli potomnej, nie kolumna SQL: wycinamy z pol, doklejamy po zapytaniu.
		chce_dw = doctype == "CRM Task" and KLUCZ_DW in rows
		sql_rows = [row for row in sql_rows if row != KLUCZ_DW]
		if chce_dw and "name" not in sql_rows:
			sql_rows.append("name")

		data = (
			frappe.get_list(
				doctype,
				fields=sql_rows,
				filters=filters,
				order_by=order_by,
				page_length=page_length,
			)
			or []
		)
		data = parse_list_data(data, doctype)
		_dolacz_podzadania_szans(doctype, data)
		if kategorie is not None:
			_dolacz_kategorie_leadow(data, kategorie, wybrane_kategorie)

		if chce_licznik_komentarzy:
			nazwy = [d.get("name") for d in data if d.get("name")]
			mapa_licznikow = {}
			if nazwy:
				for wiersz in frappe.get_all(
					"Comment",
					filters={
						"reference_doctype": doctype,
						"reference_name": ["in", nazwy],
						"comment_type": "Comment",
					},
					fields=["reference_name", "count(name) as n"],
					group_by="reference_name",
				):
					mapa_licznikow[wiersz.reference_name] = wiersz.n
			for d in data:
				d["_comment_count"] = mapa_licznikow.get(d.get("name"), 0)

		if chce_klienta:
			_dolacz_klienta_zadan(data)
		if chce_dw:
			_dolacz_dw_zadan(data)

	if view_type == "kanban":
		if not rows:
			rows = default_rows

		# Blokada grupowania kanbanu po polu bez uprawnien odczytu (permlevel > 0)
		# — patrz ops#79. Walidujemy przed jakimkolwiek uzyciem column_field jako
		# klucza filtra nizej (column_filters, new_filters, get_records_based_on_order).
		if column_field:
			_sprawdz_filtry(doctype, {column_field: None})

		if not kanban_columns and column_field:
			field_meta = frappe.get_meta(doctype).get_field(column_field)
			if field_meta.fieldtype == "Link":
				# get_list (not get_all) so this respects read permission and
				# permission_query_conditions on the linked doctype instead of
				# leaking its full directory (e.g. every User) to any caller.
				kanban_columns = frappe.get_list(
					field_meta.options,
					fields=["name"],
					order_by="modified asc",
				)
			elif field_meta.fieldtype == "Select":
				kanban_columns = [{"name": option} for option in field_meta.options.split("\n")]

		if not title_field:
			title_field = "name"
			if hasattr(_list, "default_kanban_settings"):
				title_field = _list.default_kanban_settings().get("title_field")

		if title_field not in rows:
			rows.append(title_field)

		if not kanban_fields:
			kanban_fields = ["name"]
			if hasattr(_list, "default_kanban_settings"):
				kanban_fields = json.loads(_list.default_kanban_settings().get("kanban_fields"))

		for field in kanban_fields:
			if field not in rows:
				rows.append(field)

		# VOLTEO (issue #117): jak w gałęzi niekanban powyzej -- rows/
		# kanban_fields sa juz w tym miejscu w pelni ustalone (defaultowe
		# albo przeslane przez klienta), wiec filtrujemy je RAZ, przed
		# zapytaniem do bazy nizej.
		rows = _odfiltruj_niedozwolone_klucze(doctype, rows)
		kanban_fields = _odfiltruj_niedozwolone_klucze(doctype, kanban_fields)
		# VOLTEO (ops#357): kanban nie liczy "_klient", a zapisany klucz nie moze
		# trafic do SQL (`fields=rows` nizej).
		rows = [row for row in rows if row not in (KLUCZ_KLIENTA, KLUCZ_DW)]
		kanban_fields = [row for row in kanban_fields if row not in (KLUCZ_KLIENTA, KLUCZ_DW)]
		_dolacz_pola_decyzyjne_lead(doctype, rows)

		for kc in kanban_columns:
			column_filters = {column_field: kc.get("name")}
			order = kc.get("order")
			if (column_field in filters and filters.get(column_field) != kc.get("name")) or kc.get("delete"):
				column_data = []
			else:
				column_filters.update(filters.copy())
				page_length = 20

				if kc.get("page_length"):
					page_length = kc.get("page_length")

				if order:
					column_data = get_records_based_on_order(
						doctype, rows, column_filters, page_length, order
					)
				else:
					column_data = frappe.get_list(
						doctype,
						fields=rows,
						filters=convert_filter_to_tuple(doctype, column_filters),
						order_by=order_by,
						page_length=page_length,
					)

				new_filters = filters.copy()
				new_filters.update({column_field: kc.get("name")})

				all_count = frappe.get_list(
					doctype,
					filters=convert_filter_to_tuple(doctype, new_filters),
					fields=[COUNT_NAME],
				)[0].total_count

				kc["all_count"] = all_count
				kc["count"] = len(column_data)

				for d in column_data:
					getCounts(d, doctype)

			if order:
				column_data = sorted(
					column_data,
					key=lambda x: order.index(x.get("name")) if x.get("name") in order else len(order),
				)

			data.append({"column": kc, "fields": kanban_fields, "data": column_data})

	fields = frappe.get_meta(doctype).fields
	fields = [field for field in fields if field.fieldtype not in no_value_fields]
	fields = [
		{
			"label": _(field.label),
			"fieldtype": field.fieldtype,
			"fieldname": field.fieldname,
			"options": field.options,
		}
		for field in fields
		if field.label and field.fieldname
	]

	std_fields = [
		{"label": "Name", "fieldtype": "Data", "fieldname": "name"},
		{"label": "Created On", "fieldtype": "Datetime", "fieldname": "creation"},
		{"label": "Last Modified", "fieldtype": "Datetime", "fieldname": "modified"},
		{
			"label": "Modified By",
			"fieldtype": "Link",
			"fieldname": "modified_by",
			"options": "User",
		},
		{"label": "Assigned To", "fieldtype": "Text", "fieldname": "_assign"},
		{"label": "Owner", "fieldtype": "Link", "fieldname": "owner", "options": "User"},
		{"label": "Like", "fieldtype": "Data", "fieldname": "_liked_by"},
	]

	for field in std_fields:
		if field.get("fieldname") not in rows:
			rows.append(field.get("fieldname"))
		if field not in fields:
			field["label"] = _(field["label"])
			fields.append(field)

	if not is_default and custom_view_name:
		is_default = frappe.db.get_value("CRM View Settings", custom_view_name, "load_default_columns")

	if group_by_field and view_type == "group_by":

		def get_options(type, options):
			if type == "Select":
				return [option for option in options.split("\n")]
			else:
				has_empty_values = any([not d.get(group_by_field) for d in data])
				options = list(set([d.get(group_by_field) for d in data]))
				options = [u for u in options if u]
				if has_empty_values:
					options.append("")

				if order_by and group_by_field in order_by:
					order_by_fields = order_by.split(",")
					order_by_fields = [
						(field.split(" ")[0], field.split(" ")[1]) for field in order_by_fields
					]
					if (group_by_field, "asc") in order_by_fields:
						options.sort()
					elif (group_by_field, "desc") in order_by_fields:
						options.sort(reverse=True)
				else:
					options.sort()
				return options

		for field in fields:
			if field.get("fieldname") == group_by_field:
				group_by_field = {
					"label": field.get("label"),
					"fieldname": field.get("fieldname"),
					"fieldtype": field.get("fieldtype"),
					"options": get_options(field.get("fieldtype"), field.get("options")),
				}

	return {
		"data": data,
		"columns": columns,
		"rows": rows,
		"fields": fields,
		"column_field": column_field,
		"title_field": title_field,
		"kanban_columns": kanban_columns,
		"kanban_fields": kanban_fields,
		"group_by_field": group_by_field,
		"page_length": page_length,
		"page_length_count": page_length_count,
		"is_default": is_default,
		"views": get_views(doctype),
		"total_count": frappe.get_list(doctype, filters=filters, fields=[COUNT_NAME])[0].total_count,
		"row_count": len(data),
		"form_script": get_form_script(doctype),
		"list_script": get_form_script(doctype, "List"),
		"view_type": view_type,
	}


def _dolacz_klienta_zadan(data: list) -> None:
	"""Dopisuje `_klient` (imie i nazwisko klienta szansy albo leada) do kazdego
	wiersza listy `CRM Task` (ops#357). Dwa zapytania zbiorcze (szanse, leady),
	nie N+1; pusta lista nazw oznacza brak zapytania.

	`get_all` (bez sprawdzania uprawnien) jest tu bezpieczne: zadanie
	powiazane z szansa albo leadem jest widoczne tylko wtedy, gdy widoczny
	jest rodzic (`crm/permissions/child_visibility.py`), a `lead_name` ma
	permlevel 0, wiec nie ujawniamy nic ponad to, co uzytkownik i tak widzi.
	"""
	szanse, leady = nazwy_powiazan(data)
	klienci_szans: dict = {}
	klienci_leadow: dict = {}
	if szanse:
		for w in frappe.get_all("CRM Deal", filters={"name": ["in", szanse]}, fields=["name", "lead_name"]):
			klienci_szans[w.name] = w.lead_name
	if leady:
		for w in frappe.get_all("CRM Lead", filters={"name": ["in", leady]}, fields=["name", "lead_name"]):
			klienci_leadow[w.name] = w.lead_name
	for d in data:
		d[KLUCZ_KLIENTA] = klient_zadania(
			d.get("reference_doctype"), d.get("reference_docname"), klienci_szans, klienci_leadow
		)


def _dolacz_dw_zadan(data: list) -> None:
	"""Dopisuje `_dw` (lista loginow osob "Do wiadomosci") do kazdego wiersza listy
	`CRM Task` (ops#411), jednym zapytaniem zbiorczym. `get_all` bez uprawnien jest tu
	bezpieczne: wiersze `data` to zadania, ktore uzytkownik juz widzi (`get_list`), a lista
	osob jest polem tych zadan."""
	nazwy = [str(d["name"]) for d in data if d.get("name") is not None]
	osoby: dict[str, list[str]] = {}
	if nazwy and frappe.db.table_exists(DOCTYPE_DW):
		for w in frappe.get_all(
			DOCTYPE_DW,
			filters={"parenttype": DOCTYPE_ZADANIA, "parent": ["in", nazwy]},
			fields=["parent", "user"],
			order_by="idx asc",
			limit_page_length=0,
		):
			osoby.setdefault(str(w.parent), []).append(w.user)
	for d in data:
		d[KLUCZ_DW] = osoby.get(str(d.get("name")), [])


def parse_list_data(data, doctype):
	_list = get_controller(doctype)
	if hasattr(_list, "parse_list_data"):
		data = _list.parse_list_data(data)
	return data


def convert_filter_to_tuple(doctype, filters):
	if isinstance(filters, dict):
		filters_items = filters.items()
		filters = []
		for key, value in filters_items:
			filters.append(make_filter_tuple(doctype, key, value))
	return filters


def get_records_based_on_order(doctype, rows, filters, page_length, order):
	records = []
	filters = convert_filter_to_tuple(doctype, filters)
	in_filters = filters.copy()
	in_filters.append([doctype, "name", "in", order[:page_length]])
	records = frappe.get_list(
		doctype,
		fields=rows,
		filters=in_filters,
		order_by="creation desc",
		page_length=page_length,
	)

	if len(records) < page_length:
		not_in_filters = filters.copy()
		not_in_filters.append([doctype, "name", "not in", order])
		remaining_records = frappe.get_list(
			doctype,
			fields=rows,
			filters=not_in_filters,
			order_by="creation desc",
			page_length=page_length - len(records),
		)
		for record in remaining_records:
			records.append(record)

	return records


@frappe.whitelist()
def remove_assignments(doctype: str, name: str, assignees: str | list):
	# ignore_permissions was previously a caller-settable whitelisted HTTP parameter
	# that let any authenticated user bypass assignment authorization. Removed;
	# the legitimate frontend never passed it, so set_status now always runs
	# with its own default (ignore_permissions=False).
	assignees = frappe.parse_json(assignees)

	if not assignees:
		return

	for assign_to in assignees:
		set_status(
			doctype,
			name,
			todo=None,
			assign_to=assign_to,
			status="Cancelled",
		)


@frappe.whitelist()
def can_delete(doctype: str) -> bool:
	from crm.volteo_usuwanie import czy_wolno_usunac

	roles = set(frappe.get_roles(frappe.session.user))
	# AND, nigdy OR: polityka (czy_wolno_usunac) tylko zawęża, DocPerm
	# (frappe.has_permission) musi i tak przyznawać delete osobno: backoffice
	# widzi "Usuń" na szansach dzięki obu naraz (patrz ops#183).
	return czy_wolno_usunac(doctype, roles, frappe.session.user) and bool(
		frappe.has_permission(doctype, ptype="delete")
	)


@frappe.whitelist()
def get_assigned_users(doctype: str, name: str | int, default_assigned_to: str | None = None):
	assigned_users = frappe.get_all(
		"ToDo",
		fields=["allocated_to"],
		filters={
			"reference_type": doctype,
			"reference_name": name,
			"status": ("!=", "Cancelled"),
		},
		pluck="allocated_to",
	)

	users = list(set(assigned_users))

	# if users is empty, add default_assigned_to
	if not users and default_assigned_to:
		users = [default_assigned_to]
	return users


@frappe.whitelist()
def get_fields(doctype: str, allow_all_fieldtypes: bool = False):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	not_allowed_fieldtypes = [*list(frappe.model.no_value_fields), "Read Only"]
	if allow_all_fieldtypes:
		not_allowed_fieldtypes = []
	fields = frappe.get_meta(doctype).fields
	# ops#286: pola permlevel > 0 bez odczytu nie sa zwracane (nazwa i etykieta tez sa wyciekiem).
	dozwolone = _pola_dozwolone(doctype)

	_fields = []

	for field in fields:
		if (
			field.fieldtype not in not_allowed_fieldtypes
			and field.fieldname
			and field.fieldname in dozwolone
		):
			_fields.append(field)

	return _fields


def getCounts(d, doctype):
	d["_email_count"] = (
		frappe.db.count(
			"Communication",
			filters={
				"reference_doctype": doctype,
				"reference_name": d.get("name"),
				"communication_type": "Communication",
			},
		)
		or 0
	)
	d["_email_count"] = d["_email_count"] + frappe.db.count(
		"Communication",
		filters={
			"reference_doctype": doctype,
			"reference_name": d.get("name"),
			"communication_type": "Automated Message",
		},
	)
	d["_comment_count"] = frappe.db.count(
		"Comment",
		filters={"reference_doctype": doctype, "reference_name": d.get("name"), "comment_type": "Comment"},
	)
	d["_task_count"] = frappe.db.count(
		"CRM Task", filters={"reference_doctype": doctype, "reference_docname": d.get("name")}
	)
	d["_note_count"] = frappe.db.count(
		"FCRM Note", filters={"reference_doctype": doctype, "reference_docname": d.get("name")}
	)
	return d


@frappe.whitelist()
def get_linked_docs_of_document(doctype: str, docname: str):
	if not frappe.has_permission(doctype, "read", docname):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	try:
		doc = frappe.get_doc(doctype, docname)
	except frappe.DoesNotExistError:
		return []

	linked_docs = get_linked_docs(doc)
	dynamic_linked_docs = get_dynamic_linked_docs(doc)

	linked_docs.extend(dynamic_linked_docs)
	linked_docs = list({doc["reference_docname"]: doc for doc in linked_docs}.values())

	docs_data = []
	for doc in linked_docs:
		if not doc.get("reference_doctype") or not doc.get("reference_docname"):
			continue

		try:
			data = frappe.get_doc(doc["reference_doctype"], doc["reference_docname"])
		except (frappe.DoesNotExistError, frappe.ValidationError):
			continue

		title = data.get("title")
		if data.doctype == "CRM Call Log":
			title = f"Call from {data.get('from')} to {data.get('to')}"

		if data.doctype == "CRM Deal":
			title = data.get("organization")

		if data.doctype == "CRM Notification":
			title = data.get("message")

		docs_data.append(
			{
				"doc": data.doctype,
				"title": title or data.get("name"),
				"reference_docname": doc["reference_docname"],
				"reference_doctype": doc["reference_doctype"],
			}
		)

	if doctype == "CRM Deal":
		# Doctypy Volteo linkuja CRM Deal przez wlasne pole Link "deal", wiec
		# generyczny mechanizm reference_doctype/reference_docname powyzej ich
		# nie widzi — dopisujemy je jawnie, zeby DeleteLinkedDocModal je pokazal.
		existing_keys = {(d["reference_doctype"], d["reference_docname"]) for d in docs_data}
		for cascade_doctype, cascade_field in DEAL_CASCADE_DOCTYPES:
			if not frappe.db.exists("DocType", cascade_doctype):
				continue

			for row_name in frappe.get_all(
				cascade_doctype, filters={cascade_field: docname}, pluck="name"
			):
				key = (cascade_doctype, row_name)
				if key in existing_keys:
					continue

				try:
					row_doc = frappe.get_doc(cascade_doctype, row_name)
				except (frappe.DoesNotExistError, frappe.ValidationError):
					continue

				docs_data.append(
					{
						"doc": cascade_doctype,
						"title": row_doc.get("title") or row_name,
						"reference_docname": row_name,
						"reference_doctype": cascade_doctype,
					}
				)
				existing_keys.add(key)

	return docs_data


# Doctype'y Volteo linkujace CRM Deal przez wlasne pole Link "deal" —
# generyczny mechanizm reference_doctype/reference_docname ich nie zna,
# wiec kaskada musi byc jawna.
DEAL_CASCADE_DOCTYPES = [
	# Volteo Notatka wchodzi PIERWSZY: moze linkowac Volteo Kredyt (pole
	# `kredyt`), wiec musi zostac skasowana przed nim, zeby nie utknac na
	# LinkExistsError w polowie kaskady (odlacz_kredyt w crm.api.notatki
	# jest zabezpieczeniem dla usuniecia POJEDYNCZEGO formularza kredytowego
	# poza kaskada calej szansy, nie dla tej sciezki).
	("Volteo Notatka", "deal"),
	# Volteo Notatka Prywatna (issue #213, admin-only, crm.api.notatki.*): nie
	# linkuje zaden inny doctype kaskady (tylko pole "deal"), wiec pozycja w
	# tej liscie nie jest load-bearing jak przy Volteo Notatka powyzej -- tuz
	# obok niej wylacznie dla czytelnosci (dwa doktypy notatek razem). Kasacja
	# idzie z ignore_permissions=True w _usun_jeden() ponizej, wiec backoffice
	# (ops#183, zero DocPerm na tym doctype) moze mimo to skasowac caly dom
	# kaskadowo razem z szansa.
	("Volteo Notatka Prywatna", "deal"),
	("Volteo Umowa", "deal"),
	("Volteo Kredyt", "deal"),
	("Volteo Audyt", "deal"),
	("Volteo Audyt CP", "deal"),
	("Volteo Faktura", "deal"),
	("Volteo Montaz Update", "deal"),
	("Volteo Trify Update", "deal"),
	("Volteo Oferta", "deal"),
	("Volteo CP Oferta", "deal"),
]
# AUTENTI_STATUSY_BLOKADY i OFERTA_STATUSY_BLOKADY mieszkaja teraz w
# crm.volteo_usuwanie (frappe-free, testowalne), importowane wyzej i
# zostawione tu importowalne pod dawnymi nazwami dla wstecznej zgodnosci.
CONTACT_UNLINK_LINK_FIELDS = [("Volteo Oferta", "contact")]


def remove_doc_link(doctype, docname):
	if not doctype or not docname:
		return

	try:
		linked_doc_data = frappe.get_doc(doctype, docname)
		if doctype == "CRM Notification":
			delete_notification_type = {
				"notification_type_doctype": "",
				"notification_type_doc": "",
			}
			delete_references = {
				"reference_doctype": "",
				"reference_name": "",
			}
			if linked_doc_data.get("notification_type_doctype") == linked_doc_data.get("reference_doctype"):
				delete_references.update(delete_notification_type)

			linked_doc_data.update(delete_references)
		else:
			linked_doc_data.update(
				{
					"reference_doctype": "",
					"reference_docname": "",
				}
			)
		linked_doc_data.save(ignore_permissions=True)
	except (frappe.DoesNotExistError, frappe.ValidationError):
		pass


def remove_contact_link(doctype, docname):
	if not doctype or not docname:
		return

	try:
		linked_doc_data = frappe.get_doc(doctype, docname)
		linked_doc_data.update(
			{
				"contact": None,
				"contacts": [],
			}
		)
		linked_doc_data.save(ignore_permissions=True)
	except (frappe.DoesNotExistError, frappe.ValidationError):
		pass


@frappe.whitelist()
def remove_linked_doc_reference(items: str | list, remove_contact: bool = False, delete: bool = False):
	if isinstance(items, str):
		items = frappe.parse_json(items)

	for item in items:
		if not item.get("doctype") or not item.get("docname"):
			continue

		if not frappe.has_permission(item["doctype"], "write", item["docname"]):
			continue

		try:
			if remove_contact:
				remove_contact_link(item["doctype"], item["docname"])
			else:
				remove_doc_link(item["doctype"], item["docname"])
		except (frappe.DoesNotExistError, frappe.ValidationError):
			# Skip if document doesn't exist or has validation errors
			continue

		if delete:
			if item["doctype"] == "Address":
				# Contact.address jest polem Link do Address: bez zdjecia tego
				# odwolania delete_doc konczy sie LinkExistsError.
				for contact in frappe.get_all("Contact", filters={"address": item["docname"]}, pluck="name"):
					frappe.db.set_value("Contact", contact, "address", None, update_modified=False)
			try:
				frappe.delete_doc(item["doctype"], item["docname"])
			except frappe.DoesNotExistError:
				continue
			# Inny blad (np. LinkExistsError) celowo wychodzi do klienta: wczesniej
			# byl polykany, wiec modal "usun lub odlacz" wracal w kolko bez skutku.

	return "success"


def _bezpiecznik_kaskady(deal_name: str) -> str | None:
	"""Blokuje usuniecie CRM Deal, jesli ktorys powiazany dokument Volteo ma
	juz status podpisu (Autenti / Oferta), albo jest audytem zastrzezonym
	dla administratora (Volteo Audyt CP / Volteo Audyt zatwierdzony):
	usuniecie kaskadowe skasowaloby prawnie wiazacy dokument, albo obeszloby
	`delete_guard` / Server Script guard tych dwoch audytow (patrz
	`_usun_jeden`, ktore usuwa wiersze kaskady z `ignore_permissions=True`,
	wiec sam DocPerm ich juz nie zatrzyma). Reguly i teksty komunikatow
	mieszkaja w `crm.volteo_usuwanie.powod_blokady_kaskady`; tu tylko
	zbieramy wiersze, w tej samej kolejnosci co `DEAL_CASCADE_DOCTYPES`
	(pierwszy pasujacy wiersz wygrywa)."""
	from crm.permissions.delete_lockdown import is_delete_admin
	from crm.volteo_usuwanie import powod_blokady_kaskady

	wiersze = []
	for cascade_doctype, cascade_field in DEAL_CASCADE_DOCTYPES:
		if not frappe.db.exists("DocType", cascade_doctype):
			continue

		if cascade_doctype == "Volteo Audyt CP":
			for row_name in frappe.get_all(
				cascade_doctype, filters={cascade_field: deal_name}, pluck="name"
			):
				wiersze.append((cascade_doctype, row_name, None))
			continue

		meta = frappe.get_meta(cascade_doctype)
		status_field = None
		if cascade_doctype in ("Volteo Umowa", "Volteo Kredyt") and meta.has_field("autenti_status"):
			status_field = "autenti_status"
		elif cascade_doctype in ("Volteo Oferta", "Volteo Audyt") and meta.has_field("status"):
			status_field = "status"

		if not status_field:
			continue

		rows = frappe.get_all(cascade_doctype, filters={cascade_field: deal_name}, fields=["name", status_field])
		for row in rows:
			wiersze.append((cascade_doctype, row.name, row.get(status_field)))

	return powod_blokady_kaskady(wiersze, is_delete_admin(frappe.session.user))


def _usun_jeden(doctype: str, name: str, delete_linked: bool) -> None:
	"""Usuwa jeden dokument wraz z powiazaniami. Rzuca wyjatek na kazdym
	niepowodzeniu — wywolujacy (delete_bulk_docs) lapie go per-rekord."""
	if not frappe.has_permission(doctype, "delete", name):
		frappe.throw(_("Brak uprawnień do usunięcia tego rekordu."), frappe.PermissionError)

	if doctype == "CRM Deal":
		powod = _bezpiecznik_kaskady(name)
		if powod:
			frappe.throw(powod, frappe.ValidationError)

		for cascade_doctype, cascade_field in DEAL_CASCADE_DOCTYPES:
			if not frappe.db.exists("DocType", cascade_doctype):
				continue
			for row_name in frappe.get_all(cascade_doctype, filters={cascade_field: name}, pluck="name"):
				# ignore_permissions=True: autoryzacja juz sprawdzona wyzej
				# (has_permission "delete" na szansie-rodzicu, na poczatku tej
				# funkcji), a kazdy wiersz kaskady nalezy WYLACZNIE do tej
				# jednej szansy (filtr po cascade_field), bez tego backoffice
				# (delete=0 na np. Volteo Faktura / Volteo Montaz Update /
				# Volteo Trify Update, tylko read na Volteo Oferta / Volteo CP
				# Oferta) dostawalby PermissionError w polowie kaskady. Flaga
				# NIE wylacza on_trash, kontroli linkow ani kasowania plikow
				# zalacznika (`frappe/model/delete_doc.py`), te dwa strazniki
				# (Volteo Audyt CP, Volteo Audyt zatwierdzony) nadal dzialaja:
				# `_bezpiecznik_kaskady` wyzej daje ten sam werdykt wczesniej,
				# z jednolitym komunikatem.
				frappe.delete_doc(cascade_doctype, row_name, ignore_permissions=True)

		linked_docs = get_linked_docs_of_document("CRM Deal", name)
		for linked_doc in linked_docs:
			if not linked_doc.get("reference_doctype") or not linked_doc.get("reference_docname"):
				continue

			remove_linked_doc_reference(
				[
					{
						"doctype": linked_doc["reference_doctype"],
						"docname": linked_doc["reference_docname"],
					}
				],
				remove_contact=False,
				delete=delete_linked,
			)

		frappe.delete_doc("CRM Deal", name)

	elif doctype == "Contact":
		# Wpierw celowane odlinkowanie: tylko wiersze/dealy DOTYCZACE tego
		# kontaktu, nie remove_contact_link (ktory czysci CALA tabele
		# "contacts" dokumentu, wliczajac innych kontaktow).
		child_deal_names = frappe.get_all(
			"CRM Contacts",
			filters={"contact": name, "parenttype": "CRM Deal"},
			pluck="parent",
			distinct=True,
		)
		direct_deal_names = frappe.get_all("CRM Deal", filters={"contact": name}, pluck="name")
		affected_deals = set(child_deal_names) | set(direct_deal_names)

		for deal_name in affected_deals:
			deal_doc = frappe.get_doc("CRM Deal", deal_name)
			deal_doc.contacts = [row for row in deal_doc.contacts if row.contact != name]
			if deal_doc.get("contact") == name:
				deal_doc.contact = None
			deal_doc.save(ignore_permissions=True)

		for cascade_doctype, cascade_field in CONTACT_UNLINK_LINK_FIELDS:
			if not frappe.db.exists("DocType", cascade_doctype):
				continue
			for row_name in frappe.get_all(cascade_doctype, filters={cascade_field: name}, pluck="name"):
				frappe.db.set_value(cascade_doctype, row_name, cascade_field, None)

		# Adresy linkuja kontakt przez child table Dynamic Link — usun tylko
		# wiersze tego kontaktu; osierocony adres (bez zadnych pozostalych
		# linkow) usun w calosci.
		adresy = frappe.get_all(
			"Dynamic Link",
			filters={"link_doctype": "Contact", "link_name": name, "parenttype": "Address"},
			pluck="parent",
			distinct=True,
		)
		osierocone_adresy = []
		for adres_name in adresy:
			adres_doc = frappe.get_doc("Address", adres_name)
			pozostale = [
				row for row in adres_doc.links
				if not (row.link_doctype == "Contact" and row.link_name == name)
			]
			adres_doc.links = pozostale
			adres_doc.save(ignore_permissions=True)
			if not pozostale:
				osierocone_adresy.append(adres_name)

		# Generyczna sciezka dla reszty (Task/Note/itp.) — wykluczamy CRM
		# Deal, bo obsluzylismy go wyzej celowo (remove_contact_link
		# wyczyscilby CALA tabele "contacts", nie tylko ten wiersz).
		linked_docs = get_linked_docs_of_document("Contact", name)
		linked_docs = [d for d in linked_docs if d.get("reference_doctype") != "CRM Deal"]
		for linked_doc in linked_docs:
			if not linked_doc.get("reference_doctype") or not linked_doc.get("reference_docname"):
				continue

			remove_linked_doc_reference(
				[
					{
						"doctype": linked_doc["reference_doctype"],
						"docname": linked_doc["reference_docname"],
					}
				],
				remove_contact=True,
				delete=delete_linked,
			)

		frappe.delete_doc("Contact", name)

		# Dopiero po skasowaniu kontaktu nic juz nie linkuje osieroconych
		# adresow — usuwamy je teraz, zeby uniknac LinkExistsError z
		# jeszcze zywego Contact.address.
		for adres_name in osierocone_adresy:
			frappe.delete_doc("Address", adres_name)

	else:
		linked_docs = get_linked_docs_of_document(doctype, str(name))
		for linked_doc in linked_docs:
			if not linked_doc.get("reference_doctype") or not linked_doc.get("reference_docname"):
				continue

			remove_linked_doc_reference(
				[
					{
						"doctype": linked_doc["reference_doctype"],
						"docname": linked_doc["reference_docname"],
					}
				],
				remove_contact=False,
				delete=delete_linked,
			)

		frappe.delete_doc(doctype, name)


@frappe.whitelist()
def delete_bulk_docs(doctype: str, items: str | list, delete_linked: bool = False):
	if not doctype:
		frappe.throw(_("Doctype is required"))

	if not items:
		frappe.throw(_("Items are required"))

	items = frappe.parse_json(items)
	if not isinstance(items, list):
		frappe.throw(_("Items must be a list"))

	if len(items) > 200:
		frappe.throw(_("Za dużo rekordów naraz (limit 200)."))

	deleted = []
	failed = []

	for idx, name in enumerate(items):
		savepoint = f"bulk_del_{idx}"
		frappe.db.savepoint(savepoint)
		try:
			if not frappe.db.exists(doctype, name):
				# Cel juz osiagniety — rekordu i tak nie ma.
				deleted.append(name)
				continue

			_usun_jeden(doctype, name, delete_linked)
			deleted.append(name)
		except frappe.DoesNotExistError:
			deleted.append(name)
		except frappe.PermissionError:
			frappe.db.rollback(save_point=savepoint)
			frappe.clear_messages()
			failed.append({"name": name, "reason": "Brak uprawnień do usunięcia tego rekordu."})
		except frappe.LinkExistsError:
			frappe.db.rollback(save_point=savepoint)
			frappe.clear_messages()
			failed.append(
				{
					"name": name,
					"reason": (
						"Rekord jest powiązany z innymi dokumentami, których nie można "
						"automatycznie usunąć."
					),
				}
			)
		except frappe.ValidationError as e:
			frappe.db.rollback(save_point=savepoint)
			frappe.clear_messages()
			reason = e.args[0] if e.args else str(e)
			failed.append({"name": name, "reason": str(reason)})
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			frappe.clear_messages()
			frappe.log_error(frappe.get_traceback(), "Bulk Delete Error")
			failed.append({"name": name, "reason": "Nieoczekiwany błąd, szczegóły w logu serwera."})

	# Bezpiecznik: gwarantuje czysta koperte HTTP niezaleznie od tego, ktore
	# galezie wyzej sie wykonaly (np. msgprint z frappe.get_doc przy
	# DoesNotExistError albo z udanej kaskady nie powinien wyciec jako
	# _server_messages przy odpowiedzi 200).
	frappe.clear_messages()

	return {"total": len(items), "deleted": deleted, "failed": failed}


@frappe.whitelist()
def pola_dozwolone(doctype: str) -> list[str]:
	"""Posortowana lista nazw pol doctype'u dostepnych BIEZACEMU uzytkownikowi
	do odczytu (permlevel), do filtrowania listy pol oferowanych w oknie
	"Kolumny" po stronie frontu (`ColumnSettings.vue`).

	Zanim ten endpoint powstal, `ColumnSettings.vue` budowal liste "Dodaj
	kolumne" z `getMeta(doctype).getFields()`, ktore wywoluje rdzeniowe
	`frappe.desk.form.load.getdoctype` i zwraca WSZYSTKIE pola doctype'u,
	takze permlevel > 0 (np. "Przypisany CC" na `CRM Lead`, pola
	kosztow/prowizji na `CRM Deal`). Handlowiec (`Volteo D2D Sales`) mogl
	wiec dodac taka kolumne, po czym `get_data` w tym module i tak wycinal
	jej dane przez `_odfiltruj_niedozwolone_kolumny` (issue #117): kolumna
	zostawala pusta zamiast wcale sie nie pojawic. Ten endpoint zwraca
	dokladnie ten sam zbior nazw, ktory `_odfiltruj_niedozwolone_kolumny`
	uzywa do wycinania kolumn w `get_data`
	(`_pola_listy_dozwolone`), zeby lista
	"Dodaj kolumne" byla spojna z tym, co faktycznie trafi do danych.
	"""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Brak uprawnień"), frappe.PermissionError)

	return sorted(_pola_listy_dozwolone(doctype))
