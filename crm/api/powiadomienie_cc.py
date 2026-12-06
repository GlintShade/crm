# Copyright (c) 2026, ProEnergy and contributors
# For license information, please see license.txt

"""Powiadomienie CC o leadzie z Meta w puli (ops#445): wpis w dzwonku + okienko w CRM.

Job `powiadom_cc(lead)` jest kolejkowany po commicie z `crm/api/leady_webhook.py`.
Logika czysta: `crm/volteo_powiadomienie_cc.py`.
"""

import frappe

from crm.volteo_powiadomienie_cc import tekst_dzwonka, wybierz_odbiorcow, zbuduj_okienko

POLA = (
	"first_name",
	"last_name",
	"mobile_no",
	"custom_posiadane_produkty",
	"custom_zasady_dotacji",
	"custom_produkt_procesu",
	"custom_kampania_fb",
)


def _odbiorcy(lead: str) -> list[str]:
	konta = frappe.db.sql(
		"""select u.name, u.enabled from `tabUser` u
		join `tabHas Role` r on r.parent = u.name and r.parenttype = 'User'
		where r.role = 'Volteo Call Center'""",
	)
	wynik = []
	for user in wybierz_odbiorcow(konta, frappe.session.user):
		# bezpiecznik: konto, które nie widzi leada (zapytanie uprawnień), nic nie dostaje
		if frappe.get_list("CRM Lead", filters={"name": lead}, user=user, limit=1, pluck="name"):
			wynik.append(user)
	return wynik


def powiadom_cc(lead: str) -> None:
	lead_dane = frappe.db.get_value("CRM Lead", lead, list(POLA), as_dict=True)
	if not lead_dane:
		return
	okienko = zbuduj_okienko(lead, lead_dane)
	for user in _odbiorcy(lead):
		try:
			wiersz = {
				"doctype": "CRM Notification",
				"type": "Lead",
				"to_user": user,
				"notification_text": tekst_dzwonka(okienko),
				"notification_type_doctype": "CRM Lead",
				"notification_type_doc": lead,
				"reference_doctype": "CRM Lead",
				"reference_name": lead,
			}
			istnieje = {"to_user": user, "type": "Lead", "notification_type_doc": lead, "read": 0}
			if not frappe.db.exists("CRM Notification", istnieje):
				frappe.get_doc(wiersz).insert(ignore_permissions=True)
			frappe.publish_realtime("volteo_nowy_lead", message=okienko, user=user, after_commit=True)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title="Powiadomienie CC", message=f"Lead {lead}, {user}\n{frappe.get_traceback()}")
