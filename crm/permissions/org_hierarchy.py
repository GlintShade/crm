# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.utils.caching import request_cache

from crm.volteo_leady_status import czy_widzi_ukryte_leady

_OWNER_FIELD = {
	"CRM Lead": "lead_owner",
	"CRM Deal": "deal_owner",
}

# Roles that see every lead/deal regardless of their position in the Sales
# Hierarchy. Backoffice and Core Admin must reconcile work across both business
# lines, including records owned by users who have no node in the tree (notably
# Administrator). Parking them atop the tree only approximates this and silently
# hides such records, so the bypass is declared by role instead.
# contact_visibility.py imports this set so both scopers stay in step.
BYPASS_ROLES = {"System Manager", "Volteo Core Admin", "Volteo Backend"}


def czy_admin_lub_bypass(user: str | None = None) -> bool:
	"""True dla `Administrator` albo dla kogos z rola w `BYPASS_ROLES` (System
	Manager / Volteo Core Admin / Volteo Backend).

	Jedyne miejsce tej bramki -- `crm.api.__init__.volteo_zmien_nazwe_zalacznika`
	(olowek zmiany nazwy zalacznika, ops#73) i `crm.api.pliki.feed`
	(`can_rename` w feedzie "Pliki", ops#199) musza uzywac DOKLADNIE tej samej
	funkcji, zeby "kto moze zmienic nazwe pliku" nigdy nie rozjechalo sie
	miedzy dwoma miejscami liczacymi to samo osobnymi literalami.

	`user=None` uzywa `frappe.session.user`/`frappe.get_roles()` (biezacy
	wolajacy); jawny `user` pozwala sprawdzic innego uzytkownika."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(set(frappe.get_roles(user)) & BYPASS_ROLES)


def _ma_linie_leady(user: str) -> bool:
	"""True if `user` may see the Leady module at all (issue #27's
	`custom_linia_leady` gate on `User`).

	Mirrors `crm.api.volteo_ma_linie()` for the b51 OZE/CP lines: BYPASS_ROLES
	(System Manager / Volteo Core Admin / Volteo Backend) always pass
	regardless of the stored flag — the flag only ever narrows a D2D rep's
	own access, never an admin's/backoffice's. A D2D rep with no
	`custom_linia_leady` flag set (or the field not yet on this site) reads
	back `0`/`None` and is denied — the field's SQL default is `0`
	(`NOT NULL DEFAULT 0`) and the recommended ops backfill (issue #27,
	`ops/crm-linia-leady.py`) is also 0, so "flag absent" and "flag off" are
	deliberately the same outcome here (unlike the OZE/CP backfill, which
	defaulted existing users to 1 — see that script's docstring for why
	Leady's default direction is the opposite).

	Consumed by both `get_lead_permission_query_conditions` /
	`has_lead_permission` below (the ONLY place this module gates on it —
	deal-side scoping and the rest of this module's logic are untouched) and
	by `crm.www.crm.get_boot()` / `crm.api.volteo_leady.przydziel`.
	"""
	if not user or user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles & BYPASS_ROLES:
		return True

	return bool(frappe.db.get_value("User", user, "custom_linia_leady"))


def ma_flage_zmiany_statusu_cc(user: str) -> bool:
	"""True, gdy `User.custom_zmiana_statusu_cc` jest wlaczone (ops#308, uwaga 81).

	Flaga zdejmuje z handlowca blokade zmiany statusu CC leada. Gdy pola nie ma
	jeszcze na witrynie (skrypt ops nie byl uruchomiony), zwraca False, czyli
	dotychczasowe zachowanie (blokada).
	"""
	if user == "Administrator":
		return True
	if not user:
		return False
	if not frappe.get_meta("User").has_field("custom_zmiana_statusu_cc"):
		return False
	return bool(cint(frappe.db.get_value("User", user, "custom_zmiana_statusu_cc")))


ROLA_CALL_CENTER = "Volteo Call Center"


def cc_widzi_wszystkie_leady(user: str) -> bool:
	"""True, gdy `user` ma role `Volteo Call Center` i wlaczone
	`User.custom_cc_wszystkie_leady` (ops#425). Bez pola na witrynie (skrypt ops
	nie byl uruchomiony) zwraca False, czyli dotychczasowe zawezenie do `custom_cc`.
	Bramka `custom_linia_leady` (`_ma_linie_leady`) dziala przed ta flaga.
	"""
	if not user or user == "Administrator":
		return False
	if not frappe.get_meta("User").has_field("custom_cc_wszystkie_leady"):
		return False
	if ROLA_CALL_CENTER not in frappe.get_roles(user):
		return False
	return bool(cint(frappe.db.get_value("User", user, "custom_cc_wszystkie_leady")))


def czy_autor_ma_role_cc(autor: str, cache: dict[str, bool] | None = None) -> bool:
	"""True, gdy `autor` (nazwa `User`) ma rolę `Volteo Call Center`.

	Pomocnik dla maskowania tożsamości CC w Aktywności i Komentarzach leada
	(decyzja właściciela 2026-09-10, patrz `crm.volteo_aktywnosc.maskuj_autora_cc`,
	`crm.api.activities.get_lead_activities`, `crm.api.volteo_leady.komentarze`).

	`Administrator` jest jawnie wyłączony: `frappe.get_roles("Administrator")`
	zwraca KAŻDĄ rolę zdefiniowaną na stronie (zachowanie Frappe dla
	superusera), więc bez tego wyjątku wpis autorstwa Administratora
	zostałby błędnie zamaskowany jako CC. To ta sama pułapka, którą
	`get_lead_activities` już rozwiązuje dla maskowania tekstu śladu
	(ops#93, sonda-cc F1); patrz `czy_widoczny_bez_maskowania_cc` tamże.

	`cache`, gdy podany, to dict współdzielony przez wołającego w obrębie
	jednego żądania: unika powtórnego `frappe.get_roles()` dla tego samego
	autora przy pętli po wielu wpisach (wielu komentarzy/aktywności tego
	samego CC na jednym leadzie).
	"""
	if autor == "Administrator":
		return False
	if cache is not None:
		if autor not in cache:
			cache[autor] = ROLA_CALL_CENTER in frappe.get_roles(autor)
		return cache[autor]
	return ROLA_CALL_CENTER in frappe.get_roles(autor)


def hierarchy_enabled() -> bool:
	return bool(frappe.db.get_single_value("FCRM Settings", "enable_sales_hierarchy"))


def widzi_ukryte_leady(user: str | None = None) -> bool:
	"""ops#448: czy `user` widzi leady z `custom_ukryty = 1` (reguła w `czy_widzi_ukryte_leady`)."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	flaga = False
	if frappe.get_meta("User").has_field("custom_widzi_ukryte_leady"):
		flaga = bool(cint(frappe.db.get_value("User", user, "custom_widzi_ukryte_leady")))
	return czy_widzi_ukryte_leady(user, frappe.get_roles(user), flaga)


def ukrywac_leady(user: str | None = None) -> bool:
	"""True, gdy leady `custom_ukryty = 1` trzeba ukryc przed `user`. Bez pola na witrynie
	(skrypt ops `crm-leady-ukryte.py` jeszcze nie poszedl) zawsze False."""
	if not frappe.get_meta("CRM Lead").has_field("custom_ukryty"):
		return False
	return not widzi_ukryte_leady(user)


def sql_bez_ukrytych(user: str | None = None, alias: str = "") -> str:
	"""Fragment ` and ifnull(custom_ukryty, 0) = 0` do surowego SQL na `tabCRM Lead`, albo ''."""
	if not ukrywac_leady(user):
		return ""
	prefix = f"{alias}." if alias else ""
	wlasciciel = frappe.db.escape(user or frappe.session.user)
	# ops#460: wlasciciel (lead_owner) widzi swoj ukryty lead.
	return f" and (ifnull({prefix}custom_ukryty, 0) = 0 or {prefix}lead_owner = {wlasciciel})"


def filtry_bez_ukrytych(user: str | None = None) -> dict:
	"""Filtr dla `frappe.get_all("CRM Lead", filters=...)` (get_all pomija uprawnienia), albo {}.

	ops#460: wyjatek wlasciciela tu NIE dziala: wolaja to tablice CC i backoffice, ktore nie sa wlascicielami tych leadow."""
	return {"custom_ukryty": ["!=", 1]} if ukrywac_leady(user) else {}


def lead_ukryty_dla(lead: str, user: str | None = None) -> bool:
	"""True, gdy lead `lead` jest ukryty i `user` go nie widzi (wlasciciel widzi, ops#460)."""
	if not ukrywac_leady(user):
		return False
	ukryty, wlasciciel = frappe.db.get_value("CRM Lead", lead, ["custom_ukryty", "lead_owner"]) or (0, None)
	return bool(cint(ukryty)) and wlasciciel != (user or frappe.session.user)


def _permission_query_conditions(user: str | None, doctype: str):
	if not user:
		user = frappe.session.user

	if user == "Administrator":
		return ""

	roles = set(frappe.get_roles(user))
	if roles & BYPASS_ROLES:
		return ""

	# VOLTEO (ops#425): Call Center z flaga "Wszystkie leady" widzi wszystkie leady.
	if doctype == "CRM Lead" and cc_widzi_wszystkie_leady(user):
		return ""

	in_tree = hierarchy_enabled() and _in_hierarchy(user)

	# Sales Manager outside the tree retains the default ie sees everything
	if "Sales Manager" in roles and not in_tree:
		return ""

	owner_field = _OWNER_FIELD[doctype]
	DT = frappe.qb.DocType(doctype)
	Todo = frappe.qb.DocType("ToDo").as_("_todo")

	# VOLTEO (issue #88, L01): a CRM Lead assigned to a Volteo Call Center
	# user via custom_cc is visible to that user regardless of tree
	# membership/ownership/assignment -- OR'd into both branches below.
	# Guarded on has_field so a site where the schema hasn't been migrated
	# yet (ops/crm-leady-call-center.py not yet run) never builds a query
	# referencing an unknown column ("Unknown column 'custom_cc'").
	cc_cond = None
	if doctype == "CRM Lead" and frappe.get_meta("CRM Lead").has_field("custom_cc"):
		cc_cond = DT.custom_cc == user

	if in_tree:
		# Owner is the user themselves or any member of their subtree
		q1 = (DT[owner_field] == user) | DT[owner_field].isin(_team_mem_query(user))
		# Assigned to the user or any member of their subtree by ToDo
		q2 = DT.name.isin(
			frappe.qb.from_(Todo)
			.select(Todo.reference_name)
			.where(
				(Todo.reference_type == doctype)
				& (Todo.status != "Cancelled")
				& ((Todo.allocated_to == user) | (Todo.allocated_to.isin(_team_mem_query(user))))
			)
		)
		cond = q1 | q2
		return cond | cc_cond if cc_cond is not None else cond

	# Sales User default: own records and records directly assigned to them
	q1 = DT[owner_field] == user
	q2 = DT.name.isin(
		frappe.qb.from_(Todo)
		.select(Todo.reference_name)
		.where((Todo.reference_type == doctype) & (Todo.status != "Cancelled") & (Todo.allocated_to == user))
	)
	cond = q1 | q2
	return cond | cc_cond if cc_cond is not None else cond


def get_lead_permission_query_conditions(user=None):
	if not user:
		user = frappe.session.user

	# VOLTEO (issue #27): a D2D rep without the `custom_linia_leady` flag
	# sees no leads at all, regardless of ownership/assignment/hierarchy —
	# `1=0` short-circuits before any of the tree-scoping logic below runs.
	# BYPASS_ROLES pass through `_ma_linie_leady` untouched. This is the ONLY
	# change in this module for issue #27 — deal-side scoping
	# (`get_deal_permission_query_conditions`) is untouched.
	if not _ma_linie_leady(user):
		return "1=0"

	cond = _permission_query_conditions(user, "CRM Lead")
	sql = cond.get_sql(quote_char="`", secondary_quote_char="'") if cond else ""
	# ops#448: ukryte leady odpadaja takze dla BYPASS_ROLES i CC z "Wszystkie leady" (AND na wierzchu).
	if ukrywac_leady(user):
		ukryte = (
			"(ifnull(`tabCRM Lead`.`custom_ukryty`, 0) = 0"
			f" or `tabCRM Lead`.`lead_owner` = {frappe.db.escape(user)})"
		)
		return f"({sql}) and {ukryte}" if sql else ukryte
	return sql


def get_deal_permission_query_conditions(user=None):
	cond = _permission_query_conditions(user, "CRM Deal")
	return cond.get_sql(quote_char="`", secondary_quote_char="'") if cond else ""


def _has_permission(doc, ptype, user, doctype: str) -> bool | None:
	if not user:
		user = frappe.session.user

	if user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles & BYPASS_ROLES:
		return True

	if ptype == "create" or not doc.name:
		return True

	# ops#425: pusty warunek nie moze trafic do .where(...) ponizej.
	if doctype == "CRM Lead" and cc_widzi_wszystkie_leady(user):
		return True

	in_tree = hierarchy_enabled() and _in_hierarchy(user)
	if "Sales Manager" in roles and not in_tree:
		return True

	conditions = _permission_query_conditions(user, doctype)
	DT = frappe.qb.DocType(doctype)
	return bool(
		frappe.qb.from_(DT).select(DT.name).where(DT.name == doc.name).where(conditions).limit(1).run()
	)


def has_lead_permission(doc, ptype, user):
	# VOLTEO (issue #27): same `custom_linia_leady` gate as
	# get_lead_permission_query_conditions above — a rep without the flag
	# gets False on every ptype (including "create"), which
	# `_has_permission` would otherwise short-circuit to True for.
	if not user:
		user = frappe.session.user
	if not _ma_linie_leady(user):
		return False
	# ops#448: ukryty lead nie jest czytelny dla nikogo bez prawa (takze dla BYPASS_ROLES); wlasciciel widzi swoj ukryty lead (ops#460, decyzja wlasciciela 2026-12-11).
	if doc.get("name") and lead_ukryty_dla(doc.name, user):
		return False
	return _has_permission(doc, ptype, user, "CRM Lead")


def has_deal_permission(doc, ptype, user):
	return _has_permission(doc, ptype, user, "CRM Deal")


def _in_hierarchy(user: str) -> bool:
	return bool(frappe.db.exists("CRM Sales Hierarchy", {"user": user}))


def _team_mem_query(user: str):
	Mgr = frappe.qb.DocType("CRM Sales Hierarchy").as_("_sqmgr")
	Member = frappe.qb.DocType("CRM Sales Hierarchy").as_("_sqmem")
	return (
		frappe.qb.from_(Mgr)
		.join(Member)
		.on((Member.lft >= Mgr.lft) & (Member.lft <= Mgr.rgt))
		.select(Member.user)
		.where(Mgr.user == user)
	)
