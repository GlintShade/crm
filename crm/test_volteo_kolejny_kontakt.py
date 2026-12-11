# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

import unittest

from crm.volteo_kolejny_kontakt import (
	KLUCZ_DECYZJA,
	KLUCZ_ODLOZONE,
	MAKS_DLUGOSC_TRESCI,
	STATUS_REGULY,
	TRESCI_DOMYSLNE,
	czy_lead_w_zakresie,
	klucz_rezerwacji_sms,
	nazwa_klienta,
	tresc_dzwonka,
	tresc_reguly,
	tresc_sms,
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
