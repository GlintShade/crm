import datetime
import importlib.util
import unittest
from typing import ClassVar

from crm.volteo_aktywnosc import (
	AUTOR_ZASTEPCZY_CC,
	OKNO_GRUPOWANIA_S,
	POLA_WLASNA_LINIA,
	TEKST_ZASTEPCZY_CC_D2D,
	ZNACZNIK_CC,
	ZNACZNIK_D2D_UKRYTY,
	ZNACZNIK_KOSZTY,
	ZNACZNIK_ROZLICZENIE,
	ZNACZNIK_ZESTAW,
	ZNACZNIKI_ADMIN,
	bez_znacznika,
	czy_dokument_maskuje_cc,
	czy_pole_widoczne,
	czy_widoczny,
	etykieta_wnioskodawcy,
	grupuj,
	linie_z_wersji,
	maskuj_autora_cc,
	pola_umowy_do_pokazania,
	roznice_plikow_audytu,
	tekst_sladu,
	tekst_widoczny_dla,
	zapisz_slad,
)

ETYKIETY = {
	"status": "Status",
	"lost_reason": "Powód przegranej",
	"lost_notes": "Notatki przegranej",
	"deal_owner": "Właściciel szansy",
	"organization": "Firma",
	"custom_rodzaj_umowy": "Rodzaj umowy",
	"custom_zasady_dotacji": "Zasady rozliczeń",
	"custom_narzut": "Narzut",
	"custom_pv_power_kwp": "Moc PV (kWp)",
}


class TestLinieZWersjiPolaWlasne(unittest.TestCase):
	def test_a_status_i_powod_daja_dwie_linie_bez_podsumowania(self: "TestLinieZWersjiPolaWlasne") -> None:
		data = {"changed": [["status", "Lead", "Umowa Wygenerowana"], ["lost_reason", None, "Cena"]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(len(linie), 2)
		self.assertEqual(linie[0]["rodzaj"], "pole")
		self.assertEqual(linie[0]["field"], "status")
		self.assertEqual(linie[0]["text"], "zmieniono Status: Lead → Umowa Wygenerowana")
		self.assertEqual(linie[1]["field"], "lost_reason")
		self.assertEqual(linie[1]["text"], "ustawiono Powód przegranej: Cena")
		self.assertTrue(all(linia["rodzaj"] != "podsumowanie" for linia in linie))

	def test_b_kolejnosc_linii_wlasnych_wg_krotki_nie_wg_wersji(self: "TestLinieZWersjiPolaWlasne") -> None:
		# lost_reason jest w danych PRZED status, ale POLA_WLASNA_LINIA ma status pierwszy.
		data = {"changed": [["lost_reason", None, "Cena"], ["status", "Lead", "Przegrana"]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual([linia["field"] for linia in linie], ["status", "lost_reason"])

	def test_c_usunieto_gdy_nowa_wartosc_pusta(self: "TestLinieZWersjiPolaWlasne") -> None:
		data = {"changed": [["lost_reason", "Cena", None]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie[0]["text"], "usunięto Powód przegranej: Cena")

	def test_d_pole_bez_etykiety_dostaje_etykiete_rowna_nazwie_pola(self: "TestLinieZWersjiPolaWlasne") -> None:
		data = {"changed": [["custom_narzut", 1000, 2000]]}
		linie = linie_z_wersji(data, {})
		self.assertEqual(linie[0]["field_label"], "custom_narzut")
		self.assertEqual(linie[0]["text"], "zmieniono custom_narzut: 1000 → 2000")

	def test_e_pusty_do_pustego_nie_daje_linii(self: "TestLinieZWersjiPolaWlasne") -> None:
		data = {"changed": [["lost_reason", None, ""], ["lost_reason", "", None]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie, [])

	def test_f_pusta_lista_gdy_brak_changed(self: "TestLinieZWersjiPolaWlasne") -> None:
		self.assertEqual(linie_z_wersji({}, ETYKIETY), [])
		self.assertEqual(linie_z_wersji({"changed": []}, ETYKIETY), [])


class TestLinieZWersjiPodsumowanie(unittest.TestCase):
	def test_a_wersja_kalkulatora_24_pola(self: "TestLinieZWersjiPodsumowanie") -> None:
		# 24 pola zmienione łącznie: custom_pv_power_kwp pierwsze, custom_narzut w
		# środku (jedyne pole z POLA_WLASNA_LINIA) -- reszta (23 pola) idzie do
		# jednego podsumowania: pierwsze 5 etykiet pokazane, +18 więcej (23-5=18).
		pola = ["custom_pv_power_kwp" if i == 0 else f"custom_pole_{i}" for i in range(24)]
		pola[12] = "custom_narzut"
		self.assertEqual(len(pola), 24)
		self.assertEqual(pola[0], "custom_pv_power_kwp")
		self.assertIn("custom_narzut", pola)

		changed = [[fn, 0, 1] for fn in pola]
		data = {"changed": changed}
		linie = linie_z_wersji(data, ETYKIETY)

		wlasne = [linia for linia in linie if linia["rodzaj"] == "pole"]
		podsumowania = [linia for linia in linie if linia["rodzaj"] == "podsumowanie"]
		self.assertEqual(len(wlasne), 1)
		self.assertEqual(wlasne[0]["field"], "custom_narzut")
		self.assertEqual(len(podsumowania), 1)
		self.assertTrue(podsumowania[0]["text"].startswith("zmieniono 23 pól: "))
		self.assertTrue(podsumowania[0]["text"].endswith(", +18 więcej"))

	def test_b_jedno_pole_pozostale_daje_liczbe_pojedyncza(self: "TestLinieZWersjiPodsumowanie") -> None:
		data = {"changed": [["custom_cos", None, "x"]]}
		linie = linie_z_wersji(data, {"custom_cos": "Coś"})
		self.assertEqual(len(linie), 1)
		self.assertEqual(linie[0]["rodzaj"], "podsumowanie")
		self.assertEqual(linie[0]["text"], "zmieniono pole: Coś")

	def test_c_avoid_wyklucza_pole_z_podsumowania(self: "TestLinieZWersjiPodsumowanie") -> None:
		data = {"changed": [["lead", "a", "b"], ["custom_cos", None, "x"]]}
		linie = linie_z_wersji(data, {"custom_cos": "Coś"}, avoid=("lead",))
		self.assertEqual(len(linie), 1)
		self.assertEqual(linie[0]["text"], "zmieniono pole: Coś")

	def test_d_avoid_wszystkiego_daje_brak_podsumowania(self: "TestLinieZWersjiPodsumowanie") -> None:
		data = {"changed": [["lead", "a", "b"], ["sla", "x", "y"]]}
		linie = linie_z_wersji(data, {}, avoid=("lead", "sla"))
		# brak linii wlasnych (lead/sla nie sa w POLA_WLASNA_LINIA) i brak podsumowania
		self.assertEqual(linie, [])

	def test_e_podsumowanie_zachowuje_kolejnosc_wystapienia(self: "TestLinieZWersjiPodsumowanie") -> None:
		data = {"changed": [["b", None, "1"], ["a", None, "1"], ["c", None, "1"]]}
		linie = linie_z_wersji(data, {})
		self.assertEqual(linie[0]["text"], "zmieniono 3 pól: b, a, c")

	def test_f_pola_wlasna_linia_nigdy_nie_trafiaja_do_podsumowania(
		self: "TestLinieZWersjiPodsumowanie",
	) -> None:
		changed = [[fn, "stare", "nowe"] for fn in POLA_WLASNA_LINIA]
		linie = linie_z_wersji({"changed": changed}, ETYKIETY)
		self.assertEqual(len(linie), len(POLA_WLASNA_LINIA))
		self.assertTrue(all(linia["rodzaj"] == "pole" for linia in linie))


class TestLinieZWersjiKontakty(unittest.TestCase):
	def test_a_dodano_kontakt(self: "TestLinieZWersjiKontakty") -> None:
		data = {"added": [["contacts", {"contact": "Jan Kowalski", "name": "row1", "is_primary": 0}]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie, [{"rodzaj": "kontakt", "text": "dodano kontakt Jan Kowalski"}])

	def test_b_usunieto_kontakt(self: "TestLinieZWersjiKontakty") -> None:
		data = {"removed": [["contacts", {"contact": "Jan Kowalski", "name": "row1"}]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie, [{"rodzaj": "kontakt", "text": "usunięto kontakt Jan Kowalski"}])

	def test_c_row_changed_is_primary_0_do_1_ustawia_glowny(self: "TestLinieZWersjiKontakty") -> None:
		data = {"row_changed": [["contacts", 0, "row1", [["is_primary", 0, 1], ["contact", "x", "x"]]]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(len(linie), 1)
		self.assertEqual(linie[0]["rodzaj"], "kontakt")
		self.assertIn("ustawiono główny kontakt", linie[0]["text"])

	def test_d_row_changed_is_primary_1_do_0_nie_daje_linii(self: "TestLinieZWersjiKontakty") -> None:
		data = {"row_changed": [["contacts", 0, "row1", [["is_primary", 1, 0]]]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie, [])

	def test_e_row_changed_bez_row_name_uzywa_contact_z_pol(self: "TestLinieZWersjiKontakty") -> None:
		data = {"row_changed": [["contacts", 0, None, [["is_primary", 0, 1], ["contact", "Anna Nowak", "Anna Nowak"]]]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie[0]["text"], "ustawiono główny kontakt Anna Nowak")

	def test_f_row_changed_bez_contact_pola_uzywa_row_name(self: "TestLinieZWersjiKontakty") -> None:
		data = {"row_changed": [["contacts", 0, "row-xyz", [["is_primary", 0, 1]]]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie[0]["text"], "ustawiono główny kontakt row-xyz")

	def test_g_inna_tabela_niz_contacts_jest_ignorowana(self: "TestLinieZWersjiKontakty") -> None:
		data = {"added": [["custom_inna_tabela", {"contact": "X"}]]}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(linie, [])


class TestLinieZWersjiCustomZestaw(unittest.TestCase):
	def test_a_added_custom_zestaw_ignorowane(self: "TestLinieZWersjiCustomZestaw") -> None:
		data = {"added": [["custom_zestaw", {"typ": "panel", "nazwa": "X", "ilosc": 10}]]}
		self.assertEqual(linie_z_wersji(data, ETYKIETY), [])

	def test_b_removed_custom_zestaw_ignorowane(self: "TestLinieZWersjiCustomZestaw") -> None:
		data = {"removed": [["custom_zestaw", {"typ": "panel"}]]}
		self.assertEqual(linie_z_wersji(data, ETYKIETY), [])

	def test_c_row_changed_custom_zestaw_ignorowane(self: "TestLinieZWersjiCustomZestaw") -> None:
		data = {"row_changed": [["custom_zestaw", 0, "row1", [["ilosc", 1, 2]]]]}
		self.assertEqual(linie_z_wersji(data, ETYKIETY), [])

	def test_d_mieszana_wersja_zestaw_i_pole_wlasne(self: "TestLinieZWersjiCustomZestaw") -> None:
		data = {
			"changed": [["status", "Lead", "Umowa Wygenerowana"]],
			"row_changed": [["custom_zestaw", 0, "row1", [["ilosc", 1, 2]]]],
		}
		linie = linie_z_wersji(data, ETYKIETY)
		self.assertEqual(len(linie), 1)
		self.assertEqual(linie[0]["field"], "status")


class TestLinieZWersjiImmutable(unittest.TestCase):
	def test_a_nie_mutuje_data_ani_etykiety(self: "TestLinieZWersjiImmutable") -> None:
		data = {"changed": [["status", "Lead", "Wygrana"], ["custom_cos", None, "x"]]}
		etykiety = dict(ETYKIETY)
		data_kopia = {"changed": [list(w) for w in data["changed"]]}
		etykiety_kopia = dict(etykiety)
		linie_z_wersji(data, etykiety)
		self.assertEqual(data, data_kopia)
		self.assertEqual(etykiety, etykiety_kopia)


class TestGrupuj(unittest.TestCase):
	def _wpis(self, typ: str, owner: str, creation: str, pole: str | None = None) -> dict:
		dane = {"field": pole} if pole else {}
		return {"activity_type": typ, "owner": owner, "creation": creation, "data": dane}

	def test_a_skleja_w_oknie_600s(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:10:00"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 1)
		self.assertEqual(len(wynik[0]["other_versions"]), 1)

	def test_b_nie_skleja_przy_601s(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:10:01"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 2)
		self.assertNotIn("other_versions", wynik[0])
		self.assertNotIn("other_versions", wynik[1])

	def test_c_nie_skleja_roznych_autorow(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:30"),
			self._wpis("changed", "b@x.pl", "2026-09-03 12:00:00"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 2)

	def test_d_status_zawsze_osobno_i_przerywa_grupe(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:30"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:20", pole="status"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 3)
		for pozycja in wynik:
			self.assertNotIn("other_versions", pozycja)

	def test_e_inne_typy_aktywnosci_zawsze_osobno(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:30"),
			{"activity_type": "comment", "owner": "a@x.pl", "creation": "2026-09-03 12:00:25", "data": {}},
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 3)

	def test_f_nie_mutuje_wejscia(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:30"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		kopia = [dict(w) for w in wpisy]
		grupuj(wpisy)
		self.assertEqual(wpisy, kopia)
		for w in wpisy:
			self.assertNotIn("other_versions", w)

	def test_g_akceptuje_datetime_obiekty(self: "TestGrupuj") -> None:
		wpisy = [
			{
				"activity_type": "changed",
				"owner": "a@x.pl",
				"creation": datetime.datetime(2026, 9, 3, 12, 10, 0),
				"data": {},
			},
			{
				"activity_type": "changed",
				"owner": "a@x.pl",
				"creation": datetime.datetime(2026, 9, 3, 12, 0, 0),
				"data": {},
			},
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 1)

	def test_h_akceptuje_creation_z_mikrosekundami(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:05:00.123456"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00.654321"),
		]
		wynik = grupuj(wpisy)
		self.assertEqual(len(wynik), 1)

	def test_i_pusta_lista_daje_pusta_liste(self: "TestGrupuj") -> None:
		self.assertEqual(grupuj([]), [])

	def test_j_okno_konfigurowalne(self: "TestGrupuj") -> None:
		wpisy = [
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:30"),
			self._wpis("changed", "a@x.pl", "2026-09-03 12:00:00"),
		]
		self.assertEqual(len(grupuj(wpisy, okno_s=10)), 2)
		self.assertEqual(len(grupuj(wpisy, okno_s=OKNO_GRUPOWANIA_S)), 1)


class TestCzyWidocznyIBezZnacznika(unittest.TestCase):
	def test_a_znacznik_kosztow_ukryty_bez_roli_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_KOSZTY} zaktualizowano koszty rzeczywiste (3 pozycji, 1 dodatkowych)"
		self.assertFalse(czy_widoczny(text, role=["Volteo D2D Sales"], admin_role=["System Manager", "Volteo Core Admin"]))

	def test_b_znacznik_kosztow_widoczny_z_rola_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_KOSZTY} zaktualizowano koszty rzeczywiste (3 pozycji, 1 dodatkowych)"
		self.assertTrue(czy_widoczny(text, role=["Volteo Core Admin"], admin_role=["System Manager", "Volteo Core Admin"]))

	def test_c_tekst_bez_znacznika_zawsze_widoczny(self: "TestCzyWidocznyIBezZnacznika") -> None:
		self.assertTrue(czy_widoczny("zmieniono Status: Lead → Wygrana", role=[], admin_role=["System Manager"]))

	def test_d_bez_znacznika_usuwa_prefiks(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_KOSZTY} zaktualizowano koszty rzeczywiste (3 pozycji, 1 dodatkowych)"
		self.assertEqual(bez_znacznika(text), "zaktualizowano koszty rzeczywiste (3 pozycji, 1 dodatkowych)")

	def test_e_bez_znacznika_bez_zmian_gdy_brak_prefiksu(self: "TestCzyWidocznyIBezZnacznika") -> None:
		self.assertEqual(bez_znacznika("zmieniono Status: Lead → Wygrana"), "zmieniono Status: Lead → Wygrana")

	def test_f_znaczniki_admin_zawiera_znacznik_kosztow(self: "TestCzyWidocznyIBezZnacznika") -> None:
		self.assertIn(ZNACZNIK_KOSZTY, ZNACZNIKI_ADMIN)

	def test_g_znacznik_zestawu_w_znacznikach_admin(self: "TestCzyWidocznyIBezZnacznika") -> None:
		self.assertIn(ZNACZNIK_ZESTAW, ZNACZNIKI_ADMIN)
		self.assertEqual(ZNACZNIK_ZESTAW, "[volteo:zestaw]")

	def test_g2_znacznik_rozliczenia_tylko_dla_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		self.assertIn(ZNACZNIK_ROZLICZENIE, ZNACZNIKI_ADMIN)
		text = f"{ZNACZNIK_ROZLICZENIE} Jan oznaczył wypłatę dla Handlowca"
		self.assertFalse(czy_widoczny(text, ["Volteo Backend"], ["System Manager", "Volteo Core Admin"]))
		self.assertTrue(czy_widoczny(text, ["Volteo Core Admin"], ["System Manager", "Volteo Core Admin"]))
		self.assertEqual(bez_znacznika(text), "Jan oznaczył wypłatę dla Handlowca")

	def test_h_zestaw_ukryty_przed_rola_bez_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_ZESTAW} Edycja zestawu. Dodano: Magazyn energii x 1."
		self.assertFalse(czy_widoczny(text, ["Volteo D2D Sales"], {"Volteo Core Admin", "System Manager"}))
		self.assertFalse(czy_widoczny(text, ["Volteo Backend"], {"Volteo Core Admin", "System Manager"}))

	def test_i_zestaw_widoczny_dla_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_ZESTAW} Edycja zestawu."
		self.assertTrue(czy_widoczny(text, ["Volteo Core Admin"], {"Volteo Core Admin", "System Manager"}))
		self.assertTrue(czy_widoczny(text, ["System Manager"], {"Volteo Core Admin", "System Manager"}))

	def test_j_bez_znacznika_zdejmuje_prefiks_zestawu(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_ZESTAW} Edycja zestawu. Cena: netto 1,00 -> 2,00 zł."
		self.assertEqual(bez_znacznika(text), "Edycja zestawu. Cena: netto 1,00 -> 2,00 zł.")

	def test_k_znacznik_d2d_ukryty_nie_jest_znacznikiem_admina(self: "TestCzyWidocznyIBezZnacznika") -> None:
		# ZNACZNIK_D2D_UKRYTY celowo NIE wchodzi do ZNACZNIKI_ADMIN: ma go ukrywac
		# tylko przed D2D (crm/api/activities.py::get_lead_activities), nie przed
		# wszystkimi poza administracja, jak robi czy_widoczny/ZNACZNIKI_ADMIN.
		self.assertNotIn(ZNACZNIK_D2D_UKRYTY, ZNACZNIKI_ADMIN)

	def test_l_czy_widoczny_ignoruje_znacznik_d2d_ukryty(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_D2D_UKRYTY} Czas do pierwszego kontaktu uzupełniony automatycznie z notatki: 01:30"
		self.assertTrue(czy_widoczny(text, ["Volteo D2D Sales"], ["System Manager", "Volteo Core Admin"]))
		self.assertTrue(czy_widoczny(text, [], ["System Manager"]))

	def test_m_bez_znacznika_zdejmuje_znacznik_d2d_ukryty(self: "TestCzyWidocznyIBezZnacznika") -> None:
		text = f"{ZNACZNIK_D2D_UKRYTY} Czas do pierwszego kontaktu uzupełniony automatycznie z notatki: 01:30"
		self.assertEqual(
			bez_znacznika(text),
			"Czas do pierwszego kontaktu uzupełniony automatycznie z notatki: 01:30",
		)


class TestTekstWidocznyDlaCC(unittest.TestCase):
	"""ops#93: linia oznaczona ZNACZNIK_CC pokazuje handlowcowi tekst zastępczy
	(nigdy nazwisko CC), a każdej innej roli tekst pełny bez znacznika."""

	def test_a_handlowiec_dostaje_tekst_zastepczy(self: "TestTekstWidocznyDlaCC") -> None:
		text = f"{ZNACZNIK_CC} przydzielono do CC: Anna Nowak"
		self.assertEqual(tekst_widoczny_dla(text, role=["Volteo D2D Sales"]), TEKST_ZASTEPCZY_CC_D2D)

	def test_b_admin_widzi_tekst_pelny_bez_znacznika(self: "TestTekstWidocznyDlaCC") -> None:
		text = f"{ZNACZNIK_CC} przydzielono do CC: Anna Nowak"
		self.assertEqual(
			tekst_widoczny_dla(text, role=["Volteo Core Admin"]), "przydzielono do CC: Anna Nowak"
		)

	def test_c_backend_widzi_tekst_pelny_bez_znacznika(self: "TestTekstWidocznyDlaCC") -> None:
		text = f"{ZNACZNIK_CC} Anna Nowak przekazał lead handlowcowi Jan Kowalski"
		self.assertEqual(
			tekst_widoczny_dla(text, role=["Volteo Backend"]),
			"Anna Nowak przekazał lead handlowcowi Jan Kowalski",
		)

	def test_d_cc_sam_widzi_tekst_pelny(self: "TestTekstWidocznyDlaCC") -> None:
		text = f"{ZNACZNIK_CC} przydzielono do CC: Anna Nowak"
		self.assertEqual(
			tekst_widoczny_dla(text, role=["Volteo Call Center"]), "przydzielono do CC: Anna Nowak"
		)

	def test_e_tekst_bez_znacznika_niezmieniony_dla_handlowca(self: "TestTekstWidocznyDlaCC") -> None:
		text = "zmieniono Status: Lead → Wygrana"
		self.assertEqual(tekst_widoczny_dla(text, role=["Volteo D2D Sales"]), text)

	def test_f_bez_znacznika_zdejmuje_tez_znacznik_cc(self: "TestTekstWidocznyDlaCC") -> None:
		text = f"{ZNACZNIK_CC} przydzielono do CC: Anna Nowak"
		self.assertEqual(bez_znacznika(text), "przydzielono do CC: Anna Nowak")


class TestCzyDokumentMaskujeCC(unittest.TestCase):
	"""Decyzja właściciela 2026-11-16 (ops#359): maskowanie tożsamości CC tylko na
	leadach, nigdy w szansie."""

	def test_a_lead_maskuje(self: "TestCzyDokumentMaskujeCC") -> None:
		self.assertTrue(czy_dokument_maskuje_cc("CRM Lead"))

	def test_b_zadanie_na_leadzie_maskuje(self: "TestCzyDokumentMaskujeCC") -> None:
		self.assertTrue(czy_dokument_maskuje_cc("CRM Task", "CRM Lead"))

	def test_c_szansa_i_audyty_nie_maskuja(self: "TestCzyDokumentMaskujeCC") -> None:
		for dt in ("CRM Deal", "Volteo Audyt", "Volteo Audyt CP"):
			self.assertFalse(czy_dokument_maskuje_cc(dt), dt)

	def test_d_zadanie_na_szansie_lub_bez_rodzica_nie_maskuje(self: "TestCzyDokumentMaskujeCC") -> None:
		self.assertFalse(czy_dokument_maskuje_cc("CRM Task", "CRM Deal"))
		self.assertFalse(czy_dokument_maskuje_cc("CRM Task", None))
		self.assertFalse(czy_dokument_maskuje_cc("CRM Task", ""))
		self.assertFalse(czy_dokument_maskuje_cc("CRM Task"))

	def test_e_puste_nie_maskuje(self: "TestCzyDokumentMaskujeCC") -> None:
		self.assertFalse(czy_dokument_maskuje_cc(None))
		self.assertFalse(czy_dokument_maskuje_cc(""))

	def test_f_rodzic_nie_dziala_dla_innych_typow(self: "TestCzyDokumentMaskujeCC") -> None:
		self.assertFalse(czy_dokument_maskuje_cc("CRM Deal", "CRM Lead"))


class TestMaskujAutoraCC(unittest.TestCase):
	"""Fix 2026-09-10 (decyzja właściciela): tożsamość autora wpisu/komentarza
	(owner/comment_by/comment_email/full_name/owner_name/user_image) musi być
	zamaskowana dla handlowca, gdy autor ma rolę Volteo Call Center -- osobny
	problem od tekstu śladu (TestTekstWidocznyDlaCC powyżej), bo nawet
	bezosobowy tekst nie chroni tożsamości, jeśli `owner` wpisu wciąż niesie
	prawdziwy e-mail CC (front rozwiązuje go na prawdziwe imię/awatar)."""

	def test_a_autor_cc_handlowiec_maskuje_wszystkie_pola(self: "TestMaskujAutoraCC") -> None:
		wpis = {
			"owner": "cc.test@proenergy.pro",
			"comment_by": "Oskar Testowy",
			"comment_email": "cc.test@proenergy.pro",
			"content": "Dzwoniłem, klient prosi o telefon jutro.",
			"user_image": "/files/oskar.jpg",
		}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wynik["owner"], AUTOR_ZASTEPCZY_CC)
		self.assertEqual(wynik["comment_by"], AUTOR_ZASTEPCZY_CC)
		self.assertEqual(wynik["comment_email"], AUTOR_ZASTEPCZY_CC)
		self.assertIsNone(wynik["user_image"])
		self.assertEqual(wynik["content"], wpis["content"])
		self.assertNotIn("cc.test@proenergy.pro", str(wynik))
		self.assertNotIn("Oskar", str(wynik))

	def test_b_autor_cc_admin_nie_maskuje(self: "TestMaskujAutoraCC") -> None:
		wpis = {"owner": "cc.test@proenergy.pro", "comment_by": "Oskar Testowy"}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=False)
		self.assertEqual(wynik["owner"], "cc.test@proenergy.pro")
		self.assertEqual(wynik["comment_by"], "Oskar Testowy")

	def test_c_autor_nie_cc_handlowiec_nie_maskuje(self: "TestMaskujAutoraCC") -> None:
		wpis = {"owner": "handlowiec@proenergy.pro", "comment_by": "Jan Kowalski"}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wynik["owner"], "handlowiec@proenergy.pro")
		self.assertEqual(wynik["comment_by"], "Jan Kowalski")

	def test_d_nie_mutuje_wejscia(self: "TestMaskujAutoraCC") -> None:
		wpis = {"owner": "cc.test@proenergy.pro"}
		maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wpis["owner"], "cc.test@proenergy.pro")

	def test_e_brakujace_pole_pomijane_bez_bledu(self: "TestMaskujAutoraCC") -> None:
		wpis = {"owner": "cc.test@proenergy.pro", "content": "tresc"}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertNotIn("comment_by", wynik)
		self.assertNotIn("user_image", wynik)

	def test_f_autor_bez_ownera_uzywa_comment_email(self: "TestMaskujAutoraCC") -> None:
		wpis = {"comment_email": "cc.test@proenergy.pro", "comment_by": "Oskar Testowy"}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wynik["comment_email"], AUTOR_ZASTEPCZY_CC)
		self.assertEqual(wynik["comment_by"], AUTOR_ZASTEPCZY_CC)

	def test_g_wpis_wersji_lead_owner_maskuje_ownera_nie_dane(self: "TestMaskujAutoraCC") -> None:
		"""Fix 2026-09-10 (druga runda, po klik-teście): przekaz_handlowcowi
		zapisuje lead_owner przez doc.save(), co tworzy Version z ownerem = CC
		-- kształt dokładnie taki, jaki get_lead_activities buduje z pętli po
		docinfo.versions. Musi zamaskować `owner`, ale NIE wolno ruszyć
		`data` (tam jest nazwisko HANDLOWCA, nie CC)."""
		wpis = {
			"activity_type": "added",
			"owner": "cc.test@proenergy.pro",
			"data": {
				"field": "lead_owner",
				"field_label": "Przypisany handlowiec",
				"value": "handlowiec.test@proenergy.pro",
			},
			"is_lead": True,
			"options": "User",
		}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wynik["owner"], AUTOR_ZASTEPCZY_CC)
		self.assertEqual(wynik["data"], wpis["data"])
		self.assertNotIn("cc.test@proenergy.pro", str(wynik))

	def test_h_wpis_utworzenia_leada_przez_cc_maskuje_ownera(self: "TestMaskujAutoraCC") -> None:
		"""Wpis "created this lead" przechodzi przez tę samą funkcję co Version/
		comment/info_logs -- gdyby lead kiedyś powstał z konta CC, handlowiec
		nie ma zobaczyć kto go utworzył."""
		wpis = {"activity_type": "creation", "owner": "cc.test@proenergy.pro", "data": "created this lead", "is_lead": True}
		wynik = maskuj_autora_cc(wpis, autorzy_cc={"cc.test@proenergy.pro"}, maskuj=True)
		self.assertEqual(wynik["owner"], AUTOR_ZASTEPCZY_CC)


class TestRozniceplikowAudytu(unittest.TestCase):
	SLOTY: ClassVar[dict[str, str]] = {
		"dok_umowa": "Umowa na obsługę dotacji",
		"dok_zaswiadczenie": "Zaświadczenie GOPS",
	}

	def test_a_dodano_slot(self: "TestRozniceplikowAudytu") -> None:
		wynik = roznice_plikow_audytu({}, {"dok_umowa": "/files/a.pdf"}, [], [], self.SLOTY)
		self.assertEqual(wynik, ["dodano dokument audytu: Umowa na obsługę dotacji"])

	def test_b_usunieto_slot(self: "TestRozniceplikowAudytu") -> None:
		wynik = roznice_plikow_audytu({"dok_umowa": "/files/a.pdf"}, {}, [], [], self.SLOTY)
		self.assertEqual(wynik, ["usunięto dokument audytu: Umowa na obsługę dotacji"])

	def test_c_zmieniono_slot(self: "TestRozniceplikowAudytu") -> None:
		wynik = roznice_plikow_audytu(
			{"dok_umowa": "/files/a.pdf"}, {"dok_umowa": "/files/b.pdf"}, [], [], self.SLOTY
		)
		self.assertEqual(wynik, ["zmieniono dokument audytu: Umowa na obsługę dotacji"])

	def test_d_zdjecia_rozne_daje_linie(self: "TestRozniceplikowAudytu") -> None:
		wynik = roznice_plikow_audytu({}, {}, ["/f/1.jpg"], ["/f/1.jpg", "/f/2.jpg"], self.SLOTY)
		self.assertEqual(wynik, ["zmieniono zdjęcia audytu"])

	def test_e_zdjecia_takie_same_nie_daje_linii(self: "TestRozniceplikowAudytu") -> None:
		wynik = roznice_plikow_audytu({}, {}, ["/f/1.jpg"], ["/f/1.jpg"], self.SLOTY)
		self.assertEqual(wynik, [])

	def test_f_brak_zmian_daje_pusta_liste(self: "TestRozniceplikowAudytu") -> None:
		self.assertEqual(roznice_plikow_audytu({"a": "x"}, {"a": "x"}, [], [], {}), [])

	def test_g_nie_mutuje_argumentow(self: "TestRozniceplikowAudytu") -> None:
		stare = {"dok_umowa": "/files/a.pdf"}
		nowe = {"dok_umowa": "/files/b.pdf"}
		stare_zdj = ["/f/1.jpg"]
		nowe_zdj = ["/f/2.jpg"]
		stare_kopia, nowe_kopia = dict(stare), dict(nowe)
		roznice_plikow_audytu(stare, nowe, stare_zdj, nowe_zdj, self.SLOTY)
		self.assertEqual(stare, stare_kopia)
		self.assertEqual(nowe, nowe_kopia)


class TestPolaUmowyDoPokazania(unittest.TestCase):
	T0 = "2026-11-17 10:00:00.000000"

	def test_pasujacy_slad_usuwa_pola_wplaty(self: "TestPolaUmowyDoPokazania") -> None:
		wynik = pola_umowy_do_pokazania(
			["wklad_wlasny_pln", "kwota_kredytu_pln", "finansowanie"],
			self.T0,
			"a@x.pl",
			[("2026-11-17 10:00:02.500000", "a@x.pl")],
		)
		self.assertEqual(wynik, ["finansowanie"])

	def test_tylko_pola_wplaty_daja_pusta_liste(self: "TestPolaUmowyDoPokazania") -> None:
		wynik = pola_umowy_do_pokazania(
			["wklad_wlasny_pln", "kwota_kredytu_pln"], self.T0, "a@x.pl", [(self.T0, "a@x.pl")]
		)
		self.assertEqual(wynik, [])

	def test_bez_sladu_inny_autor_lub_za_daleko_pola_zostaja(self: "TestPolaUmowyDoPokazania") -> None:
		pola = ["wklad_wlasny_pln", "kwota_kredytu_pln"]
		self.assertEqual(pola_umowy_do_pokazania(pola, self.T0, "a@x.pl", []), pola)
		self.assertEqual(pola_umowy_do_pokazania(pola, self.T0, "a@x.pl", [(self.T0, "b@x.pl")]), pola)
		self.assertEqual(
			pola_umowy_do_pokazania(pola, self.T0, "a@x.pl", [("2026-11-17 10:00:30", "a@x.pl")]), pola
		)

	def test_pola_bez_wplaty_nietkniete_i_obsluga_datetime(self: "TestPolaUmowyDoPokazania") -> None:
		t = datetime.datetime(2026, 11, 17, 10, 0, 0)
		self.assertEqual(pola_umowy_do_pokazania(["finansowanie"], t, "a@x.pl", [(t, "a@x.pl")]), ["finansowanie"])
		self.assertEqual(
			pola_umowy_do_pokazania(["wklad_wlasny_pln"], t, "a@x.pl", [(t + datetime.timedelta(seconds=3), "a@x.pl")]),
			[],
		)

	def test_zly_format_czasu_nie_ukrywa_pol(self: "TestPolaUmowyDoPokazania") -> None:
		pola = ["wklad_wlasny_pln"]
		self.assertEqual(pola_umowy_do_pokazania(pola, "zly", "a@x.pl", [(self.T0, "a@x.pl")]), pola)


class TestTekstSladu(unittest.TestCase):
	def test_a_podzadanie_bez_notatki(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("podzadanie", label="Audyt zlecony", stan="accepted"),
			'ustawiono stan podzadania „Audyt zlecony” na: accepted',
		)

	def test_b_podzadanie_z_notatka(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("podzadanie", label="Audyt zlecony", stan="error", note="brak kontaktu"),
			'ustawiono stan podzadania „Audyt zlecony” na: error — „brak kontaktu”',
		)

	def test_c_podzadanie_cofniete(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("podzadanie", label="Audyt zlecony", stan="accepted", cofnieto=True),
			"cofnięto stan podzadania: Audyt zlecony",
		)

	def test_c2_pozycja_etapu_bez_notatki(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("pozycja_etapu", label="Sprz\u0119t u klienta", stan="accepted"),
			"oznaczono pozycj\u0119 \u201eSprz\u0119t u klienta\u201d: Zaakceptowano",
		)
		for stan, etykieta in (
			("waiting", "Oczekuje"),
			("error", "B\u0142\u0105d"),
			("nd", "Nie dotyczy"),
		):
			self.assertTrue(tekst_sladu("pozycja_etapu", label="X", stan=stan).endswith(f": {etykieta}"))

	def test_c3_pozycja_etapu_z_notatka_i_cofnieta(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("pozycja_etapu", label="X", stan="error", note="brak kontaktu"),
			"oznaczono pozycj\u0119 \u201eX\u201d: B\u0142\u0105d, notatka: \u201ebrak kontaktu\u201d",
		)
		self.assertEqual(
			tekst_sladu("pozycja_etapu", label="X", stan="accepted", cofnieto=True),
			"wyczyszczono status pozycji \u201eX\u201d",
		)

	def test_c4_finansowanie_forma(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("finansowanie_forma", forma="100% Kredyt"),
			"ustawiono form\u0119 finansowania: 100% Kredyt",
		)
		self.assertEqual(tekst_sladu("finansowanie_forma", forma=""), "wyczyszczono form\u0119 finansowania")
		self.assertEqual(tekst_sladu("finansowanie_forma", forma=None), "wyczyszczono form\u0119 finansowania")

	def test_d_autenti_wyslano_umowe(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("autenti_wyslano", dokument="umowę"), "wysłano umowę do podpisu Autenti")
		self.assertEqual(
			tekst_sladu("wplata_z_umowy", stara="15000", nowa="10000.5"),
			"zmieniono wpłatę własną względem oferty z 15 000,00 zł na 10 000,50 zł",
		)
		self.assertEqual(
			tekst_sladu("wplata_z_umowy", stara=None, nowa="1234567.891"),
			"zmieniono wpłatę własną względem oferty z 0,00 zł na 1 234 567,89 zł",
		)

	def test_e_autenti_wyslano_kredyt(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("autenti_wyslano", dokument="formularz kredytowy"),
			"wysłano formularz kredytowy do podpisu Autenti",
		)

	def test_f_autenti_status(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("autenti_status", dokument="umowę", status="Podpisana"),
			"Autenti: umowę — Podpisana",
		)

	def test_g_autenti_pdf(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("autenti_pdf", dokument="umowę"), "podpięto podpisany PDF (umowę)")

	def test_umowa_blokada_slady(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("umowa_pierwszy_podpis"), "Autenti: pierwszy podpis na umowie, formularz zablokowany"
		)
		self.assertEqual(tekst_sladu("umowa_odblokowano"), "odblokowano formularz umowy")
		self.assertEqual(tekst_sladu("umowa_zablokowano"), "ponownie zablokowano formularz umowy")

	def test_h_umowa_utworzono(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("umowa_utworzono"), "utworzono umowę (formularz roboczy)")

	def test_i_umowa_pdf(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("umowa_pdf"), "wygenerowano PDF umowy")

	def test_j_kredyt_utworzono(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("kredyt_utworzono"), "utworzono formularz kredytowy")

	def test_k_kredyt_pdf(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("kredyt_pdf"), "wygenerowano PDF formularza kredytowego")

	def test_k1_kredyt_utworzono_z_wnioskodawca(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kredyt_utworzono", wnioskodawca="Kowalski Jan"),
			"utworzono formularz kredytowy (Kowalski Jan)",
		)

	def test_k2_kredyt_utworzono_wnioskodawca_none_daje_stary_tekst(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kredyt_utworzono", wnioskodawca=None),
			"utworzono formularz kredytowy",
		)

	def test_k3_kredyt_pdf_z_wnioskodawca(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kredyt_pdf", wnioskodawca="Kowalski Jan"),
			"wygenerowano PDF formularza kredytowego (Kowalski Jan)",
		)

	def test_k4_kredyt_pdf_wnioskodawca_none_daje_stary_tekst(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kredyt_pdf", wnioskodawca=None),
			"wygenerowano PDF formularza kredytowego",
		)

	def test_v1_kredyt_status_finansowania_zmiana_z_wnioskodawca(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"kredyt_status_finansowania",
				wnioskodawca="Kowalski Jan",
				stary="Procesowane",
				nowy="Zaakceptowane",
			),
			"status finansowania: Procesowane → Zaakceptowane (Kowalski Jan)",
		)

	def test_v2_kredyt_status_finansowania_bez_wnioskodawcy(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"kredyt_status_finansowania",
				wnioskodawca=None,
				stary="Procesowane",
				nowy="Odrzucone",
			),
			"status finansowania: Procesowane → Odrzucone",
		)

	def test_v3_kredyt_status_finansowania_stary_pusty_daje_ustawiono(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"kredyt_status_finansowania",
				wnioskodawca="Kowalski Jan",
				stary="",
				nowy="Procesowane",
			),
			"ustawiono status finansowania: Procesowane (Kowalski Jan)",
		)

	def test_v4_kredyt_status_finansowania_stary_none_jak_puste(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"kredyt_status_finansowania",
				wnioskodawca=None,
				stary=None,
				nowy="Procesowane",
			),
			"ustawiono status finansowania: Procesowane",
		)

	def test_w1_status_zakladki_osd_zmiana_ze_strzalka(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"status_zakladki",
				zakladka="OSD",
				stary="Zgłoszenie wysłane",
				nowy="Zakończone",
			),
			"status OSD: Zgłoszenie wysłane → Zakończone",
		)

	def test_w2_status_zakladki_dotacja_pierwsze_ustawienie(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"status_zakladki",
				zakladka="Dotacja",
				stary=None,
				nowy="Wniosek złożony",
			),
			"ustawiono status dotacji: Wniosek złożony",
		)

	def test_w3_status_zakladki_nieznana_zakladka_rzuca_value_error(self: "TestTekstSladu") -> None:
		with self.assertRaises(ValueError):
			tekst_sladu("status_zakladki", zakladka="Umowa", stary=None, nowy="cokolwiek")

	def test_l_koszty_nigdy_nie_niesie_kwot(self: "TestTekstSladu") -> None:
		text = tekst_sladu("koszty", pozycje=3, dodatkowe=1)
		self.assertEqual(text, f"{ZNACZNIK_KOSZTY} zaktualizowano koszty rzeczywiste (3 pozycji, 1 dodatkowych)")
		self.assertTrue(text.startswith(ZNACZNIK_KOSZTY))

	def test_l2_koszty_plan_nigdy_nie_niesie_kwot(self: "TestTekstSladu") -> None:
		text = tekst_sladu("koszty_plan", pozycje=2, suma=False)
		self.assertEqual(text, f"{ZNACZNIK_KOSZTY} zaktualizowano koszty planowane (2 pozycji)")
		self.assertTrue(text.startswith(ZNACZNIK_KOSZTY))
		self.assertEqual(
			tekst_sladu("koszty_plan", pozycje=1, suma=True),
			f"{ZNACZNIK_KOSZTY} zaktualizowano koszty planowane (1 pozycji, z korektą sumy)",
		)
		self.assertFalse(any(znak.isdigit() for znak in tekst_sladu("koszty_plan", pozycje=0, suma=False).split("(")[0]))

	def test_l3_koszty_marze_bez_kwot(self: "TestTekstSladu") -> None:
		text = tekst_sladu("koszty_marze", pozycje=2)
		self.assertEqual(text, f"{ZNACZNIK_KOSZTY} zaktualizowano składniki marży planowej (2 pozycji)")

	def test_m_status_auto(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("status_auto", automatyzacja="Umowa Wygenerowana", stary="Lead", nowy="Umowa Wygenerowana"),
			"status zmieniony automatycznie (Umowa Wygenerowana): Lead → Umowa Wygenerowana",
		)

	def test_m2_zadanie_auto(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu(
				"zadanie_auto",
				automatyzacja="zadanie audyt przeslany",
				tytul="Audyt OZE: Jan Kowalski",
				liczba=2,
			),
			"zadanie utworzone automatycznie (zadanie audyt przeslany): "
			"„Audyt OZE: Jan Kowalski”, odbiorcy: 2",
		)

	def test_m3_czas_kontaktu_auto(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("czas_kontaktu_auto", gg_mm="01:30"),
			"Czas do pierwszego kontaktu uzupełniony automatycznie z notatki: 01:30",
		)

	def test_n_kalkulator_oze(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kalkulator_oze", moc_kw=6.5, pozycje=12),
			"utworzono szansę z kalkulatora OZE: 6.5 kW, 12 pozycji zestawu",
		)

	def test_n2_kalkulator_oze_nowy(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kalkulator_oze_nowy", rodzaj_instalacji="Pompa ciepła", pozycje=3),
			"utworzono szansę z kalkulatora OZE (Pompa ciepła): 3 pozycji zestawu",
		)

	def test_o_kalkulator_cp(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("kalkulator_cp", pozycje=4),
			"utworzono szansę z kalkulatora Czyste Powietrze: 4 pozycji zestawu",
		)

	def test_p_audyt_plik_dodano(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("audyt_plik", akcja="dodano", etykieta="Zdjęcia"),
			"dodano dokument audytu: Zdjęcia",
		)

	def test_q_audyt_plik_nieznana_akcja(self: "TestTekstSladu") -> None:
		with self.assertRaises(ValueError):
			tekst_sladu("audyt_plik", akcja="cos innego", etykieta="X")

	def test_montaz_plik_dodano(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("montaz_plik", akcja="dodano", sekcja="protokół montażu", nazwa="protokol.pdf"),
			"dodano protokół montażu: protokol.pdf",
		)

	def test_montaz_plik_usunieto(self: "TestTekstSladu") -> None:
		self.assertEqual(
			tekst_sladu("montaz_plik", akcja="usunięto", sekcja="zdjęcie z realizacji", nazwa="IMG_1.jpg"),
			"usunięto zdjęcie z realizacji: IMG_1.jpg",
		)

	def test_montaz_plik_nieznana_akcja(self: "TestTekstSladu") -> None:
		with self.assertRaises(ValueError):
			tekst_sladu("montaz_plik", akcja="zmieniono", sekcja="x", nazwa="y")

	def test_r_audyt_zdjecia(self: "TestTekstSladu") -> None:
		self.assertEqual(tekst_sladu("audyt_zdjecia"), "zmieniono zdjęcia audytu")

	def test_s_nieznany_rodzaj_daje_value_error(self: "TestTekstSladu") -> None:
		with self.assertRaises(ValueError):
			tekst_sladu("cos_nieznanego")

	def test_t_cc_przydzial_niesie_znacznik_i_nazwisko(self: "TestTekstSladu") -> None:
		text = tekst_sladu("cc_przydzial", cc_full_name="Anna Nowak")
		self.assertTrue(text.startswith(ZNACZNIK_CC))
		self.assertIn("Anna Nowak", text)

	def test_u_cc_przekazanie_niesie_znacznik_oba_nazwiska(self: "TestTekstSladu") -> None:
		text = tekst_sladu("cc_przekazanie", cc_full_name="Anna Nowak", handlowiec_full_name="Jan Kowalski")
		self.assertTrue(text.startswith(ZNACZNIK_CC))
		self.assertIn("Anna Nowak", text)
		self.assertIn("Jan Kowalski", text)

	def test_v_cc_odpiecie_nazywa_handlowca_bez_znacznika_cc(self: "TestTekstSladu") -> None:
		text = tekst_sladu("cc_odpiecie", handlowiec_full_name="Jan Kowalski")
		self.assertEqual(text, "odpięto handlowca Jan Kowalski od leada")
		self.assertFalse(text.startswith(ZNACZNIK_CC))

	def test_w_przypisanie_handlowca_bez_znacznika_cc(self: "TestTekstSladu") -> None:
		text = tekst_sladu("przypisanie_handlowca", kto_full_name="Ewa Biuro", handlowiec_full_name="Jan Kowalski")
		self.assertEqual(text, "Ewa Biuro przypisał lead handlowcowi Jan Kowalski")
		self.assertFalse(text.startswith(ZNACZNIK_CC))


class TestEtykietaWnioskodawcy(unittest.TestCase):
	def test_a_nazwisko_i_imiona_sklejone_spacja(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy("Kowalski", "Jan"), "Kowalski Jan")

	def test_b_przycina_biale_znaki_z_brzegow(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy("  Kowalski  ", "  Jan  "), "Kowalski Jan")

	def test_c_oba_puste_daja_bez_wnioskodawcy(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy("", ""), "bez wnioskodawcy")

	def test_d_oba_none_daja_bez_wnioskodawcy(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy(None, None), "bez wnioskodawcy")

	def test_e_tylko_nazwisko(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy("Kowalski", None), "Kowalski")

	def test_f_tylko_imiona(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy(None, "Jan"), "Jan")

	def test_g_nazwisko_puste_string_imiona_none(self: "TestEtykietaWnioskodawcy") -> None:
		self.assertEqual(etykieta_wnioskodawcy("", None), "bez wnioskodawcy")


@unittest.skipIf(
	importlib.util.find_spec("frappe") is not None,
	"frappe zainstalowane: test sprawdza tylko lokalny import w zapisz_slad bez frappe",
)
class TestZapiszSladBezFrappe(unittest.TestCase):
	def test_a_wywolanie_bez_frappe_rzuca_import_error(self: "TestZapiszSladBezFrappe") -> None:
		# frappe nie jest zainstalowane lokalnie -- funkcja MUSI robić import lokalny
		# (a nie na poziomie modułu), inaczej cały moduł nie zaimportowałby się w ogóle.
		with self.assertRaises(ImportError):
			zapisz_slad("CRM-DEAL-2026-00001", "tekst")

	def test_b_doctype_lead_tez_rzuca_import_error(self: "TestZapiszSladBezFrappe") -> None:
		# Nowy parametr `doctype` (ops#93) nie zmienia tego, że funkcja wciąż robi
		# import frappe lokalnie -- ImportError bez frappe zainstalowanego, niezależnie
		# od wartości doctype.
		with self.assertRaises(ImportError):
			zapisz_slad("LEAD-2026-00001", "tekst", doctype="CRM Lead")


class TestCzyPoleWidoczne(unittest.TestCase):
	def test_brak_lub_zero_zawsze_widoczne(self: "TestCzyPoleWidoczne") -> None:
		self.assertTrue(czy_pole_widoczne(None, []))
		self.assertTrue(czy_pole_widoczne(0, []))
		self.assertTrue(czy_pole_widoczne("0", [1]))

	def test_wyzszy_permlevel_wymaga_odczytu(self: "TestCzyPoleWidoczne") -> None:
		self.assertFalse(czy_pole_widoczne(3, [0, 1, 2]))
		self.assertTrue(czy_pole_widoczne(3, [0, 3]))
		self.assertTrue(czy_pole_widoczne("3", (0, 3)))

	def test_zly_permlevel_ukryty(self: "TestCzyPoleWidoczne") -> None:
		self.assertFalse(czy_pole_widoczne("abc", [0, 3]))


if __name__ == "__main__":
	unittest.main()
