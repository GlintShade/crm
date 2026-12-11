# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

import datetime
import unittest

from crm.volteo_kolejny_kontakt import (
	BLAD_BRAK_DATY,
	KLUCZ_DECYZJA,
	KLUCZ_ODLOZONE,
	MAKS_DLUGOSC_TRESCI,
	STATUS_REGULY,
	STATUSY_Z_DATA,
	TRESCI_DOMYSLNE,
	czy_lead_w_zakresie,
	klucz_rezerwacji_sms,
	nazwa_klienta,
	tresc_dzwonka,
	tresc_reguly,
	tresc_sms,
	waliduj_kolejny_kontakt,
	waliduj_tresc,
)

MYSLNIKI = (chr(0x2014), chr(0x2013))


class TestStale(unittest.TestCase):
	def test_statusy_regul(self):
		self.assertEqual(STATUS_REGULY, {KLUCZ_DECYZJA: "Decyzja", KLUCZ_ODLOZONE: "Odłożone"})

	def test_teksty_domyslne_remka(self):
		self.assertEqual(
			TRESCI_DOMYSLNE[KLUCZ_DECYZJA],
			"Dziś jest dzień decyzji! Klient {klient} miał podjąć decyzję w sprawie Twojej oferty. "
			"Zadzwoń, ustal wynik i zaktualizuj status.",
		)
		self.assertEqual(
			TRESCI_DOMYSLNE[KLUCZ_ODLOZONE],
			"Czas wrócić do rozmowy! Umówiłeś się z klientem {klient} na kontakt właśnie dziś. "
			"Zadzwoń i ustal dalsze kroki.",
		)
		for tekst in TRESCI_DOMYSLNE.values():
			for m in MYSLNIKI:
				self.assertNotIn(m, tekst)
			self.assertIsNone(waliduj_tresc(tekst)[1])


class TestTrescReguly(unittest.TestCase):
	def test_pusta_daje_domyslna(self):
		for pusta in (None, "", "   ", 0):
			self.assertEqual(tresc_reguly(KLUCZ_DECYZJA, pusta), TRESCI_DOMYSLNE[KLUCZ_DECYZJA])

	def test_zapisana_wygrywa(self):
		self.assertEqual(tresc_reguly(KLUCZ_ODLOZONE, "  Zadzwoń do {klient}  "), "Zadzwoń do {klient}")

	def test_nieznany_klucz(self):
		self.assertEqual(tresc_reguly("inna", None), "")


class TestWalidacja(unittest.TestCase):
	def test_pusta_to_domyslna_bez_bledu(self):
		self.assertEqual(waliduj_tresc(""), ("", None))
		self.assertEqual(waliduj_tresc("   "), ("", None))
		self.assertEqual(waliduj_tresc(None), ("", None))

	def test_poprawna_przycieta(self):
		self.assertEqual(waliduj_tresc("  Hej {klient}  "), ("Hej {klient}", None))

	def test_bez_placeholdera_dozwolona(self):
		self.assertEqual(waliduj_tresc("Zadzwoń dziś."), ("Zadzwoń dziś.", None))

	def test_nieznany_placeholder(self):
		tresc, blad = waliduj_tresc("Hej {telefon}")
		self.assertEqual(tresc, "")
		self.assertIn("{telefon}", blad)
		self.assertIn("{klient}", blad)
		self.assertNotIn("SMS", blad)

	def test_za_dluga(self):
		self.assertIsNone(waliduj_tresc("a" * MAKS_DLUGOSC_TRESCI)[1])
		self.assertIsNotNone(waliduj_tresc("a" * (MAKS_DLUGOSC_TRESCI + 1))[1])

	def test_nie_tekst(self):
		self.assertIsNotNone(waliduj_tresc(123)[1])


class TestTresci(unittest.TestCase):
	def test_dzwonek_podstawia_klienta(self):
		self.assertEqual(tresc_dzwonka("Klient {klient} dziś.", "Jan Kowalski"), "Klient Jan Kowalski dziś.")

	def test_dzwonek_escape_klienta_i_szablonu(self):
		tekst = tresc_dzwonka("<b>{klient}</b>", "<script>alert(1)</script>")
		self.assertNotIn("<", tekst)
		self.assertIn("&lt;script&gt;", tekst)

	def test_dzwonek_pusty_szablon(self):
		self.assertEqual(tresc_dzwonka("", "Jan"), "")

	def test_dzwonek_klamry_w_nazwie_nie_rozwijane(self):
		self.assertEqual(tresc_dzwonka("{klient}!", "Jan {klient}"), "Jan {klient}!")

	def test_dzwonek_nieznane_klamry_zostaja(self):
		self.assertEqual(tresc_dzwonka("{inne} {klient}", "Jan"), "{inne} Jan")

	def test_sms_transliteracja(self):
		tresc, ostrzezenie = tresc_sms(TRESCI_DOMYSLNE[KLUCZ_DECYZJA], "Łucja Żółć")
		self.assertIn("Lucja Zolc", tresc)
		self.assertTrue(tresc.startswith("Dzis jest dzien decyzji!"))
		self.assertTrue(tresc.isascii())
		self.assertIsNone(ostrzezenie)

	def test_nazwa_klienta_fallback(self):
		self.assertEqual(nazwa_klienta("  Jan  ", "CRM-LEAD-1"), "Jan")
		self.assertEqual(nazwa_klienta("", "CRM-LEAD-1"), "CRM-LEAD-1")
		self.assertEqual(nazwa_klienta(None, "CRM-LEAD-1"), "CRM-LEAD-1")


class TestZakres(unittest.TestCase):
	def test_zakres(self):
		self.assertTrue(czy_lead_w_zakresie(0, 0))
		self.assertTrue(czy_lead_w_zakresie(None, None))
		self.assertFalse(czy_lead_w_zakresie(1, 0))
		self.assertFalse(czy_lead_w_zakresie(0, 1))
		self.assertFalse(czy_lead_w_zakresie("1", 0))

	def test_klucz_rezerwacji_zawiera_dzien(self):
		a = klucz_rezerwacji_sms(KLUCZ_DECYZJA, "L1", "u@x.pl", "2026-12-11")
		b = klucz_rezerwacji_sms(KLUCZ_DECYZJA, "L1", "u@x.pl", "2026-12-12")
		self.assertNotEqual(a, b)


if __name__ == "__main__":
	unittest.main()


class TestWymaganaData(unittest.TestCase):
	"""ops#462: status Decyzja albo Odłożone wymaga daty kolejnego kontaktu."""

	def w(self, sp, sn, dp, dn, nowy=False):
		return waliduj_kolejny_kontakt(sp, sn, dp, dn, nowy)

	def test_statusy(self):
		self.assertEqual(STATUSY_Z_DATA, frozenset({"Decyzja", "Odłożone"}))

	def test_zmiana_statusu_bez_daty_blad(self):
		for s in ("Decyzja", "Odłożone"):
			for pusta in (None, "", "  "):
				self.assertEqual(self.w("", s, None, pusta), BLAD_BRAK_DATY, (s, pusta))
		self.assertEqual(self.w("Decyzja", "Odłożone", None, None), BLAD_BRAK_DATY)

	def test_zmiana_statusu_z_data_ok(self):
		self.assertIsNone(self.w("", "Decyzja", None, "2026-12-12"))
		self.assertIsNone(self.w("Umowa", "Odłożone", None, datetime.date(2026, 12, 12)))

	def test_wyczyszczona_data_blad(self):
		self.assertEqual(self.w("Odłożone", "Odłożone", "2026-12-12", None), BLAD_BRAK_DATY)
		self.assertEqual(self.w("Decyzja", "Decyzja", datetime.date(2026, 12, 12), ""), BLAD_BRAK_DATY)

	def test_stary_lead_bez_zmian_ok(self):
		self.assertIsNone(self.w("Decyzja", "Decyzja", None, None))
		self.assertIsNone(self.w("Odłożone", "Odłożone", "", None))

	def test_inne_statusy_ok(self):
		for s in ("", None, "Umowa", "Odmowa", "Nie odbyło się"):
			self.assertIsNone(self.w("Decyzja", s, "2026-12-12", None), s)

	def test_nowy_lead(self):
		self.assertEqual(self.w(None, "Decyzja", None, None, nowy=True), BLAD_BRAK_DATY)
		self.assertIsNone(self.w(None, "Decyzja", None, "2026-12-12", nowy=True))
		self.assertIsNone(self.w(None, None, None, None, nowy=True))

	def test_data_przeszla_ok(self):
		self.assertIsNone(self.w("", "Odłożone", None, "2020-01-01"))
