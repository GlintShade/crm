# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Wspólna, czysta logika śladów aktywności na szansie (`CRM Deal`).

Moduł celowo nie importuje ``frappe`` na poziomie modułu — precedens
``crm/volteo_naming.py`` i ``crm/volteo_pipeline.py``. To jedyny sposób, żeby
dało się go przetestować lokalnie (``frappe`` nie jest instalowalne na tej
maszynie, więc reszta backendu ma wyłącznie bramkę składniową `ruff`/
`py_compile`). Wyjątek: `zapisz_slad` robi `import frappe` lokalnie, w ciele
funkcji — to jedyne miejsce w pliku, które dotyka frameworka.

Ten moduł powstał, bo zakładka Aktywność na szansie gubiła ślady: Frappe
podaje tylko 10 najnowszych wersji, dotychczasowy czytnik
(`crm/api/activities.py:get_deal_activities`) czytał wyłącznie
`data["changed"][0]` (pierwszą zmianę z wersji, ignorując resztę),
`handle_multiple_versions` sklejał wpisy tego samego autora bez limitu
czasu, a komentarze `Info` (podzadania procesu) trafiały do
`docinfo.info_logs`, którego czytnik nie dotykał. Ten moduł niesie CAŁĄ
czystą logikę; pozostałe pozycje paczki (czytnik w `crm/api/activities.py`,
pisarze w `crm/api/*.py`) wyłącznie go konsumują — patrz ops#57.

Wszystkie funkcje są immutable: zwracają nowe struktury, nigdy nie mutują
argumentów wejściowych.
"""

import datetime
from collections.abc import Iterable

from crm.volteo_osd_dotacja import tekst_sladu_statusu
from crm.volteo_rozliczenie import ZNACZNIK_ROZLICZENIE as _ZNACZNIK_ROZLICZENIE
from crm.volteo_zestaw import ZNACZNIK_ZESTAW as _ZNACZNIK_ZESTAW

POLA_WLASNA_LINIA: tuple[str, ...] = (
	"status",
	"lost_reason",
	"lost_notes",
	"deal_owner",
	"organization",
	"custom_rodzaj_umowy",
	"custom_zasady_dotacji",
	"custom_narzut",
)
"""Pola `CRM Deal`, które zawsze dostają własną linię feedu (w tej kolejności), zamiast
wpadać do zbiorczego podsumowania — to one najbardziej interesują handlowca/backoffice."""

ZNACZNIK_KOSZTY = "[volteo:koszty]"
"""Znacznik wiodący tekstu śladu kosztów rzeczywistych — nigdy nie niesie kwot, ale sama
linia i tak jest widoczna wyłącznie dla ról administracyjnych (patrz `czy_widoczny`)."""

ZNACZNIK_ZESTAW = _ZNACZNIK_ZESTAW
"""Znacznik wiodący śladu ręcznej edycji zestawu i ceny szansy (ops#270), linia tylko
dla administracji; literał żyje w `crm/volteo_zestaw.py` (jedno źródło prawdy)."""

ZNACZNIK_ROZLICZENIE = _ZNACZNIK_ROZLICZENIE
"""Znacznik wiodący śladu rozliczeń prowizji (ops#280), linia tylko dla administracji;
literał żyje w `crm/volteo_rozliczenie.py` (jedno źródło prawdy)."""

ZNACZNIKI_ADMIN: frozenset[str] = frozenset({ZNACZNIK_KOSZTY, ZNACZNIK_ZESTAW, ZNACZNIK_ROZLICZENIE})
"""Zbiór znaczników wiodących, których linie feedu są widoczne wyłącznie dla ról
administracyjnych — patrz `czy_widoczny`/`bez_znacznika`."""

ZNACZNIK_CC = "[volteo:cc]"
"""Znacznik wiodący tekstu śladu, który nazywa CC (przydział/przekazanie leada,
ops#93), w odróżnieniu od `ZNACZNIKI_ADMIN` linia NIE jest ukrywana całkowicie:
handlowiec (rola `Volteo D2D Sales`) ma wiedzieć, że doszło do przydziału/przekazania,
tylko nigdy nie ma poznać tożsamości CC (patrz `tekst_widoczny_dla`). Każda inna rola
widzi tekst pełny, bez znacznika."""

ZNACZNIK_D2D_UKRYTY = "[volteo:d2d-ukryty]"
"""Znacznik wiodący tekstu śladu widocznego dla WSZYSTKICH ról poza handlowcem
(rola `Volteo D2D Sales`), w odróżnieniu od `ZNACZNIKI_ADMIN` (ukryte dla
wszystkich poza administracją): linia oznaczona tym znacznikiem jest ukryta
WYŁĄCZNIE dla D2D, pozostałe role (w tym Call Center i Backend) widzą ją
normalnie. Używa go ślad automatycznego uzupełnienia czasu do pierwszego
kontaktu (Zadanie H, `crm/api/czas_kontaktu.py`): pole
`CRM Lead.custom_czas_do_kontaktu` ma permlevel 3, którego D2D nie czyta
(`czy_pole_widoczne` w `crm/api/activities.py` już ukrywa RĘCZNE zmiany tego
pola przed D2D przez filtr permlevel na Version), ten znacznik daje
analogiczne ukrycie śladowi zapisanemu jako komentarz `Info`
(`zapisz_slad`), który filtr permlevel pomija, bo nie niesie nazwy pola.
Sprawdzenie i zdjęcie znacznika żyje w `crm/api/activities.py::get_lead_activities`
(reużywa `maskuj_tozsamosc_cc` jako kryterium "to jest D2D, nie
Administrator/BYPASS"), NIE w `czy_widoczny` (tamten mechanizm ukrywa linię
przed WSZYSTKIMI poza administracją, tu ma ją widzieć też CC)."""

_ZNACZNIKI_DO_ZDJECIA: frozenset[str] = ZNACZNIKI_ADMIN | frozenset({ZNACZNIK_CC, ZNACZNIK_D2D_UKRYTY})
"""Nadzbiór znaczników wiodących, które `bez_znacznika` potrafi zdjąć z tekstu."""

ROLA_D2D = "Volteo D2D Sales"

TEKST_ZASTEPCZY_CC_D2D = "Lead przekazany przez call center"
"""Tekst zastępczy pokazywany handlowcowi (rola `Volteo D2D Sales`) zamiast KAŻDEJ
linii śladu oznaczonej `ZNACZNIK_CC`, nigdy nazwisko CC (handlowiec nie ma widzieć
pola „Przypisany CC”, patrz WORKSHOP.md)."""

OKNO_GRUPOWANIA_S = 600
"""Maksymalny odstęp (w sekundach) między kolejnymi wpisami tego samego autora, żeby
`grupuj` je sklejał w jeden wiersz feedu — decyzja właściciela 2026-09-03: 10 minut."""

_TYPY_LACZALNE: frozenset[str] = frozenset({"changed", "added", "removed"})
"""Typy aktywności, które `grupuj` w ogóle rozważa do sklejenia — wszystko inne (komentarz,
załącznik, komunikacja...) zawsze przerywa grupę i idzie do wyniku bez zmian."""

_AKCJE_AUDYTU: frozenset[str] = frozenset({"dodano", "usunięto", "zmieniono"})
"""Dozwolone wartości `akcja` dla `tekst_sladu("audyt_plik", ...)`."""


_AKCJE_MONTAZU: frozenset[str] = frozenset({"dodano", "usunięto"})
"""Dozwolone wartości `akcja` dla `tekst_sladu("montaz_plik", ...)`."""


def _etykieta(fieldname: str, etykiety: dict[str, str]) -> str:
	"""Etykieta pola do wyświetlenia: z `etykiety`, albo (gdy brak) sama nazwa pola."""
	return etykiety.get(fieldname, fieldname)


def linie_z_wersji(data: dict, etykiety: dict[str, str], avoid: Iterable[str] = ()) -> list[dict]:
	"""Rozkłada `Version.data` (kształt Frappe: `changed`/`added`/`removed`/`row_changed`) na
	listę linii feedu, w kolejności:

	  1. po jednej linii `{"rodzaj": "pole", ...}` dla KAŻDEGO zmienionego pola z
	     `POLA_WLASNA_LINIA` (w kolejności tej krotki, nie w kolejności `data["changed"]`);
	  2. po jednej linii `{"rodzaj": "kontakt", ...}` dla każdego wiersza tabeli `contacts`
	     dodanego/usuniętego, oraz dla każdego ustawienia głównego kontaktu (`is_primary`
	     0 → 1) w `row_changed`;
	  3. najwyżej jedna linia `{"rodzaj": "podsumowanie", ...}` dla pozostałych zmienionych
	     pól (poza `avoid` i poza `POLA_WLASNA_LINIA`), pomijając pary pusty→pusty.

	Pary pusty→pusty (`not old and not new`) są pomijane wszędzie — nie liczą się jako
	zmiana. Wiersze tabeli `custom_zestaw` (BOM) są ignorowane — obsługuje je istniejące
	`extract_zestaw_version_summary` w `crm/api/activities.py`. Zwraca pustą listę, gdy nic
	nie zostało. Nie mutuje `data` ani `etykiety`.
	"""
	changed = data.get("changed") or []
	avoid_set = set(avoid)
	wlasna_set = set(POLA_WLASNA_LINIA)

	diffs: dict[str, tuple] = {}
	kolejnosc: list[str] = []
	for wpis in changed:
		if not wpis or len(wpis) < 3:
			continue
		fieldname, old, new = wpis[0], wpis[1], wpis[2]
		if not old and not new:
			continue
		if fieldname in diffs:
			continue
		diffs[fieldname] = (old, new)
		kolejnosc.append(fieldname)

	linie: list[dict] = []

	for fieldname in POLA_WLASNA_LINIA:
		if fieldname not in diffs:
			continue
		old, new = diffs[fieldname]
		etykieta = _etykieta(fieldname, etykiety)
		if not old:
			text = f"ustawiono {etykieta}: {new}"
		elif not new:
			text = f"usunięto {etykieta}: {old}"
		else:
			text = f"zmieniono {etykieta}: {old} → {new}"
		linie.append(
			{
				"rodzaj": "pole",
				"field": fieldname,
				"field_label": etykieta,
				"old_value": old,
				"value": new,
				"text": text,
			}
		)

	for wpis in data.get("added") or []:
		if not wpis or wpis[0] != "contacts":
			continue
		row = wpis[1] if len(wpis) > 1 else {}
		if not isinstance(row, dict):
			continue
		linie.append({"rodzaj": "kontakt", "text": f"dodano kontakt {row.get('contact')}"})

	for wpis in data.get("removed") or []:
		if not wpis or wpis[0] != "contacts":
			continue
		row = wpis[1] if len(wpis) > 1 else {}
		if not isinstance(row, dict):
			continue
		linie.append({"rodzaj": "kontakt", "text": f"usunięto kontakt {row.get('contact')}"})

	for wpis in data.get("row_changed") or []:
		if not wpis or wpis[0] != "contacts":
			continue
		row_name = wpis[2] if len(wpis) > 2 else None
		zmiany_pol = wpis[3] if len(wpis) > 3 else []
		kontakt = None
		ustawiono_glowny = False
		for zmiana in zmiany_pol or []:
			if not zmiana or len(zmiana) < 3:
				continue
			pole_fn, pole_old, pole_new = zmiana[0], zmiana[1], zmiana[2]
			if pole_fn == "contact":
				kontakt = pole_new
			if pole_fn == "is_primary" and not pole_old and pole_new:
				ustawiono_glowny = True
		if ustawiono_glowny:
			identyfikator = kontakt or row_name
			linie.append({"rodzaj": "kontakt", "text": f"ustawiono główny kontakt {identyfikator}"})

	pozostale = [fn for fn in kolejnosc if fn not in wlasna_set and fn not in avoid_set]
	if len(pozostale) == 1:
		etykieta = _etykieta(pozostale[0], etykiety)
		linie.append({"rodzaj": "podsumowanie", "text": f"zmieniono pole: {etykieta}"})
	elif len(pozostale) > 1:
		pokazane = [_etykieta(fn, etykiety) for fn in pozostale[:5]]
		reszta = len(pozostale) - len(pokazane)
		text = f"zmieniono {len(pozostale)} pól: " + ", ".join(pokazane)
		if reszta > 0:
			text += f", +{reszta} więcej"
		linie.append({"rodzaj": "podsumowanie", "text": text})

	return linie


def etykieta_wnioskodawcy(nazwisko: str | None, imiona: str | None) -> str:
	"""Etykieta wnioskodawcy formularza kredytowego do śladu w Aktywności (ops#162):
	`nazwisko` i `imiona`, sklejone spacją, obcięte z białych znaków na brzegach. Gdy
	oba puste (formularz świeżo założony, migawka wnioskodawcy jeszcze nie wypełniona,
	albo dane wnioskodawcy nie istnieją), zwraca „bez wnioskodawcy” zamiast pustego
	stringa, żeby ślad nigdy nie kończył się pustym nawiasem."""
	czesci = [str(nazwisko or "").strip(), str(imiona or "").strip()]
	pelna = " ".join(czesc for czesc in czesci if czesc)
	return pelna or "bez wnioskodawcy"


def _zl(kwota: object) -> str:
	"""Kwota po polsku: spacja jako separator tysięcy, przecinek, dwa miejsca, "zł"."""
	from decimal import ROUND_HALF_UP, Decimal

	d = Decimal(str(kwota or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	calosc, _, grosze = f"{d:.2f}".partition(".")
	znak = "-" if calosc.startswith("-") else ""
	cyfry = calosc.lstrip("-")
	grupy = []
	while len(cyfry) > 3:
		grupy.insert(0, cyfry[-3:])
		cyfry = cyfry[:-3]
	grupy.insert(0, cyfry)
	return f"{znak}{' '.join(grupy)},{grosze} zł"


ETYKIETY_STANOW_POZYCJI: dict[str, str] = {
	"waiting": "Oczekuje",
	"accepted": "Zaakceptowano",
	"error": "Błąd",
	"nd": "Nie dotyczy",
}
"""Kod stanu pozycji podprocesu OZE na etykietę do śladu w Aktywności."""


def tekst_sladu(rodzaj: str, **dane: object) -> str:
	"""Autorytatywne, bezosobowe polskie teksty śladów — feed pokazuje je po pogrubionym
	autorze, jak istniejące `compose_volteo_linked_text` w `crm/api/activities.py`
	("dodano fakturę …", "zaktualizowano audyt"). Nieznany `rodzaj` daje `ValueError`.
	"""
	if rodzaj == "podzadanie":
		label = dane["label"]
		if dane.get("cofnieto"):
			return f"cofnięto stan podzadania: {label}"
		text = f'ustawiono stan podzadania „{label}” na: {dane["stan"]}'
		note = dane.get("note")
		if note:
			text += f' — „{note}”'
		return text

	if rodzaj == "pozycja_etapu":
		label = dane["label"]
		if dane.get("cofnieto"):
			return f"wyczyszczono status pozycji „{label}”"
		stan = ETYKIETY_STANOW_POZYCJI.get(dane["stan"], dane["stan"])
		text = f"oznaczono pozycję „{label}”: {stan}"
		note = dane.get("note")
		if note:
			text += f", notatka: „{note}”"
		return text

	if rodzaj == "finansowanie_forma":
		forma = dane.get("forma")
		if forma:
			return f"ustawiono formę finansowania: {forma}"
		return "wyczyszczono formę finansowania"

	if rodzaj == "autenti_wyslano":
		return f"wysłano {dane['dokument']} do podpisu Autenti"

	if rodzaj == "autenti_status":
		return f"Autenti: {dane['dokument']} — {dane['status']}"

	if rodzaj == "autenti_pdf":
		return f"podpięto podpisany PDF ({dane['dokument']})"

	if rodzaj == "umowa_pierwszy_podpis":
		return "Autenti: pierwszy podpis na umowie, formularz zablokowany"

	if rodzaj == "umowa_odblokowano":
		return "odblokowano formularz umowy"

	if rodzaj == "umowa_zablokowano":
		return "ponownie zablokowano formularz umowy"

	if rodzaj == "umowa_utworzono":
		return "utworzono umowę (formularz roboczy)"

	if rodzaj == "umowa_pdf":
		return "wygenerowano PDF umowy"

	if rodzaj == "kredyt_utworzono":
		wnioskodawca = dane.get("wnioskodawca")
		if wnioskodawca:
			return f"utworzono formularz kredytowy ({wnioskodawca})"
		return "utworzono formularz kredytowy"

	if rodzaj == "kredyt_pdf":
		wnioskodawca = dane.get("wnioskodawca")
		if wnioskodawca:
			return f"wygenerowano PDF formularza kredytowego ({wnioskodawca})"
		return "wygenerowano PDF formularza kredytowego"

	if rodzaj == "kredyt_status_finansowania":
		wnioskodawca = dane.get("wnioskodawca")
		stary = dane.get("stary")
		nowy = dane["nowy"]
		sufiks = f" ({wnioskodawca})" if wnioskodawca else ""
		if stary:
			return f"status finansowania: {stary} → {nowy}{sufiks}"
		return f"ustawiono status finansowania: {nowy}{sufiks}"

	if rodzaj == "status_zakladki":
		return tekst_sladu_statusu(dane["zakladka"], dane.get("stary"), dane["nowy"])

	if rodzaj == "koszty":
		return (
			f"{ZNACZNIK_KOSZTY} zaktualizowano koszty rzeczywiste "
			f"({dane['pozycje']} pozycji, {dane['dodatkowe']} dodatkowych)"
		)

	if rodzaj == "koszty_plan":
		# Tylko licznik zmienionych pozycji i znacznik sumy, nigdy kwota (model tajemnicy kosztów).
		sufiks = ", z korektą sumy" if dane.get("suma") else ""
		return f"{ZNACZNIK_KOSZTY} zaktualizowano koszty planowane ({dane['pozycje']} pozycji{sufiks})"

	if rodzaj == "koszty_marze":
		# Tylko licznik zmienionych składników, nigdy kwota (model tajemnicy kosztów).
		return f"{ZNACZNIK_KOSZTY} zaktualizowano składniki marży planowej ({dane['pozycje']} pozycji)"

	if rodzaj == "status_auto":
		return f"status zmieniony automatycznie ({dane['automatyzacja']}): {dane['stary']} → {dane['nowy']}"

	if rodzaj == "zadanie_auto":
		return f"zadanie utworzone automatycznie ({dane['automatyzacja']}): „{dane['tytul']}”, odbiorcy: {dane['liczba']}"

	if rodzaj == "kalkulator_oze":
		return f"utworzono szansę z kalkulatora OZE: {dane['moc_kw']} kW, {dane['pozycje']} pozycji zestawu"

	if rodzaj == "kalkulator_oze_nowy":
		# Gałąź dla czterech nowych rodzajów instalacji OZE (Rozbudowa PV/ME, Klimatyzacja,
		# Pompa ciepła, Kocioł: crm/volteo_kalkulator_oze.py), odrębna od "kalkulator_oze"
		# powyżej (silnik PV/PV+ME/ME, moc w kW): nowe rodzaje nie mają jednej wspólnej
		# "mocy" do pokazania, więc tekst nazywa rodzaj instalacji po nazwie, nie po kW.
		# Klucz danych to "rodzaj_instalacji", NIE "rodzaj": ten drugi jest już parametrem
		# funkcji (selektorem gałęzi) i jego powtórzenie w **dane wywołałoby TypeError
		# ("multiple values for argument 'rodzaj'") u każdego wołającego.
		return (
			f"utworzono szansę z kalkulatora OZE ({dane['rodzaj_instalacji']}): "
			f"{dane['pozycje']} pozycji zestawu"
		)

	if rodzaj == "kalkulator_cp":
		return f"utworzono szansę z kalkulatora Czyste Powietrze: {dane['pozycje']} pozycji zestawu"

	if rodzaj == "audyt_plik":
		akcja = dane["akcja"]
		if akcja not in _AKCJE_AUDYTU:
			raise ValueError(f"Nieznana akcja audytu: {akcja!r}")
		return f"{akcja} dokument audytu: {dane['etykieta']}"

	if rodzaj == "montaz_plik":
		akcja = dane["akcja"]
		if akcja not in _AKCJE_MONTAZU:
			raise ValueError(f"Nieznana akcja montażu: {akcja!r}")
		return f"{akcja} {dane['sekcja']}: {dane['nazwa']}"

	if rodzaj == "audyt_zdjecia":
		return "zmieniono zdjęcia audytu"

	if rodzaj == "cc_przydzial":
		return f"{ZNACZNIK_CC} przydzielono do CC: {dane['cc_full_name']}"

	if rodzaj == "czas_kontaktu_auto":
		return f"Czas do pierwszego kontaktu uzupełniony automatycznie z notatki: {dane['gg_mm']}"

	if rodzaj == "cc_przekazanie":
		return (
			f"{ZNACZNIK_CC} {dane['cc_full_name']} przekazał lead handlowcowi "
			f"{dane['handlowiec_full_name']}"
		)

	if rodzaj == "przypisanie_handlowca":
		# ops#457: przypisanie przez backoffice lub admina, bez znacznika CC (nikogo nie maskujemy)
		return f"{dane['kto_full_name']} przypisał lead handlowcowi {dane['handlowiec_full_name']}"

	if rodzaj == "cc_odpiecie":
		return f"odpięto handlowca {dane['handlowiec_full_name']} od leada"

	if rodzaj == "wplata_z_umowy":
		return f"{PREFIKS_SLADU_WPLATY} z {_zl(dane['stara'])} na {_zl(dane['nowa'])}"

	raise ValueError(f"Nieznany rodzaj śladu: {rodzaj!r}")


def czy_pole_widoczne(permlevel_pola: int | str | None, dozwolone_permlevele: Iterable[int]) -> bool:
	"""Czy linia zmiany pola ma trafic do Aktywnosci wolajacego (ops#312).

	Pole bez permlevelu (None lub 0) jest zawsze widoczne; pole na wyzszym
	permlevelu tylko wtedy, gdy wolajacy ma na ten permlevel odczyt.
	"""
	try:
		poziom = int(permlevel_pola or 0)
	except (TypeError, ValueError):
		return False
	if poziom == 0:
		return True
	return poziom in set(dozwolone_permlevele)


def czy_widoczny(text: str, role: Iterable[str], admin_role: Iterable[str]) -> bool:
	"""False, gdy `text` zaczyna się od któregoś znacznika z `ZNACZNIKI_ADMIN`, a `role`
	nie ma części wspólnej z `admin_role`. W przeciwnym razie True."""
	for znacznik in ZNACZNIKI_ADMIN:
		if text.startswith(znacznik):
			if not (set(role) & set(admin_role)):
				return False
	return True


def bez_znacznika(text: str) -> str:
	"""Usuwa wiodący znacznik (np. `[volteo:koszty] `) z tekstu do wyświetlenia."""
	for znacznik in _ZNACZNIKI_DO_ZDJECIA:
		if text.startswith(znacznik):
			return text[len(znacznik) :].lstrip()
	return text


def tekst_widoczny_dla(text: str, role: Iterable[str]) -> str:
	"""Tekst linii śladu gotowy do wyświetlenia danej roli (ops#93): linia oznaczona
	`ZNACZNIK_CC` pokazuje handlowcowi (rola `Volteo D2D Sales`) `TEKST_ZASTEPCZY_CC_D2D`
	zamiast treści (nigdy nazwiska CC); każda inna rola i każda inna linia dostaje
	pełny tekst bez znacznika (`bez_znacznika`). Symetryczne do `czy_widoczny`, ale z
	zamianą treści zamiast całkowitego ukrycia linii, używane tam, gdzie odbiorca ma
	wiedzieć, że coś się wydarzyło, tylko nie wolno mu poznać jednego szczegółu."""
	if text.startswith(ZNACZNIK_CC) and ROLA_D2D in set(role):
		return TEKST_ZASTEPCZY_CC_D2D
	return bez_znacznika(text)


AUTOR_ZASTEPCZY_CC = "Call center"
"""Wartość podstawiana pod pola tożsamości AUTORA wpisu (`owner`, `comment_by`,
`comment_email`, `full_name`, `owner_name`), gdy autor ma rolę `Volteo Call Center`,
a odbiorca (handlowiec, rola `Volteo D2D Sales`, bez ról admin/backoffice/CC) nie ma
poznać, KTÓRA osoba CC to była (decyzja właściciela 2026-09-10). `TEKST_ZASTEPCZY_CC_D2D`
powyżej maskuje TREŚĆ linii śladu przekazania; ta stała maskuje TOŻSAMOŚĆ AUTORA wpisu
(w tym zwykłych komentarzy CC, które nie niosą żadnego znacznika). To dwie różne rzeczy,
oba potrzebne, bo tekst może być bezosobowy, a mimo to `owner`/awatar wpisu i tak zdradza,
kto pisał. Celowo bez znaku "@": `usersStore().getUser` we froncie (jeśli `owner` trafi
tam nierozpoznany) dzieli e-mail po "@" i pokazuje pierwszy kawałek jako etykietę i
inicjał awatara. String bez "@" wraca z tego podziału NIEZMIENIONY, więc jedna wartość
zasila i etykietę tekstową, i awatar, bez osobnej logiki po stronie frontu."""

_POLA_TOZSAMOSCI_AUTORA: tuple[str, ...] = (
	"owner",
	"comment_by",
	"comment_email",
	"full_name",
	"owner_name",
)
"""Pola wpisu (aktywności albo komentarza), które `maskuj_autora_cc` podmienia, gdy
obecne. Nadzbiór pól używanych w praktyce przez `crm.api.activities.get_lead_activities`
(`owner`) i `crm.api.volteo_leady.komentarze` (`owner`, `comment_by`, `comment_email`)."""


DOCTYPE_MASKOWANIA_CC = "CRM Lead"


def czy_dokument_maskuje_cc(doctype: str | None, doctype_nadrzedny: str | None = None) -> bool:
	"""Czy na dokumencie `doctype` maskuje się tożsamość autora z rolą CC.

	Decyzja właściciela 2026-11-16 (ops#359): maskowanie dotyczy WYŁĄCZNIE leadów
	(`CRM Lead`), nigdy szansy (`CRM Deal`) ani jej audytu (`Volteo Audyt`,
	`Volteo Audyt CP`). Zadanie (`CRM Task`) maskuje tylko wtedy, gdy wisi na
	leadzie (`doctype_nadrzedny == "CRM Lead"`). Każdy inny przypadek, w tym
	brak typu, daje False."""
	if doctype == DOCTYPE_MASKOWANIA_CC:
		return True
	return doctype == "CRM Task" and doctype_nadrzedny == DOCTYPE_MASKOWANIA_CC


def maskuj_autora_cc(wpis: dict, autorzy_cc: Iterable[str], maskuj: bool) -> dict:
	"""Zwraca NOWY dict: kopię `wpis` (aktywność albo komentarz) z polami tożsamości
	autora (`_POLA_TOZSAMOSCI_AUTORA`) podmienionymi na `AUTOR_ZASTEPCZY_CC`, gdy
	`maskuj` jest prawdziwe ORAZ autor wpisu (`wpis.get("owner")`, a gdy brak,
	`wpis.get("comment_email")`) jest w zbiorze `autorzy_cc`. W przeciwnym razie
	zwraca płytką kopię `wpis` bez zmian, nigdy nie mutuje wejścia.

	Wołający ustala `autorzy_cc` (userzy z rolą `Volteo Call Center`, patrz
	`crm.permissions.org_hierarchy.czy_autor_ma_role_cc`) i `maskuj` (czy WOŁAJĄCY,
	nie autor, ma widzieć pełną tożsamość, zwykle `ROLA_D2D in frappe.get_roles()`).
	Ta funkcja jest czysta i nie dotyka Frappe, więc jest testowalna bez `frappe`
	zainstalowanego lokalnie (patrz nagłówek modułu).

	`user_image`, gdy obecne w `wpis`, idzie na `None` (neutralny awatar zamiast
	prawdziwego zdjęcia CC).
	"""
	nowy = dict(wpis)
	if not maskuj:
		return nowy
	autor = nowy.get("owner") or nowy.get("comment_email")
	if not autor or autor not in set(autorzy_cc):
		return nowy
	for pole in _POLA_TOZSAMOSCI_AUTORA:
		if pole in nowy:
			nowy[pole] = AUTOR_ZASTEPCZY_CC
	if "user_image" in nowy:
		nowy["user_image"] = None
	return nowy


def roznice_plikow_audytu(
	stare_dok: dict,
	nowe_dok: dict,
	stare_zdj: list,
	nowe_zdj: list,
	etykiety_slotow: dict[str, str],
) -> list[str]:
	"""Diff dwóch map slotów dokumentów (klucz slotu → url/ścieżka albo None) i dwóch list
	zdjęć → lista tekstów przez `tekst_sladu("audyt_plik"/"audyt_zdjecia")`. Slot, który
	pojawił się (był pusty, jest wypełniony) → dodano; zniknął → usunięto; zmienił wartość
	(oba niepuste, ale różne) → zmieniono. Różne listy zdjęć dają jedną linię zbiorczą.
	Nie mutuje żadnego z argumentów.
	"""
	stare_dok = stare_dok or {}
	nowe_dok = nowe_dok or {}

	sloty = list(etykiety_slotow.keys())
	for slot in list(stare_dok.keys()) + list(nowe_dok.keys()):
		if slot not in sloty:
			sloty.append(slot)

	wyniki: list[str] = []
	for slot in sloty:
		stara = stare_dok.get(slot)
		nowa = nowe_dok.get(slot)
		if stara == nowa:
			continue
		etykieta = etykiety_slotow.get(slot, slot)
		if not stara and nowa:
			wyniki.append(tekst_sladu("audyt_plik", akcja="dodano", etykieta=etykieta))
		elif stara and not nowa:
			wyniki.append(tekst_sladu("audyt_plik", akcja="usunięto", etykieta=etykieta))
		else:
			wyniki.append(tekst_sladu("audyt_plik", akcja="zmieniono", etykieta=etykieta))

	if list(stare_zdj or []) != list(nowe_zdj or []):
		wyniki.append(tekst_sladu("audyt_zdjecia"))

	return wyniki


def _parsuj_creation(creation: object) -> datetime.datetime:
	"""Parsuje `creation` na `datetime.datetime` — akceptuje zarówno `datetime.datetime`,
	jak i string ISO `"YYYY-MM-DD HH:MM:SS"` / `"YYYY-MM-DD HH:MM:SS.ffffff"`."""
	if isinstance(creation, datetime.datetime):
		return creation
	for wzorzec in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
		try:
			return datetime.datetime.strptime(creation, wzorzec)
		except (TypeError, ValueError):
			continue
	raise ValueError(f"Nieobsługiwany format creation: {creation!r}")


PREFIKS_SLADU_WPLATY = "zmieniono wpłatę własną względem oferty"
"""Stały początek śladu przepisania wpłaty z umowy na szansę (ops#369); po nim rozpoznaje
go `pola_umowy_do_pokazania`. Ślad jest widoczny dla każdego, kto widzi szansę."""

POLA_UMOWY_WPLATY: frozenset[str] = frozenset({"wklad_wlasny_pln", "kwota_kredytu_pln"})
"""Pola `Volteo Umowa`, które przy przepisaniu wpłaty tłumaczy już jedna linia śladu."""

OKNO_SLADU_WPLATY_S = 10
"""Maksymalna różnica czasu (s) między `Version` umowy a śladem przepisania wpłaty."""


def pola_umowy_do_pokazania(
	zmienione: Iterable[str],
	czas_wersji: object,
	autor_wersji: str | None,
	slady_wplaty: Iterable[tuple[object, str | None]],
	okno_s: int = OKNO_SLADU_WPLATY_S,
) -> list[str]:
	"""Które zmienione pola wiersza `Version` umowy pokazać w Aktywności (ops#369).

	Gdy ten sam zapis umowy przepisał wpłatę na szansę, feed ma mieć JEDNĄ linię
	(ślad `PREFIKS_SLADU_WPLATY`), więc pola `POLA_UMOWY_WPLATY` znikają z linii umowy.
	Dopasowanie: ślad tego samego autora i w odległości do `okno_s` sekund od wersji
	(`slady_wplaty` to pary `(creation, owner)`). Bez pasującego śladu (umowa wysłana
	lub podpisana, "Gotówka 100%", zwykły zapis) zwraca wszystkie pola bez zmian.
	"""
	pola = list(zmienione)
	if not any(p in POLA_UMOWY_WPLATY for p in pola):
		return pola
	try:
		t_wersji = _parsuj_creation(czas_wersji)
		pasuje = any(
			autor == autor_wersji and abs((_parsuj_creation(t) - t_wersji).total_seconds()) <= okno_s
			for t, autor in slady_wplaty
		)
	except ValueError:
		return pola
	if not pasuje:
		return pola
	return [p for p in pola if p not in POLA_UMOWY_WPLATY]


def grupuj(wpisy: list[dict], okno_s: int = OKNO_GRUPOWANIA_S) -> list[dict]:
	"""Zamiennik `handle_multiple_versions` z `crm/api/activities.py`.

	Wejście: lista aktywności POSORTOWANA malejąco po `creation`, każda z kluczami
	`activity_type`, `owner`, `creation` (`datetime` albo string ISO), `data`. Wpisy typu
	changed/added/removed tego samego autora są sklejane (pierwszy zostaje, reszta idzie
	do jego `other_versions`) TYLKO gdy: żaden z nich nie dotyczy pola `status`
	(`data.get("field") == "status"` → zawsze osobny wiersz, nigdy nie skleja i przerywa
	grupę), oraz odstęp między kolejnymi `creation` ≤ `okno_s`. Pozostałe typy aktywności
	przechodzą bez zmian i przerywają grupę. Nie mutuje wejścia — zwraca nowe dicty.
	"""
	wynik: list[dict] = []
	grupa: list[dict] = []
	poprzedni_czas: datetime.datetime | None = None
	poprzedni_autor = None

	def domknij() -> None:
		if not grupa:
			return
		pierwszy = dict(grupa[0])
		if len(grupa) > 1:
			pierwszy["other_versions"] = [dict(w) for w in grupa[1:]]
		wynik.append(pierwszy)

	for wpis in wpisy:
		typ = wpis.get("activity_type")
		wpis_data = wpis.get("data")
		pole = wpis_data.get("field") if isinstance(wpis_data, dict) else None
		laczalny = typ in _TYPY_LACZALNE and pole != "status"
		czas = _parsuj_creation(wpis["creation"])
		autor = wpis.get("owner")

		if not laczalny:
			domknij()
			grupa = []
			wynik.append(dict(wpis))
			poprzedni_czas = None
			poprzedni_autor = None
			continue

		if (
			grupa
			and autor == poprzedni_autor
			and poprzedni_czas is not None
			and abs((poprzedni_czas - czas).total_seconds()) <= okno_s
		):
			grupa.append(wpis)
		else:
			domknij()
			grupa = [wpis]

		poprzedni_czas = czas
		poprzedni_autor = autor

	domknij()
	return wynik


def zapisz_slad(name: str, tekst: str, doctype: str = "CRM Deal") -> None:
	"""JEDYNE miejsce w tym pliku, które dotyka Frappe, import lokalny, w ciele funkcji,
	żeby moduł importował się bez Frappe w `unittest`. Pisarze (`crm/api/*.py`) wołają to
	jedno miejsce zamiast każdy osobno składać komentarz.

	`doctype` domyślnie `"CRM Deal"`, zgodne wstecz z każdym dotychczasowym wołającym
	(pozycyjne `zapisz_slad(deal, tekst)`). Od ops#93 przyjmuje też
	`doctype="CRM Lead"` dla śladów przydziału/przekazania CC->handlowiec na leadzie.

	Wstawia dokument `Comment` bezpośrednio, zamiast `frappe.get_doc(doctype,
	name).add_comment(...)`: to drugie ładuje CAŁY dokument nadrzędny tylko po to,
	żeby zawołać metodę, która i tak jedynie wstawia `Comment` (patrz
	`frappe.model.document.Document.add_comment`). Przy `przydziel_cc` na 2000
	leadów w jednym żądaniu HTTP to różnica między 2000 pełnymi `get_doc` a 2000
	tanimi insertami. Poniższe pola to dokładnie to, co robi `add_comment`
	wewnątrz, więc `Comment.after_insert` nadal aktualizuje licznik `_comments` na
	dokumencie nadrzędnym bez zmian."""
	import frappe

	frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Info",
			"reference_doctype": doctype,
			"reference_name": name,
			"content": tekst,
			"comment_email": frappe.session.user,
			"comment_by": frappe.utils.get_fullname(frappe.session.user),
		}
	).insert(ignore_permissions=True)
