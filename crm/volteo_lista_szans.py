# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Blokada filtrów/sortowania/grupowania po polach bez uprawnień odczytu (permlevel).

Frappe blokuje sortowanie i grupowanie po polach permlevel > 0
(`validate_fieldlevel_permissions_for_sort`, `frappe/model/db_query.py:1545`) i
bezpośredni odczyt takich pól przez `get_permitted_fields`, ale NIE filtrowanie —
`frappe.desk.reportview.validate_filters` sprawdza tylko, czy pole istnieje w
doctype, nie czy wolno je odczytać. Bez tej bramki handlowiec (`Volteo D2D
Sales`) mógłby np. filtrem `custom_koszty_zysk_plan > 0` odczytać zysk i
prowizje każdej szansy mimo że pole ma permlevel 2 i nie jest mu udostępnione
do odczytu wprost.

Moduł celowo nie importuje ``frappe`` — to jedyny sposób, żeby dało się go
przetestować lokalnie (na tej maszynie ``frappe`` nie jest instalowalny, więc
reszta backendu ma wyłącznie bramkę składniową). Sam zbiór "dozwolonych pól"
(wynik `frappe.model.get_permitted_fields`) liczy wywołujący (`crm/api/doc.py`)
i przekazuje tutaj — ten moduł tylko porównuje klucze filtra z tym zbiorem.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, timedelta

from crm.volteo_leady_import import KOLEJNOSC_PRODUKTOW, KOLEJNOSC_PRODUKTOW_PROCESU

# Pola zawsze dozwolone do filtrowania/sortowania/grupowania, niezaleznie od
# tego, co zwroci `get_permitted_fields` dla danego doctype'u — bezpiecznik
# uzywany przez `crm.api.doc._pola_dozwolone` (ops#79). Trzy ostatnie pozycje
# (`parent`, `parenttype`, `parentfield`) to `frappe.model.child_table_fields`
# — dopisane w ops#80 follow-up, bo dla TABELI PODRZEDNEJ wywolanej BEZ
# `parenttype` (np. `frappe.client.get_list` na `Volteo Zestaw Item` bez
# przekazania parenttype do `get_permitted_fields`) rdzen zwraca WYLACZNIE
# `default_fields` (7 pol) — bez `parent`/`parenttype`/`parentfield` i bez
# ktoregokolwiek DocFielda wiersza — wiec filtr `{parenttype: ..., parent:
# ...}` uzywany przez kazdy odczyt tabeli podrzednej (np. `ZestawTab.vue`)
# byl odrzucany jako "niedozwolony". Ten modul jest celowo frappe-free (patrz
# docstring modulu), wiec te trzy nazwy sa tu zapisane literalnie jako
# backstop; `crm.api.doc` dodatkowo dokleja `frappe.model.child_table_fields`
# wprost z frameworka, gdyby go kiedys przemianowano.
POLA_ZAWSZE_DOZWOLONE: frozenset[str] = frozenset(
	{
		"name",
		"owner",
		"creation",
		"modified",
		"modified_by",
		"docstatus",
		"idx",
		"_assign",
		"_liked_by",
		"_comments",
		"_user_tags",
		"parent",
		"parenttype",
		"parentfield",
	}
)

# Allowlisty sortowania i filtrow listy szans (ops#81). Kazda krotka to
# `(fieldname, etykieta)`; `etykieta is None` oznacza "wez etykiete ze
# standardowej listy pol albo z meta doctype'u przez `_()`" (Property Settery
# nadaja wtedy polskie nazwy: "Klient", "Doradca", "Telefon", "Mail",
# "Miejscowosc", "Kod pocztowy", "Wojewodztwo", "Kwota brutto", "Data
# zamkniecia"). Kolejnosc krotek to kolejnosc prezentacji w UI — konsumowana
# przez `CRMDeal.volteo_sort_fields()` / `volteo_filter_fields()`
# (`crm/fcrm/doctype/crm_deal/crm_deal.py`), `crm.api.doc.sort_options` /
# `get_filterable_fields`, oraz przez skrypt ops `crm-lista-szans-filtry.py`
# (normalizuje pary do samych fieldnames).
SORT_FIELDS_DEAL: tuple[tuple[str, str | None], ...] = (
	("modified", "Ostatnia zmiana"),
	("creation", "Data utworzenia"),
	("custom_etap_nr", "Etap"),
	("lead_name", None),
	("deal_owner", None),
	("deal_value", None),
	("custom_rodzaj_umowy", None),
	("custom_install_postal_code", None),
	("custom_rozliczenie_status", "Rozliczenie"),
	("custom_rozliczenie_ostatnia_wyplata", "Ostatnia wypłata"),
	("custom_rozliczenie_do_wyplaty", "Do wypłaty (PLN)"),
	("custom_rozliczenie_wyplacono", "Wypłacono (PLN)"),
	("custom_rozliczenie_licznik", "Rozliczenie: licznik"),
)

FILTER_FIELDS_DEAL: tuple[tuple[str, str | None], ...] = (
	("custom_rodzaj_umowy", None),
	("status", "Etap"),
	("deal_owner", None),
	("lead_name", None),
	("mobile_no", None),
	("email", None),
	("custom_install_city", None),
	("custom_install_postal_code", None),
	("custom_voivodeship", None),
	("deal_value", None),
	("modified", "Ostatnia zmiana"),
	("creation", "Data utworzenia"),
	("closed_date", None),
	("_assign", "Przypisano do"),
	("custom_rozliczenie_status", "Rozliczenie"),
	("custom_rozliczenie_ostatnia_wyplata", "Ostatnia wypłata"),
	("custom_rozliczenie_do_wyplaty", "Do wypłaty (PLN)"),
	("custom_rozliczenie_wyplacono", "Wypłacono (PLN)"),
	("custom_rozliczenie_licznik", "Rozliczenie: licznik"),
	("custom_rozliczenie_odbiorcy", "Rozliczenie: odbiorcy"),
)

# Allowlisty sortowania i filtrow listy leadow (ops#94), ten sam ksztalt i te
# same konsumenty jak SORT_FIELDS_DEAL / FILTER_FIELDS_DEAL wyzej:
# `CRMLead.volteo_sort_fields()` / `volteo_filter_fields()`
# (`crm/fcrm/doctype/crm_lead/crm_lead.py`), `crm.api.doc.sort_options` /
# `get_filterable_fields`, oraz skrypt ops `crm-lista-leadow.py`. Kolejnosc
# krotek to kolejnosc prezentacji w UI, etykiety nadpisane tam, gdzie kolumna
# listy leadow (ops#94) uzywa innej nazwy niz standardowa etykieta pola.
# `email` jest CELOWO poza obiema listami: ops#94 przenosi liste leadow z
# modelu "email-first" (B2B) na "telefon-first" (B2C/D2D, patrz "Bez
# e-maila" w kolumnach), wiec filtr/sort po mailu nie jest oferowany tu tak
# samo jak nie jest kolumna.
SORT_FIELDS_LEAD: tuple[tuple[str, str | None], ...] = (
	("modified", "Ostatnia zmiana"),
	("creation", "Data utworzenia"),
	("status", "Status CC"),
	("lead_name", "Klient"),
	("lead_owner", "Przypisany handlowiec"),
	("custom_cc", "Przypisany CC"),
	("custom_czas_do_kontaktu", "Czas do pierwszego kontaktu"),
	("custom_proby_kontaktu", "Próby kontaktu"),
	("custom_kolejny_kontakt", "Kolejny kontakt"),
	("custom_termin_spotkania", "Termin spotkania"),
)

FILTER_FIELDS_LEAD: tuple[tuple[str, str | None], ...] = (
	("status", "Status CC"),
	("custom_status_handlowy", None),
	("custom_wymaga_uwagi", "Wymaga uwagi"),
	("custom_cc", "Przypisany CC"),
	("custom_czas_do_kontaktu", "Czas do pierwszego kontaktu"),
	("custom_proby_kontaktu", "Próby kontaktu"),
	("lead_owner", "Przypisany handlowiec"),
	("lead_name", "Klient"),
	("mobile_no", "Telefon"),
	("custom_zasady_dotacji", "Zasady rozliczeń"),
	("custom_posiadane_produkty", "Obecne produkty"),
	("custom_produkt_procesu", "Produkt w procesie"),
	("custom_install_address", "Ulica"),
	("custom_nr_domu", "Nr domu"),
	("custom_install_postal_code", "Kod pocztowy"),
	("custom_install_city", "Miejscowość"),
	("custom_voivodeship", None),
	("custom_powiat", None),
	("custom_status_zrodla", "Status źródła"),
	("custom_import_source", "Źródło"),
	("custom_kolejny_kontakt", "Kolejny kontakt"),
	("custom_termin_spotkania", "Termin spotkania"),
	("modified", "Ostatnia zmiana"),
	("creation", "Data utworzenia"),
	("_assign", "Przypisano do"),
	("custom_geo_dokladnosc", "Dokładność geokodu"),
)


def niedozwolone_klucze_filtrow(
	filters: Mapping[str, object] | Sequence[object] | None,
	permitted: Iterable[str],
	doctype: str | None = None,
) -> list[object]:
	"""Zwraca listę kluczy pól z `filters`, których nie ma w zbiorze `permitted`.

	`filters` może być:
	  - `dict`: `{fieldname: wartość}` albo `{fieldname: [operator, wartość]}`.
	    Kluczem jest bezpośrednio nazwa pola;
	  - listą/krotką trójek `[fieldname, operator, wartość]` (rdzeń Frappe
	    dokłada tu domyślnie filtrowany `doctype`) albo list o 4 LUB WIĘCEJ
	    elementach, `[doctype, fieldname, operator, wartość, ...]`. Nazwa
	    pola to odpowiednio pierwszy albo DRUGI element. To dokładnie sposób,
	    w jaki rdzeń rozpoznaje kształt filtra (`frappe.utils.data.get_filter`,
	    zweryfikowane w kontenerze): `len(f) == 3` dokleja doctype z przodu,
	    `len(f) > 4` OBCINA do pierwszych 4 elementów, `len(f) == 4` bierze
	    wprost. W obu ostatnich przypadkach nazwa pola to zawsze `f[1]`.
	    Desk (`/app`) wysyła filtry list-view jako piątki
	    `[doctype, fieldname, operator, wartość, hidden]`. To właśnie ten
	    piąty element ("hidden", bool) sprawiał, że starsza wersja tej
	    funkcji (sprawdzająca tylko długości 3 i 4) traktowała całą piątkę
	    jako nieznany kształt i odrzucała KAŻDY filtr Desk, w tym zwykłe
	    `["CRM Lead", "converted", "=", 0, False]` na polu bez permlevel;
	  - listą zagnieżdżonych `dict`-ów (rzadziej spotykane, ale obsługiwane
	    tak samo jak `dict` główny).

	Klucz nie będący `str`, klucz zawierający kropkę (dostęp przez join do
	powiązanego doctype'u, np. `"user.email"`) albo wpis o nieoczekiwanym
	kształcie (nie 3 ani 4-lub-więcej elementów, np. 0/1/2, rdzeń sam by to
	odrzucił jako niepoprawny filtr) jest zawsze traktowany jako niedozwolony,
	niezależnie od `permitted`. Nie da się bezpiecznie wywnioskować, że nie
	omija to ograniczenia permlevel.

	`doctype` (opcjonalnie, domyślnie `None`): nazwa filtrowanego doctype'u,
	używana WYŁĄCZNIE do rozpoznania wpisów 4-lub-więcej-elementowych, które
	wskazują INNY doctype niż `doctype` w elemencie [0], czyli filtr po polu
	dołączonym przez JOIN (np. tabela podrzędna) w widoku Report. Rdzeniowe
	`DatabaseQuery.append_table` sprawdza wtedy tylko podstawowe uprawnienie
	"read" do TEGO doctype'u jako całości, NIE permlevel konkretnego pola w
	nim, a ten moduł jest celowo frappe-free (patrz docstring modułu) i nie
	zna allowlisty pól tego drugiego doctype'u, więc nie da się bezpiecznie
	sprawdzić takiego wpisu wprost. Dlatego KAŻDY wpis, którego element [0]
	różni się od `doctype`, jest zawsze traktowany jako niedozwolony,
	niezależnie od tego, czy nazwa pola akurat pasuje do `permitted`. To
	świadomie bardziej restrykcyjne niż "sprawdź względem allowlisty
	wskazanego doctype'u" (druga opcja z brief ops#124): żadna znana ścieżka
	wywołania (SPA forka używa wyłącznie dict-ów i trójek, patrz docstring
	modułu i `crm/api/volteo_filtry_guard.py`) nigdy nie wysyła takich
	wpisów, więc to zawężenie niczego nie blokuje w praktyce. Blokuje
	wyłącznie hipotetyczny filtr Report View z JOIN-em po innym doctype,
	którego ten strażnik i tak nie potrafi bezpiecznie zweryfikować. Fail
	open na takim wpisie byłby luką: nazwa pola mogłaby przypadkiem pasować
	do `permitted` głównego doctype'u, a w rzeczywistości odnosić się do
	wrażliwego pola innego doctype'u o tej samej nazwie. Gdy `doctype` nie
	jest podany (domyślnie `None`, zachowanie sprzed ops#124), porównanie
	jest pomijane, sprawdzane jest wyłącznie pole, tak jak dotychczas.

	Nie mutuje żadnego z argumentów. Zwraca listę (nie zbiór) zachowującą
	kolejność pierwszego wystąpienia, bez duplikatów.
	"""
	if not filters:
		return []

	permitted_set = set(permitted)
	# Para (klucz, wymus_niedozwolony). `wymus_niedozwolony=True` omija
	# sprawdzenie wzgledem `permitted_set` i zawsze laduje w wyniku (patrz
	# akapit o `doctype` w docstringu wyzej).
	surowe_wpisy: list[tuple[object, bool]] = []

	if isinstance(filters, Mapping):
		surowe_wpisy.extend((klucz, False) for klucz in filters.keys())
	else:
		for wpis in filters:
			if isinstance(wpis, Mapping):
				surowe_wpisy.extend((klucz, False) for klucz in wpis.keys())
			elif isinstance(wpis, (list, tuple)) and len(wpis) == 3:
				surowe_wpisy.append((wpis[0], False))
			elif isinstance(wpis, (list, tuple)) and len(wpis) >= 4:
				# [doctype, fieldname, operator, wartosc, ...]. Nazwa pola to
				# zawsze f[1], niezaleznie od tego, ile elementow jest ZA
				# wartoscia (Desk dokleja piaty element "hidden"; rdzen i tak
				# obcina wszystko od piatego wzwyz, patrz get_filter powyzej).
				doctype_wpisu = wpis[0]
				wymus_niedozwolony = doctype is not None and doctype_wpisu != doctype
				surowe_wpisy.append((wpis[1], wymus_niedozwolony))
			else:
				# Ksztalt nieznany (0/1/2 elementy). Nie da sie bezpiecznie
				# wydobyc nazwy pola, traktujemy caly wpis jako niedozwolony
				# (domyslnie bezpiecznie).
				surowe_wpisy.append((wpis, False))

	niedozwolone: list[object] = []
	for klucz, wymus_niedozwolony in surowe_wpisy:
		if klucz in niedozwolone:
			continue
		if (
			wymus_niedozwolony
			or not isinstance(klucz, str)
			or "." in klucz
			or klucz not in permitted_set
		):
			niedozwolone.append(klucz)

	return niedozwolone


def podstaw_me(filters: Mapping[str, object], user: str) -> dict:
	"""Podstawia `user` za literal ``"@me"`` w wartościach `filters` (takze
	wewnatrz wzorca LIKE ``"%@me%"`` i wewnatrz list operatorow ``"in"``/
	``"not in"``, issue #214). Frappe-free rdzen wydzielony z
	``crm.api.doc._podstaw_me`` (issue #100 go tam wprowadzil, issue #214 go
	stad wyciaga) -- `crm.api.doc._podstaw_me` jest teraz cienkim
	wrapperem przekazujacym `frappe.session.user` jako `user`.

	Obslugiwane ksztalty wartosci filtra:
	  - skalar ``"@me"`` -> `user`;
	  - ``[operator, "@me"]`` -> ``[operator, user]`` (dowolny operator, np.
	    ``"="``);
	  - ``[operator, "%@me%"]`` (wzorzec operatora LIKE) -> ``[operator,
	    "%" + user + "%"]``;
	  - ``["in"/"not in", [...]]`` (issue #214: pola osob z wielokrotnym
	    wyborem, np. ``["in", ["@me", "jan@x.pl"]]``) -> kazdy element
	    rownowagi listy rowny ``"@me"`` zamieniany na `user`, kazdy element
	    rowny ``"%@me%"`` zamieniany na ``"%" + user + "%"`` -- rekurencyjnie,
	    wiec dzialą takze zagniezdzone ksztalty zlozone z wiecej niz jednym
	    poziomem listy.
	Wartosci bez literalu ``"@me"``/``"%@me%"`` w zadnej z powyzszych pozycji
	wracaja bez zmian.

	Zwraca NOWY dict i nie mutuje ani `filters`, ani zagniezdzonych list w
	jego wartosciach (coding-style.md: immutability) -- oryginalny kod w
	`get_data` mutowal listy w miejscu, co bylo nieszkodliwe dopoki jedynym
	wolajacym byl ten sam request; wspoldzielenie z `crm.api.volteo_leady.mapa`
	(drugi wolajacy `_podstaw_me`) usuwa to bezpieczne zalozenie."""
	wynik: dict = {}
	for pole, wartosc in filters.items():
		wynik[pole] = _podstaw_element_me(wartosc, user)
	return wynik


def _podstaw_element_me(wartosc: object, user: str) -> object:
	"""Podstawianie dla JEDNEGO elementu (wartosci filtra ALBO elementu
	zagniezdzonej listy) -- wydzielone z `podstaw_me`, zeby rekurencja w
	głąb list (`["in", ["@me", ...]]`) uzywala dokladnie tej samej reguly
	zamiany co poziom najwyzszy, bez duplikowania jej w dwoch miejscach."""
	if isinstance(wartosc, list):
		return [_podstaw_element_me(element, user) for element in wartosc]
	if wartosc == "@me":
		return user
	if wartosc == "%@me%":
		return "%" + user + "%"
	return wartosc


def podstaw_dzis(
	filters: Mapping[str, object],
	dzis: str,
	jutro: str,
	czy_datetime: Callable[[str], bool],
) -> dict:
	"""Podstawia literal ``"@dzis"`` w wartościach ``filters`` za dzisiejszą
	datę (``dzis``, format ``YYYY-MM-DD`` jak ``frappe.utils.nowdate()``, w
	strefie site). Analogiczne do ``crm.api.doc._podstaw_me`` dla ``"@me"``
	(issue #128, decyzja właściciela 2026-09-10, opcja B). Ten moduł jest
	frappe-free (patrz docstring modułu), więc ``crm.api.doc._podstaw_dzis``
	wylicza ``dzis``/``jutro`` (``frappe.utils.nowdate()`` /
	``add_days(nowdate(), 1)``) i funkcję sprawdzającą typ pola
	(``frappe.get_meta(doctype)``) i przekazuje je tutaj jako argumenty --
	ten moduł sam nie wie nic o meta doctype'u ani o dacie.

	Obsługiwane kształty wartości filtra (te same, które rozumie
	``frappe.utils.make_filter_tuple``):
	  - skalar ``"@dzis"`` -> ``dzis``;
	  - ``[operator, "@dzis"]`` -> ``[operator, dzis]``, chyba że ``operator``
	    to ``"<="`` na polu Datetime (patrz niżej);
	  - ``["between", [od, do]]`` -> każdy element wewnętrznej listy równy
	    ``"@dzis"`` zamieniany osobno (jeden, drugi albo oba);
	  - ``["in"/"not in", [...]]`` -> każdy element listy równy ``"@dzis"``
	    zamieniany.
	Wartości bez literału ``"@dzis"`` w żadnej z powyższych pozycji wracają
	bez zmian. Zwracany jest zawsze NOWY dict (immutability, patrz
	coding-style.md) i nowe listy tam, gdzie cokolwiek faktycznie się
	zmieniło -- reszta wartości (i sam obiekt filters) nie jest mutowana.

	Datetime + operator ``"<="``: ``"<=" @dzis`` na polu Datetime objąłby
	TYLKO północ (00:00:00) dnia dzisiejszego -- rekord z godziną 10:00
	zostałby odcięty. Zamiast tego operator zamieniany jest na ``"<"`` z
	wartością ``jutro`` (podaną przez wołającego, format ``YYYY-MM-DD``,
	``add_days(nowdate(), 1)``), co obejmuje cały dzień dzisiejszy do
	23:59:59.999... Pozostałe operatory (``">="``, ``">"``, ``"<"``,
	składniki ``"between"``, ``"in"``) na polu Datetime zostają z
	``dzis``/``jutro`` bez zmiany operatora -- ``">="`` poprawnie obejmuje
	cały dzień od północy. Operator ``"="`` na polu Datetime dopasuje
	praktycznie WYŁĄCZNIE rekord z czasem dokładnie ``00:00:00`` -- to znana,
	zaakceptowana niedoskonałość (patrz brief issue #128), celowo nie
	naprawiana tutaj.

	``czy_datetime(fieldname)`` decyduje, czy dane pole jest typu Datetime;
	wołający odpowiada za poprawność tej funkcji (w ``crm.api.doc`` to
	``frappe.get_meta(doctype).get_field(fieldname)``, z osobnym bezpiecznikiem
	dla pól standardowych bez własnego DocField, np. ``modified``/``creation``,
	które SĄ Datetime w rdzeniu mimo braku wpisu w ``meta.fields``)."""
	wynik: dict = {}
	for pole, wartosc in filters.items():
		wynik[pole] = _podstaw_wartosc_dzis(pole, wartosc, dzis, jutro, czy_datetime)
	return wynik


def _podstaw_wartosc_dzis(
	pole: str,
	wartosc: object,
	dzis: str,
	jutro: str,
	czy_datetime: Callable[[str], bool],
) -> object:
	"""Podstawianie dla JEDNEJ wartości filtra -- wydzielone z `podstaw_dzis`
	żeby ta funkcja została czytelną pętlą po `filters.items()`. Patrz
	docstring `podstaw_dzis` dla pełnego opisu obsługiwanych kształtów."""
	if wartosc == "@dzis":
		return dzis
	if not isinstance(wartosc, list) or len(wartosc) != 2:
		return wartosc

	operator, argument = wartosc
	operator_l = operator.lower() if isinstance(operator, str) else operator

	if operator_l in ("between", "in", "not in") and isinstance(argument, list):
		if "@dzis" not in argument:
			return wartosc
		nowy_argument = [dzis if element == "@dzis" else element for element in argument]
		return [operator, nowy_argument]

	if argument != "@dzis":
		return wartosc

	if operator_l == "<=" and czy_datetime(pole):
		return ["<", jutro]

	return [operator, dzis]


# Wzorce rozpoznajace "goly dzien" (np. "2026-09-25") albo "dzien o polnocy"
# (np. "2026-09-25 00:00:00", opcjonalnie z czescia ulamkowa samych zer, np.
# ".000000") -- uzywane przez `_dzien_z_wartosci_granicznej` nizej, jedyne
# miejsce, gdzie te wzorce sa stosowane.
_WZORZEC_DATA_BEZ_CZASU = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WZORZEC_DATA_O_POLNOCY = re.compile(r"^(\d{4}-\d{2}-\d{2}) 00:00:00(\.0+)?$")


# Operator UI "Jest w dniu" (ops#268): nie istnieje w Frappe, wiec
# `normalizuj_zakres_dnia` zamienia go na "between" [D, D] ZANIM filtr trafi
# do `frappe.get_list` (inaczej `make_filter_tuple` odrzuci nieznany operator).
OPERATOR_W_DNIU = "w dniu"


def _dzien_z_wartosci_granicznej(wartosc: object) -> str | None:
	"""Rozpoznaje `wartosc` jako "goly" dzien (``YYYY-MM-DD``) albo pelny
	znacznik czasu o polnocy TEGO dnia (``YYYY-MM-DD 00:00:00``, opcjonalnie
	z czescia ulamkowa zlozona wylacznie z zer, np. ``.000000``) -- w obu
	przypadkach zwraca dzien jako string w formacie ``YYYY-MM-DD``.

	Kazda inna wartosc -- godzina rozna od polnocy (np. "16:30:00"), zly
	format, wartosc nie bedaca stringiem -- daje `None`. To jest sygnal dla
	`_normalizuj_wartosc_zakresu_dnia` nizej, zeby zostawic cala wartosc
	filtra bez zmian: wyraznie podana godzina inna niz polnoc to swiadoma
	decyzja wywolujacego (np. "Jest przed 16:30"), ktorej ten issue nie
	dotyka (ops#220, brief: "a value with an explicit non-midnight time:
	unchanged")."""
	if not isinstance(wartosc, str):
		return None
	if _WZORZEC_DATA_BEZ_CZASU.match(wartosc):
		return wartosc
	dopasowanie = _WZORZEC_DATA_O_POLNOCY.match(wartosc)
	return dopasowanie.group(1) if dopasowanie else None


def _dzien_plus_jeden(dzien: str) -> str | None:
	"""`dzien` (``YYYY-MM-DD``) plus jeden dzien kalendarzowy, z poprawnym
	przejsciem przez koniec miesiaca/roku (`datetime.date`, stdlib --
	dokladnie dlatego ten modul jest frappe-free, zamiast `frappe.utils.
	add_days`, patrz docstring modulu). Niepoprawny dzien (np. "2026-13-45"
	-- `_WZORZEC_DATA_BEZ_CZASU`/`_WZORZEC_DATA_O_POLNOCY` sprawdzaja tylko
	KSZTALT cyfr, nie zakresy miesiaca/dnia) daje `None`, traktowane przez
	wywolujaca tak samo jak kazdy inny malformed string -- filtr zostaje bez
	zmian."""
	try:
		rozlozony = date.fromisoformat(dzien)
	except ValueError:
		return None
	return (rozlozony + timedelta(days=1)).isoformat()


def normalizuj_zakres_dnia(filters: Mapping[str, object], czy_datetime: Callable[[str], bool]) -> dict:
	"""Nadaje operatorom ``"<="``/``">"`` na polach Datetime semantyke "caly
	dzien" obiecywana przez ich etykiety UI ("Jest w dniu lub przed"/"Jest
	po", commit `4408db28`), zamiast domyslnego porownania Frappe do
	PUNKTU w czasie o polnocy (issue ops#220, decyzja wlasciciela: liczyc do
	konca wybranego dnia).

	Analogiczna do ``podstaw_dzis`` wyzej w tym module (ten sam modul
	frappe-free, ten sam wzorzec wstrzykiwania ``czy_datetime`` przez
	wywolujacego -- w produkcji ``crm.api.doc._normalizuj_zakres_dnia``) --
	w odroznieniu od niej, ``podstaw_dzis`` juz dzis obsluguje WYLACZNIE
	jeden operator (``"<="`` zamieniany na ``"<"`` + jutro) i WYLACZNIE dla
	literalu ``"@dzis"``. Ta funkcja dziala PO ``podstaw_dzis`` (wywolujaca
	odpowiada za kolejnosc) i obejmuje KAZDA wartosc dnia, nie tylko ``"@dzis"``
	-- goly dzien wpisany przez uzytkownika w filtrze (np. "2026-09-25") albo
	dzien o polnocy pozostawiony przez ``podstaw_dzis`` dla operatora
	``">"`` (ktory nie dostaje tam specjalnego traktowania, patrz jej
	docstring: "Pozostale operatory [...] na polu Datetime zostaja z
	dzis/jutro bez zmiany operatora").

	Reguly (pole musi byc Datetime wedlug `czy_datetime`, WARTOSC musi byc
	gola data ``YYYY-MM-DD`` albo pelny znacznik polnocy tego dnia -- patrz
	`_dzien_z_wartosci_granicznej`):
	  - ``["<=", D]`` -> ``["<", D+1]`` (do konca dnia D wlacznie);
	  - ``[">", D]`` -> ``[">=", D+1]`` (od poczatku NASTEPNEGO dnia -- to
	    samo co "po calym dniu D");
	  - ``["<", D]`` i ``[">=", D]`` -> bez zmian (juz poprawnie obejmuja
	    granice dnia od polnocy);
	  - ``["w dniu", D]`` -> ``["between", [D, D]]`` na polu Date ORAZ Datetime
	    (ops#268, "Jest w dniu"); pusta/zla wartosc -> bez zmian;
	  - pole Date (nie Datetime), inny operator (``"="``, ``"between"``,
	    ``"timespan"``, ``"in"``, ``"not in"``, ``"like"``...), wartosc nie
	    bedaca stringiem, string z WYRAZNA godzina inna niz polnoc, albo
	    zle uformowany string daty -- bez zmian.

	Operator rozpoznawany bez wzgledu na wielkosc liter (ten sam wzorzec co
	`_podstaw_wartosc_dzis` wyzej w tym module). Zwraca zawsze NOWY dict i
	nie mutuje `filters` ani zagniezdzonych list w jego wartosciach
	(coding-style.md: immutability) -- wartosci bez zmiany sa zwracane jako
	ta sama referencja, nowe listy budowane sa WYLACZNIE tam, gdzie reguła
	faktycznie cos zmienia."""
	wynik: dict = {}
	for pole, wartosc in filters.items():
		wynik[pole] = _normalizuj_wartosc_zakresu_dnia(pole, wartosc, czy_datetime)
	return wynik


def _normalizuj_wartosc_zakresu_dnia(
	pole: str, wartosc: object, czy_datetime: Callable[[str], bool]
) -> object:
	"""Normalizacja dla JEDNEJ wartosci filtra -- wydzielona z
	`normalizuj_zakres_dnia`, zeby ta funkcja zostala czytelna petla po
	`filters.items()` (ten sam wzorzec co `_podstaw_wartosc_dzis` wyzej).
	Patrz docstring `normalizuj_zakres_dnia` dla pelnego opisu regul."""
	if not isinstance(wartosc, list) or len(wartosc) != 2:
		return wartosc

	operator, argument = wartosc
	operator_l = operator.lower() if isinstance(operator, str) else operator

	if operator_l == OPERATOR_W_DNIU:
		# "Jest w dniu" dziala na Date i na Datetime, wiec bez bramki
		# `czy_datetime`: "between" [D, D] rdzen Frappe rozszerza do calego
		# dnia (00:00:00 .. 23:59:59.999999 dla Datetime).
		dzien_dnia = _dzien_z_wartosci_granicznej(argument)
		if dzien_dnia is None:
			return wartosc
		return ["between", [dzien_dnia, dzien_dnia]]

	if operator_l not in ("<=", ">"):
		return wartosc
	if not czy_datetime(pole):
		return wartosc

	dzien = _dzien_z_wartosci_granicznej(argument)
	if dzien is None:
		return wartosc

	nastepny_dzien = _dzien_plus_jeden(dzien)
	if nastepny_dzien is None:
		return wartosc

	if operator_l == "<=":
		return ["<", nastepny_dzien]
	return [">=", nastepny_dzien]


# Pola "produktow leada" (issue ops#150, decyzja wlasciciela 2026-09-16,
# model A+): pole Data zostaje nosnikiem (tokeny ze slownika w kanonicznej
# kolejnosci, zlaczone "+", bez wolnego tekstu), a prezentacja/edycja/
# filtrowanie dzialaja jak na zbiorze tagow. Kolejnosci importowane WPROST
# z `crm.volteo_leady_import` (jedyne zrodlo prawdy, ten modul ich NIE
# duplikuje) -- ten sam modul definiuje `_rozloz_tokeny`, ktora parsuje
# wolny tekst z arkusza importu do tego samego ksztaltu przy imporcie.
POLA_TAGOW_LEAD: dict[str, tuple[str, ...]] = {
	"custom_posiadane_produkty": KOLEJNOSC_PRODUKTOW,
	"custom_produkt_procesu": KOLEJNOSC_PRODUKTOW_PROCESU,
}
"""Mapa fieldname -> kanoniczna kolejnosc tokenow, dla obu pol "produktow
leada" na `CRM Lead`. Konsumowana przez `crm.api.doc._rozwin_filtry_tagow`
(rozwiniecie filtra na `name in [...]`) i `get_quick_filters`/
`get_filterable_fields` (dolozenie `options`/`volteo_tagi` do wyniku, zeby
front rozpoznal pole tagow bez duplikowania slownika w JS)."""


# Zrodla importu leada jako pole tagow z DYNAMICZNYM slownikiem (issue
# #217, decyzja wlasciciela 2026-10-01 "jesli bedziemy dodawali nowe
# zrodla, zeby nowe pojawilo sie do wyboru"): w odroznieniu od
# `POLA_TAGOW_LEAD` wyzej (slownik tokenow znany w kodzie), ten zbior to
# pola tagow, ktorych slownik NIE jest tu zapisany wprost -- wylicza go
# wywolujacy (`crm.api.doc._slownik_dynamicznego_pola_tagow`) z faktycznych
# wartosci w bazie (DISTINCT na kolumnie), zeby nowe zrodlo z kolejnego
# importu (np. "FB") pojawilo sie w filtrach samo, bez zmiany kodu.
#
# `custom_import_source` ma juz WLASNY staly kanon tokenow,
# `KOLEJNOSC_ZRODEL` w `crm.volteo_leady_import` -- swiadomie NIE uzyty
# tutaj. Ten kanon sluzy wylacznie do normalizacji KOLEJNOSCI tokenow w
# zapisywanej wartosci przy imporcie (`normalizuj_zrodlo`); slownik
# widoczny w filtrach ma z zalozenia rosnac wraz z danymi, wiec oparcie go
# o ta sama stala zaprzeczyloby calemu celowi tego issue.
POLA_TAGOW_LEAD_DYNAMICZNE: frozenset[str] = frozenset({"custom_import_source"})

# Suma POLA_TAGOW_LEAD (stale) i POLA_TAGOW_LEAD_DYNAMICZNE (dynamiczne) --
# jedyny zbior, ktorego powinien uzywac kod ROZPOZNAJACY, czy dane pole w
# ogole jest polem tagow (np. `crm.api.doc._rozwin_filtry_tagow`), w
# odroznieniu od kodu, ktoremu potrzebny jest sam slownik stale zapisany w
# kodzie (`POLA_TAGOW_LEAD` samo, bez dynamicznych).
WSZYSTKIE_POLA_TAGOW_LEAD: frozenset[str] = frozenset(POLA_TAGOW_LEAD) | POLA_TAGOW_LEAD_DYNAMICZNE


# Pola leada z wartosciami filtra pobieranymi z SERWERA, zawezonymi do
# aktywnego filtra ZALEZNEGO (issue #218, decyzja wlasciciela 2026-10-01
# "wielokrotny wybor we wszystkich filtrach"): w odroznieniu od
# POLA_TAGOW_LEAD/POLA_TAGOW_LEAD_DYNAMICZNE wyzej (jedno pole, jeden
# string zlaczony tokenami), kazde pole tutaj to zwykle, pojedyncze pole
# Data na CRM Lead (`custom_powiat`), ktorego katalog mozliwych wartosci
# jest zbyt duzy/zmienny, zeby doklejac go calkiem jako `options` przy
# kazdym odczycie get_quick_filters/get_filterable_fields (306 roznych
# powiatow na produkcji) -- zamiast tego front dostaje tu konfiguracje
# (`url`/`zalezy_od`/`parametr`), po ktorej QuickFilterCheckList.vue sam
# dociaga liste wartosci dopiero przy otwarciu popovera/paska, zawezona do
# aktualnego zaznaczenia pola `zalezy_od`.
#
# Mapa fieldname -> {"url": whitelisted API frontu, "zalezy_od": nazwa pola
# filtra, od ktorego zalezy zawezenie, "parametr": nazwa parametru tego
# API, do ktorego front pakuje rozpakowana wartosc filtra `zalezy_od"}.
# Front NIE zna "custom_powiat" ani URL-a na sztywno -- rozpoznaje pole po
# samej obecnosci klucza `volteo_wartosci` w odpowiedzi serwera (dolozonym
# przez `crm.api.doc._dolacz_wartosci_serwera_lead`, lustro
# `_dolacz_tagi_lead` powyzej), dokladnie tak samo jak `volteo_tagi`.
POLA_WARTOSCI_LEAD: dict[str, dict[str, str]] = {
	"custom_powiat": {
		"url": "crm.api.volteo_leady.powiaty_filtra",
		"zalezy_od": "custom_voivodeship",
		"parametr": "wojewodztwa",
	},
	# Kampania FB (ops#392): lista kampanii zawezana tym samym wojewodztwem co powiat.
	"custom_kampania_fb": {
		"url": "crm.api.volteo_leady.kampanie_fb_filtra",
		"zalezy_od": "custom_voivodeship",
		"parametr": "wojewodztwa",
	},
}
"""Mapa fieldname -> konfiguracja endpointu wartosci z serwera, dla pol
`CRM Lead` z wielokrotnym wyborem, ktorych katalog opcji pochodzi z
zapytania (nie ze statycznego slownika w kodzie). Konsumowana WYLACZNIE
przez `crm.api.doc._dolacz_wartosci_serwera_lead` -- ten modul sam nic nie
woła, jest frappe-free (patrz docstring modulu)."""


def rozloz_tokeny_dynamicznego_slownika(wartosci: Iterable[str | None]) -> list[str]:
	"""Rozbija surowe wartosci pola tagow o slowniku DYNAMICZNYM (np.
	DISTINCT `custom_import_source` z bazy -- jedna wartosc moze byc
	zlozeniem kilku tokenow zlaczonych "+", np. "ARG+SD") na POSORTOWANA
	alfabetycznie liste pojedynczych tokenow, bez duplikatow i bez pustych
	(`None`, pusty string, sam biale znaki -- przycinane przed sprawdzeniem
	dlugosci, tak jak `opcjeTagow` po stronie frontu rozbija analogiczny
	string zlaczony "\\n"). Uzywana przez
	`crm.api.doc._slownik_dynamicznego_pola_tagow`, ktora dostarcza
	`wartosci` (ten modul jest frappe-free, patrz docstring modulu, wiec
	sam nie odpytuje bazy).

	Nie mutuje `wartosci` (immutability, coding-style.md) -- zwraca zawsze
	NOWA liste."""
	tokeny: set[str] = set()
	for wartosc in wartosci:
		if not wartosc:
			continue
		for token in wartosc.split("+"):
			token = token.strip()
			if token:
				tokeny.add(token)
	return sorted(tokeny)


# Znaki, ktore w tokenie filtra tagow (dowolne pole z WSZYSTKIE_POLA_TAGOW_LEAD)
# psuja albo omijaja semantyke `wzory_tagu` (issue #217): "+" jest separatorem
# tokenow WEWNATRZ wartosci pola -- token zawierajacy "+" nigdy nie pasuje do
# zadnego z czterech wzorcow dokladnego dopasowania (bezuzyteczny, ale lepiej
# odrzucic go jawnie niz wyslac bezsensowne zapytanie), a "%" i "_" to
# wildcardy SQL LIKE -- token "%" dopasowalby KAZDA niepusta wartosc pola,
# token z "_" dopasowalby dowolny pojedynczy znak w tym miejscu. Przed tym
# issue zaden token nie byl tu w ogole sprawdzany: wartosc filtra trafiala do
# `wzory_tagu` wprost z wejscia wywolania -- nieszkodliwe dopoki jedynym
# zrodlem byl front (ktory zawsze wysyla tokeny ze znanego slownika), ale
# whitelisted API jest wolane tez bezposrednio, nie tylko z SPA forka.
_ZNAKI_NIEBEZPIECZNE_W_TOKENIE: frozenset[str] = frozenset({"+", "%", "_"})


def token_bezpieczny(token: object) -> bool:
	"""Prawda, gdy `token` jest stringiem niezawierajacym zadnego ze znakow
	`_ZNAKI_NIEBEZPIECZNE_W_TOKENIE` -- patrz jej docstring. Kazdy token nie
	bedacy stringiem (np. liczba, `None`, zagniezdzona lista) jest zawsze
	niebezpieczny (fail-closed): `wzory_tagu` oczekuje stringa, a wartosci
	spoza kontraktu nie da sie bezpiecznie ocenic."""
	return isinstance(token, str) and not any(
		znak in token for znak in _ZNAKI_NIEBEZPIECZNE_W_TOKENIE
	)


def tokeny_bezpieczne(tokeny: Iterable[object]) -> list[str]:
	"""Filtruje `tokeny` przez `token_bezpieczny`, zachowujac kolejnosc i
	duplikaty (odrzucenie duplikatow nie jest rola tej funkcji). Uzywana
	przez `crm.api.doc._rozwin_filtry_tagow` PRZED zbudowaniem wzorcow
	`wzory_tagu` z kazdego tokenu rozpoznanego przez `rozpoznaj_filtry_tagu`
	-- token odrzucony tutaj po prostu nie dokada zadnego warunku do
	zapytania (ciche pominiecie, nie blad calego filtra: reszta tokenow z
	tego samego wywolania zostaje rozpatrzona normalnie).

	Zwraca NOWA liste (immutability, coding-style.md)."""
	return [token for token in tokeny if token_bezpieczny(token)]


def wzory_tagu(pole: str, token: str) -> list[list]:
	"""Zwraca 4 warunki dokladnego dopasowania `token` wewnatrz pola `pole`
	zlaczonego "+" (np. `custom_posiadane_produkty` = "PV+ME+PC"):
	`[pole, "=", token]` (dokladnie jeden tag), `[pole, "like", "token+%"]`
	(pierwszy z wielu), `[pole, "like", "%+token"]` (ostatni z wielu),
	`[pole, "like", "%+token+%"]` (srodkowy z wielu). Cztery warunki naraz
	(uzyte jako `or_filters` przez wywolujacego) usuwaja hazard "PV" kontra
	"PVME": zaden z czterech wzorcow LIKE nie dopasuje wartosci "PVME" dla
	tokenu "PV", bo LIKE nie jest zakotwiczone w srodku tokenu bez
	sasiadujacego "+" -- patrz `TestWzoryTaguHazardPvPvme` w
	`crm.test_volteo_lista_szans` dla weryfikacji na konkretnych
	wartosciach.

	Odstepstwo od brzmienia briefu ops#150 (`wzory_tagu(token)` bez `pole`
	w podpisie funkcji, choc kazdy z czterech wzorow zaczyna sie od
	`pole`): funkcja MUSI znac nazwe pola, ktorego dotyczy, zeby moc
	obsluzyc oba pola tagow (`custom_posiadane_produkty` i
	`custom_produkt_procesu`) tym samym kodem -- `_rozwin_filtry_tagow`
	przetwarza kazde z nich osobno w jednej petli. Przyjeto `wzory_tagu(pole,
	token)` jako jedyna spojna interpretacje briefu; zgloszone w raporcie
	koncowym agenta jako swiadome doprecyzowanie, nie odstepstwo od
	zamierzonego zachowania.

	Zwraca NOWA liste przy kazdym wywolaniu (immutability, coding-style.md)."""
	return [
		[pole, "=", token],
		[pole, "like", f"{token}+%"],
		[pole, "like", f"%+{token}"],
		[pole, "like", f"%+{token}+%"],
	]


# Filtr zlozony "zawiera i nie zawiera" na jedno pole tagow (issue ops#173,
# scenariusz wlasciciela: ma PV, nie ma AUDYT ani ME, jednym wierszem
# filtra). Pseudo-operator w slocie 0 (porownanie bez wielkosci liter, jak
# "in"/"not in" powyzej), obiekt JSON w slocie 1 z opcjonalnymi kluczami
# "ma" (ma ktorykolwiek, OR) i "nie_ma" (nie ma zadnego):
#   {"custom_posiadane_produkty": ["volteo_tagi", {"ma": ["PV"], "nie_ma": ["AUDYT", "ME"]}]}
OPERATOR_TAGOW = "volteo_tagi"
KLUCZE_ZLOZONEGO_FILTRA_TAGOW = ("ma", "nie_ma")

# Mapa klucz zlozonego filtra -> rodzaj rozpoznania (ten sam slownik rodzajow
# co legacy `rozpoznaj_filtr_tagu`: "in" = ma ktorykolwiek, "not in" = nie ma
# zadnego). Kolejnosc krotki `KLUCZE_ZLOZONEGO_FILTRA_TAGOW` ustala kolejnosc
# wpisow w liscie zwracanej przez `rozpoznaj_filtry_tagu` dla ksztaltu
# zlozonego -- "ma" zawsze przed "nie_ma", gdy oba obecne.
_RODZAJ_KLUCZA_ZLOZONEGO = {"ma": "in", "nie_ma": "not in"}


def rozpoznaj_filtry_tagu(pole: str, wartosc: object) -> list[tuple[str, list[str]]] | None:
	"""Normalizuje wire format filtra na pole tagow (`pole` w
	`POLA_TAGOW_LEAD`) do LISTY par `(rodzaj, tokeny)` (liczba mnoga --
	zrodlo prawdy, `rozpoznaj_filtr_tagu` ponizej jest juz tylko sciezka
	zgodnosci wstecznej delegujaca tutaj):
	  - skalar `"PV"` albo `["=", "PV"]` -> `[("in", ["PV"])]` (ma tag PV);
	  - `["in", [...]]` -> `[("in", [...])]` (ma KTORYKOLWIEK z tokenow);
	  - `["not in", [...]]` -> `[("not in", [...])]` (nie ma ZADNEGO z
	    tokenow);
	  - `["volteo_tagi", {"ma": [...], "nie_ma": [...]}]` (issue ops#173,
	    porownanie tak jak pozostale, bez wzgledu na wielkosc liter) ->
	    do DWOCH wpisow, `("in", ma)` i `("not in", nie_ma)`, w tej
	    kolejnosci; strona z pusta lista (albo z brakujacym kluczem) jest
	    POMIJANA (nie dodaje wpisu -- "brak ograniczenia z tej strony");
	    obie puste/brakujace daje pusta liste `[]` ("klucz rozpoznany, brak
	    ograniczenia"). Nieznane klucze w obiekcie sa ignorowane (rezerwa
	    na przyszle np. "ma_wszystkie"). Wartosc pod "ma"/"nie_ma" nie
	    bedaca lista/krotka, sam obiekt nie bedacy dict, albo token nie
	    bedacy stringiem -> `None` dla CALEGO wywolania (filtr zostaje
	    nietkniety, jak dzis `like`).
	Kazdy inny ksztalt (`["like", ...]`, inny operator, `None`, cokolwiek
	nie bedace stringiem ani para `[operator, wartosc]`) zwraca `None` --
	sygnal dla wywolujacej `_rozwin_filtry_tagow`, zeby zostawic ten filtr
	BEZ ZMIAN (idzie dalej jak dzis, bez rozwiniecia na `name in [...]`).

	Operator rozpoznawany bez wzgledu na wielkosc liter (`"IN"`, `"Not In"`,
	`"VOLTEO_TAGI"` itd. -- ten sam wzorzec co `_podstaw_wartosc_dzis` wyzej
	w tym module). Nie mutuje `wartosc` (immutability): kazda zwracana
	lista tokenow jest zawsze NOWA lista (kopia), nie referencja do wejscia."""
	if isinstance(wartosc, str):
		return [("in", [wartosc])]

	if isinstance(wartosc, (list, tuple)) and len(wartosc) == 2:
		operator, argument = wartosc
		operator_l = operator.lower() if isinstance(operator, str) else operator

		if operator_l == "=" and isinstance(argument, str):
			return [("in", [argument])]
		if operator_l == "in" and isinstance(argument, (list, tuple)):
			return [("in", list(argument))]
		if operator_l == "not in" and isinstance(argument, (list, tuple)):
			return [("not in", list(argument))]
		if operator_l == OPERATOR_TAGOW:
			return _rozpoznaj_zlozony_filtr_tagow(argument)

	return None


def _rozpoznaj_zlozony_filtr_tagow(payload: object) -> list[tuple[str, list[str]]] | None:
	"""Rozpoznaje `payload` (slot 1 zlozonego filtra "volteo_tagi") jako
	liste do dwoch wpisow `("in", ma)` / `("not in", nie_ma)`. `payload`
	musi byc `dict` (inaczej `None`). Dla kazdego z dwoch znanych kluczy
	(`KLUCZE_ZLOZONEGO_FILTRA_TAGOW`, kolejnosc "ma" -> "nie_ma"):
	nieobecny klucz jest pomijany (brak ograniczenia z tej strony); obecny
	klucz musi byc lista/krotka samych stringow (inaczej `None` dla calego
	wywolania -- srodowisko nie probuje czesciowo ratowac zle uformowanego
	filtra); niepusta lista dokladana jest do wyniku jako nowa lista
	(immutability), pusta lista jest pomijana tak samo jak brak klucza.
	Nieznane klucze w `payload` sa po prostu ignorowane (rezerwa na
	przyszle rozszerzenia typu "ma_wszystkie")."""
	if not isinstance(payload, dict):
		return None

	wpisy: list[tuple[str, list[str]]] = []
	for klucz in KLUCZE_ZLOZONEGO_FILTRA_TAGOW:
		if klucz not in payload:
			continue
		tokeny = payload[klucz]
		if not isinstance(tokeny, (list, tuple)) or not all(isinstance(t, str) for t in tokeny):
			return None
		if tokeny:
			wpisy.append((_RODZAJ_KLUCZA_ZLOZONEGO[klucz], list(tokeny)))

	return wpisy


def rozpoznaj_filtr_tagu(pole: str, wartosc: object) -> tuple[str, list[str]] | None:
	"""LEGACY (issue ops#173): sciezka zgodnosci wstecznej dla wywolujacych,
	ktorzy nie potrzebuja zlozonego ksztaltu "ma"+"nie_ma" naraz -- zrodlem
	prawdy jest teraz `rozpoznaj_filtry_tagu` (liczba mnoga) powyzej, ta
	funkcja tylko deleguje i rozpakowuje. Zwraca pojedynczy wpis TYLKO gdy
	plural dal DOKLADNIE jeden wpis: skalar/`=`/`in`/`not in` (zawsze jeden
	wpis, w tym pusta lista tokenow dla `["in", []]`) oraz ksztalt zlozony
	z WYLACZNIE jedna strona niepusta ("ma" albo "nie_ma", nie oba). Kazdy
	inny wynik plural -- `None` (ksztalt nierozpoznany) ALBO lista o
	dlugosci 0 (zlozony z obu stron pustych) ALBO 2 (zlozony z obu stron
	niepustych, "wiecej niz jeden wpis" z briefu ops#173) -- daje `None`
	tutaj, sygnal dla wywolujacej, zeby zostawic filtr BEZ ZMIAN."""
	rozpoznane = rozpoznaj_filtry_tagu(pole, wartosc)
	if rozpoznane is None or len(rozpoznane) != 1:
		return None
	return rozpoznane[0]


def polacz_zbiory_nazw(
	dozwolone: list[set], wykluczone: list[set]
) -> tuple[str, list[str]] | None:
	"""Czysta algebra laczenia zbiorow nazw dokumentow z wielu filtrow tagow
	naraz (issue ops#173) -- dokladnie ten sam rachunek, ktory
	`crm.api.doc._rozwin_filtry_tagow` wykonywal wprost inline przed tym
	wydzieleniem: kazdy zbior w `dozwolone` to nazwy pasujace do JEDNEGO
	rozpoznanego warunku "ma" (lead musi pasowac do KAZDEGO z nich, wiec
	PRZECIECIE), kazdy zbior w `wykluczone` to nazwy pasujace do jednego
	warunku "nie ma" (lead nie moze pasowac do ZADNEGO, wiec SUMA
	odejmowana od przeciecia dozwolonych).

	  - `dozwolone` niepuste (przynajmniej jeden zbior, tresc zbioru moze
	    byc pusta) -> `("in", sorted(przeciecie(dozwolone) - suma(wykluczone)))`,
	    pusty wynik przeciecia daje wartownika `[""]` (pusty `in` w SQL
	    dopasowuje wszystko -- `[""]` bezpiecznie nie dopasowuje nic);
	  - `dozwolone` puste, `wykluczone` niepuste -> `("not in", sorted(suma(wykluczone)))`;
	  - `wykluczone` niepuste, ale suma jest pustym zbiorem (kazdy warunek
	    "nie ma" nie wykluczyl faktycznie zadnego dokumentu) -> `None`:
	    wykluczenie "niczego" nie jest faktycznym ograniczeniem, wiec
	    wolajacy ma wtedy NIE zostawiac po sobie sztucznego filtra;
	  - oba puste (brak jakiegokolwiek zbioru do polaczenia) -> `None`.

	Nie mutuje `dozwolone`/`wykluczone` (immutability, coding-style.md) --
	czyta je wylacznie, nie modyfikuje w miejscu."""
	if not dozwolone and not wykluczone:
		return None

	suma_wykluczonych = set.union(*wykluczone) if wykluczone else set()

	if dozwolone:
		przeciecie = set.intersection(*dozwolone) - suma_wykluczonych
		return ("in", sorted(przeciecie) if przeciecie else [""])

	if suma_wykluczonych:
		return ("not in", sorted(suma_wykluczonych))

	return None
