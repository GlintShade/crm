import unittest

from crm.volteo_powiadomienie_cc import tekst_dzwonka, wybierz_odbiorcow, zbuduj_okienko


class TestOdbiorcy(unittest.TestCase):
	def test_filtry_i_dedupe(self):
		k = [("a@x", 1), ("Administrator", 1), ("Guest", 1), ("b@x", 0), ("a@x", 1), ("me@x", 1), ("c@x", 1), (None, 1)]
		self.assertEqual(wybierz_odbiorcow(k, "me@x"), ["a@x", "c@x"])


class TestOkienko(unittest.TestCase):
	def _l(self, **kw):
		return {"first_name": "Jan", "last_name": "Kowalski", "mobile_no": "500", **kw}

	def test_pv_me_stare(self):
		o = zbuduj_okienko("L1", self._l(custom_posiadane_produkty="PV+ME", custom_zasady_dotacji="Stare zasady", custom_kampania_fb="Gorzów 12.2026"))
		self.assertEqual((o["produkty"], o["zasady"]), (["PV", "ME"], "Stare zasady"))
		self.assertEqual((o["imie"], o["telefon"], o["region"], o["produkt_reklamy"]), ("Jan Kowalski", "500", "Gorzów 12.2026", ""))

	def test_pv_produkt_reklamy(self):
		o = zbuduj_okienko("L1", self._l(custom_posiadane_produkty="PV", custom_zasady_dotacji="Nowe zasady", custom_produkt_procesu="Pompa"))
		self.assertEqual((o["produkty"], o["zasady"], o["produkt_reklamy"]), (["PV"], "Nowe zasady", "Pompa"))

	def test_me_bez_zasad_i_brak_pv(self):
		o = zbuduj_okienko("L", self._l(custom_posiadane_produkty="ME", custom_zasady_dotacji="Nowe zasady"))
		self.assertEqual((o["produkty"], o["zasady"]), (["ME"], ""))
		o = zbuduj_okienko("L", {"first_name": None, "last_name": "K", "custom_zasady_dotacji": "Nowe zasady"})
		self.assertEqual((o["produkty"], o["zasady"], o["imie"], o["region"]), (["BRAK PV"], "", "K", ""))

	def test_tekst_ucieka(self):
		o = zbuduj_okienko("L", self._l(last_name="<b>", custom_kampania_fb="A&B"))
		self.assertIn("Jan &lt;b&gt;, A&amp;B", tekst_dzwonka(o))
		self.assertFalse(tekst_dzwonka(zbuduj_okienko("L", self._l())).endswith(","))


if __name__ == "__main__":
	unittest.main()
