import frappe
from frappe.query_builder import Order


@frappe.whitelist()
def get_notifications():
	Notification = frappe.qb.DocType("CRM Notification")
	query = (
		frappe.qb.from_(Notification)
		.select("*")
		.where(Notification.to_user == frappe.session.user)
		.orderby("creation", order=Order.desc)
	)
	notifications = query.run(as_dict=True)

	_notifications = []
	for notification in notifications:
		reference_doctype, route_name = get_route(notification)
		_notifications.append(
			{
				"creation": notification.creation,
				"from_user": {
					"name": notification.from_user,
					"full_name": frappe.get_value("User", notification.from_user, "full_name")
					if notification.from_user
					else None,
				},
				"type": notification.type,
				"to_user": notification.to_user,
				"read": notification.read,
				"hash": get_hash(notification),
				"notification_text": notification.notification_text,
				"notification_type_doctype": notification.notification_type_doctype,
				"notification_type_doc": notification.notification_type_doc,
				"reference_doctype": reference_doctype,
				"reference_name": notification.reference_name,
				"route_name": route_name,
			}
		)

	return _notifications


@frappe.whitelist()
def mark_as_read(doc: str | None = None):
	user = frappe.session.user
	filters = {"to_user": user, "read": False}
	or_filters = []
	if doc:
		or_filters = [
			{"comment": doc},
			{"notification_type_doc": doc},
		]
	for n in frappe.get_all("CRM Notification", filters=filters, or_filters=or_filters):
		d = frappe.get_doc("CRM Notification", n.name)
		d.read = True
		d.save()


def get_route(notification):
	"""(etykieta `reference_doctype`, nazwa trasy frontu) powiadomienia.

	Wzmianka w rozmowie zadania (`crm.api.comment._notify_mention`) ma
	`reference_doctype == "CRM Task"` i prowadzi na liste zadan (`Tasks`), a
	frontend (`Notifications.vue::getRoute`) dokleja `open=<nazwa zadania>`,
	zeby strona zadan otworzyla jego okno. Wszystko inne jak dotad: szansa
	albo lead."""
	if notification.reference_doctype == "CRM Task":
		return "task", "Tasks"
	if notification.reference_doctype == "CRM Deal":
		return "deal", "Deal"
	return "lead", "Lead"


def get_hash(notification):
	_hash = ""
	if notification.type == "Mention" and notification.notification_type_doc:
		_hash = "#" + notification.notification_type_doc

	if notification.type == "Mention" and notification.reference_doctype == "CRM Task":
		# wzmianka w rozmowie zadania: trasa `Tasks` nie ma zakladek ani kotwic,
		# a `notification_type_doc` to nazwa komentarza (nie kotwica na stronie)
		_hash = ""

	if notification.type == "Mention" and notification.notification_type_doctype == "Volteo Trify Update":
		# wzmianka we wpisie Trify: hash to nazwa zakładki (useActiveTabManager
		# wybiera zakładkę po hashu), nie nazwa dokumentu jak przy komentarzu
		_hash = "#trify"

	if notification.type == "Mention" and notification.notification_type_doctype == "Volteo Notatka":
		# wzmianka w notatce (issue #198): tak samo jak Trify, hash to nazwa
		# zakładki notatek, nie nazwa dokumentu. Notatka zakładki CP
		# "WkladWlasny" (ops#361) ma własną zakładkę na szansie, więc kotwica
		# to jej nazwa (useActiveTabManager: name.toLowerCase()).
		_hash = "#notatki"
		if notification.notification_type_doc:
			zakladka = frappe.db.get_value("Volteo Notatka", notification.notification_type_doc, "zakladka")
			if zakladka == "WkladWlasny":
				_hash = "#wkladwlasny"

	if notification.type == "Mention" and notification.notification_type_doctype == "Volteo Audyt":
		# wzmianka w komentarzu audytu OZE (issue #205): tak samo jak
		# Trify/Notatki wyżej, hash to nazwa zakładki Audyt (AudytTab.vue),
		# nie nazwa komentarza
		_hash = "#audyt"

	if notification.type == "Mention" and notification.notification_type_doctype == "Volteo Audyt CP":
		# jw., audyt Czyste Powietrze: hash z name.toLowerCase() zakładki
		# AudytCP (AudytCPTab.vue)
		_hash = "#audytcp"

	if notification.type == "WhatsApp":
		_hash = "#whatsapp"

	if notification.type == "Assignment" and notification.notification_type_doctype == "CRM Task":
		_hash = "#tasks"
		if "has been removed by" in notification.message:
			_hash = ""
	return _hash
