# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""
Leady z formularzy Meta przez powiadomienia `leadgen` (ops#437)
================================================================

Po końcu współpracy z agencją (jej scenariusz Make wołał `crm.api.leady_webhook.przyjmij`)
Meta sama wysyła powiadomienie o każdym nowym leadzie strony na adres:

	https://crm.proenergy.pro/api/method/crm.api.leady_meta.webhook

- `GET` to weryfikacja adresu przy zapisie webhooka w aplikacji Meta: odpowiedź `hub.challenge`
  jako czysty tekst, gdy `hub.verify_token` zgadza się z `meta_webhook_verify_token`.
- `POST` niesie samo ID leada. Endpoint jest publiczny i niczemu w treści nie ufa: ID trafia
  do kolejki, a zadanie `pobierz_i_przyjmij` pobiera lead z Graph API własnym tokenem. Fałszywe
  ID nie przejdzie, więc sekret aplikacji (podpis `X-Hub-Signature-256`) nie jest potrzebny na
  serwerze.

Lead idzie dalej tą samą ścieżką co webhook Make (`przyjmij_ladunek`): segment, etykieta regionu,
scalanie po telefonie, przydział według reguł obszaru, SMS powitalny i dyżurny.

Etykiety kampanii i mapowanie pytań formularza ustawia admin na stronie
`/app/volteo-leady-meta-ustawienia` (Single `Volteo Leady Meta Ustawienia`, skrypt
`ops/crm-leady-meta-ustawienia.py`), bez nowego obrazu. Zadanie czyta ją przy każdym leadzie.
Brak doctype albo pusta tabela: etykieta to nazwa zestawu reklam, pola według
`POLA_FORMULARZA_DOMYSLNE`.

Konfiguracja w `site_config.json` (`bench --site <site> set-config`):
- `meta_leady_token`: token użytkownika systemowego "CRM leady" tylko do odczytu
  (`leads_retrieval`, `pages_show_list`, `pages_read_engagement`, `ads_read`),
- `meta_webhook_verify_token`: dowolny losowy tekst, ten sam co w ustawieniach webhooka w Meta,
- `meta_strona_id` (opcjonalnie): ID strony, domyślnie ProEnergy.

Token jedzie w nagłówku `Authorization`, nie w adresie, więc nie trafia do treści wyjątków ani
do Error Log. Rdzeń mapowania jest w `crm/volteo_leady_webhook.py` (bez `frappe`).
"""

import json
import time

import frappe
import requests
from werkzeug.wrappers import Response

from crm.api.leady_webhook import przyjmij_ladunek
from crm.api.limit_zadan import rate_limit
from crm.volteo_leady_webhook import id_leadow_z_powiadomienia, ladunek_z_leada_meta, odpowiedz_weryfikacji

GRAPH_API = "https://graph.facebook.com/v21.0"
STRONA_PROENERGY = "142124764686066"
POLA_LEADA = "id,created_time,form_id,ad_id,adset_name,campaign_name,is_organic,field_data"
TYTUL_BLEDU = "Leady Meta"
PROBY_PRZY_ZAKLESZCZENIU = 3
USTAWIENIA = "Volteo Leady Meta Ustawienia"


def _strona() -> str:
	return str(frappe.conf.get("meta_strona_id") or STRONA_PROENERGY)


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
@rate_limit(limit=120, seconds=60)
def webhook():
	"""Weryfikacja adresu (GET) albo powiadomienie o nowych leadach (POST); patrz docstring modułu."""
	if frappe.request.method == "GET":
		wyzwanie = odpowiedz_weryfikacji(
			frappe.form_dict.get("hub.mode"),
			frappe.form_dict.get("hub.verify_token"),
			frappe.form_dict.get("hub.challenge"),
			frappe.conf.get("meta_webhook_verify_token"),
		)
		if wyzwanie is None:
			raise frappe.PermissionError
		return Response(wyzwanie, mimetype="text/plain")

	try:
		tresc = json.loads(frappe.request.get_data(as_text=True) or "{}")
	except ValueError:
		return {"status": "zly_json"}
	id_leadow = id_leadow_z_powiadomienia(tresc, _strona())
	for id_leada in id_leadow:
		frappe.enqueue("crm.api.leady_meta.pobierz_i_przyjmij", queue="short", leadgen_id=id_leada)
	return {"status": "ok", "leady": len(id_leadow)}


def _ustawienia() -> tuple[list[tuple], list[tuple]]:
	"""(reguły etykiet, pola formularza) z ustawień w kolejności wierszy; błąd = puste i Error Log."""
	if not frappe.db.exists("DocType", USTAWIENIA):
		return [], []
	try:
		ustawienia = frappe.get_single(USTAWIENIA)
		etykiety = sorted(ustawienia.get("etykiety") or [], key=lambda w: w.idx)
		pola = sorted(ustawienia.get("pola") or [], key=lambda w: w.idx)
		return (
			[(w.zrodlo, w.zawiera, w.etykieta) for w in etykiety],
			[(w.fragment_klucza, w.pole) for w in pola],
		)
	except Exception:
		frappe.log_error(title=TYTUL_BLEDU, message=f"Ustawienia {USTAWIENIA}\n{frappe.get_traceback()}")
		return [], []


def _pobierz_leada(leadgen_id: str, token: str) -> dict:
	"""Lead z Graph API; błąd Meta jako `RuntimeError` z komunikatem Meta, bez tokenu."""
	odpowiedz = requests.get(
		f"{GRAPH_API}/{leadgen_id}",
		params={"fields": POLA_LEADA},
		headers={"Authorization": f"Bearer {token}"},
		timeout=20,
	)
	try:
		dane = odpowiedz.json()
	except ValueError:
		raise RuntimeError(f"Graph API: HTTP {odpowiedz.status_code}, odpowiedź nie jest JSON") from None
	if "error" in dane or not odpowiedz.ok:
		komunikat = (dane.get("error") or {}).get("message", "")
		raise RuntimeError(f"Graph API: HTTP {odpowiedz.status_code}: {komunikat}")
	return dane


def pobierz_i_przyjmij(leadgen_id: str) -> dict | None:
	"""Zadanie kolejki: pobiera lead z Meta i zakłada albo scala `CRM Lead`.

	Każdy błąd zostaje w Error Log z ID leada, żeby dało się go dociągnąć ręcznie
	(`bench execute crm.api.leady_meta.pobierz_i_przyjmij --kwargs '{"leadgen_id": "..."}'`)."""
	frappe.set_user("Administrator")
	token = frappe.conf.get("meta_leady_token")
	if not token:
		frappe.log_error(title=TYTUL_BLEDU, message=f"Lead {leadgen_id}: brak meta_leady_token w site_config")
		return None
	try:
		reguly, pola = _ustawienia()
		ladunek = ladunek_z_leada_meta(_pobierz_leada(leadgen_id, token), reguly, pola)
		for proba in range(PROBY_PRZY_ZAKLESZCZENIU):
			try:
				wynik = przyjmij_ladunek(ladunek)
				break
			except frappe.QueryDeadlockError:
				# dwa leady naraz walczą o licznik nazw (`tabSeries`); pełny rollback czyści też
				# zaplanowane SMS-y (`after_commit`), więc powtórka nie wyśle ich drugi raz
				frappe.db.rollback()
				if proba == PROBY_PRZY_ZAKLESZCZENIU - 1:
					raise
				time.sleep(1 + proba)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=TYTUL_BLEDU, message=f"Lead {leadgen_id}\n{frappe.get_traceback()}")
		return None
	frappe.db.commit()
	return wynik
