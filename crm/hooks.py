app_name = "crm"
app_title = "Frappe CRM"
app_publisher = "Frappe Technologies Pvt. Ltd."
app_description = "Kick-ass Open Source CRM"
app_email = "shariq@frappe.io"
app_license = "AGPLv3"
app_icon_url = "/assets/crm/images/logo.svg"
app_icon_title = "CRM"
app_icon_route = "/crm"

# Apps
# ------------------

# required_apps = []
add_to_apps_screen = [
	{
		"name": "crm",
		"logo": "/assets/crm/images/logo.svg",
		"title": "CRM",
		"route": "/crm",
		"has_permission": "crm.api.check_app_permission",
	}
]

get_site_info = "crm.activation.get_site_info"

export_python_type_annotations = True
require_type_annotated_api_methods = True

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/crm/css/crm.css"
# app_include_js = "/assets/crm/js/crm.js"

# include js, css files in header of web template
# web_include_css = "/assets/crm/css/crm.css"
# web_include_js = "/assets/crm/js/crm.js"
# ops#422: QR i polskie teksty kroku kodu na stronie logowania
web_include_js = ["/assets/crm/js/volteo_2fa_logowanie.js"]

# ops#422: okno rejestracji aplikacji z kodami (podmiana twofactor, mail po rejestracji)
on_session_creation = ["crm.api.volteo_2fa_rejestracja.po_rejestracji"]

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "crm/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Quotation": "public/js/erpnext_quotation_prefill.js",
	"Sales Order": "public/js/erpnext_sales_order_customer.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# "Role": "home_page"
# }

website_route_rules = [
	{"from_route": "/crm/<path:app_path>", "to_route": "crm"},
]

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# "methods": "crm.utils.jinja_methods",
# "filters": "crm.utils.jinja_filters"
# }

# Setup wizard
# setup_wizard_requires = "assets/crm/js/setup_wizard.js"
# setup_wizard_stages = "crm.setup.setup_wizard.setup_wizard.get_setup_stages"
setup_wizard_complete = "crm.demo.api.create_demo_data"
# setup_wizard_test = "crm.setup.setup_wizard.test_setup_wizard.run_setup_wizard_test"

# Installation
# ------------

before_install = "crm.install.before_install"
after_install = "crm.install.after_install"

# Uninstallation
# ------------

before_uninstall = "crm.uninstall.before_uninstall"
# after_uninstall = "crm.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "crm.utils.before_app_install"
# after_app_install = "crm.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "crm.utils.before_app_uninstall"
# after_app_uninstall = "crm.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "crm.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	"Address": "crm.permissions.address_visibility.get_address_permission_query_conditions",
	"CRM Lead": "crm.permissions.org_hierarchy.get_lead_permission_query_conditions",
	"CRM Deal": "crm.permissions.org_hierarchy.get_deal_permission_query_conditions",
	"Contact": "crm.permissions.contact_visibility.get_contact_permission_query_conditions",
	"Volteo Faktura": "crm.permissions.faktura_visibility.get_faktura_permission_query_conditions",
	"Volteo Trify Update": "crm.permissions.faktura_visibility.get_trify_permission_query_conditions",
	"Volteo Kredyt": "crm.permissions.faktura_visibility.get_kredyt_permission_query_conditions",
	"Volteo Umowa": "crm.permissions.faktura_visibility.get_umowa_permission_query_conditions",
	"Volteo Notatka": "crm.permissions.faktura_visibility.get_notatka_permission_query_conditions",
	"Comment": "crm.permissions.powiazane_visibility.get_comment_permission_query_conditions",
	"File": "crm.permissions.powiazane_visibility.get_file_permission_query_conditions",
	"Volteo Audyt": "crm.permissions.audyt_visibility.get_audyt_permission_query_conditions",
	"Volteo Audyt CP": "crm.permissions.audyt_visibility.get_audyt_cp_permission_query_conditions",
	"FCRM Note": "crm.permissions.child_visibility.get_note_permission_query_conditions",
	"CRM Task": "crm.permissions.child_visibility.get_task_permission_query_conditions",
	"CRM Notification": "crm.permissions.notification_visibility.get_notification_permission_query_conditions",
}

has_permission = {
	"Address": "crm.permissions.address_visibility.has_address_permission",
	"CRM Lead": [
		"crm.permissions.org_hierarchy.has_lead_permission",
		"crm.permissions.delete_lockdown.block_nonadmin_delete",
	],
	"CRM Deal": [
		"crm.permissions.org_hierarchy.has_deal_permission",
		"crm.permissions.delete_lockdown.block_nonadmin_delete",
	],
	"Contact": [
		"crm.permissions.contact_visibility.has_contact_permission",
		"crm.permissions.delete_lockdown.block_nonadmin_delete",
	],
	# ops#307: usuwanie pliku protokolu montazu tylko dla administracji i backoffice.
	"File": ["crm.api.montaz.uprawnienie_pliku_protokolu"],
	"Volteo Faktura": "crm.permissions.faktura_visibility.has_faktura_permission",
	"Volteo Trify Update": "crm.permissions.faktura_visibility.has_trify_permission",
	"Volteo Kredyt": "crm.permissions.faktura_visibility.has_kredyt_permission",
	"Volteo Umowa": "crm.permissions.faktura_visibility.has_umowa_permission",
	"Volteo Notatka": "crm.permissions.faktura_visibility.has_notatka_permission",
	"Comment": "crm.permissions.powiazane_visibility.has_comment_permission",
	"Volteo Audyt": "crm.permissions.audyt_visibility.has_audyt_permission",
	"Volteo Audyt CP": "crm.permissions.audyt_visibility.has_audyt_cp_permission",
	"FCRM Note": [
		"crm.permissions.child_visibility.has_note_permission",
		"crm.permissions.delete_lockdown.block_nonadmin_delete",
	],
	"CRM Task": [
		"crm.permissions.child_visibility.has_task_permission",
		"crm.permissions.delete_lockdown.block_nonadmin_delete",
	],
	"CRM Organization": "crm.permissions.delete_lockdown.block_nonadmin_delete",
	"CRM Notification": "crm.permissions.notification_visibility.has_notification_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Contact": "crm.overrides.contact.CustomContact",
	# ops#422: ladowanie klasy User podczas logowania importuje modul, ktory podmienia twofactor
	"User": "crm.overrides.user.CustomUser",
	"Email Template": "crm.overrides.email_template.CustomEmailTemplate",
}

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Contact": {
		"before_insert": ["crm.api.contact.skip_user_shadow_contact"],
		"validate": ["crm.api.contact.validate"],
		"after_insert": ["crm.api.contact.remove_user_shadow_contact"],
	},
	"ToDo": {
		"after_insert": ["crm.api.todo.after_insert"],
		"on_update": ["crm.api.todo.on_update"],
	},
	# VOLTEO (ops#182): rdzeń Frappe (assign_to.notify_assignment) tworzy tu wiersz
	# przy KAŻDYM przydziale/odebraniu przydziału leada. Kontroler NotificationLog ma
	# WŁASNY before_insert, który kopiuje subject -> title i email_content ->
	# description, i biegnie PRZED hakami doc_events tego samego eventu (zweryfikowane
	# na lokalnym kontenerze, Frappe 15.118) - dlatego wzbogac_notification_log
	# nadpisuje WSZYSTKIE pola (subject, title, email_header, email_content,
	# description, link) naraz, zamiast liczyć na to, że kopiowanie jeszcze się nie
	# wydarzyło.
	"Notification Log": {
		"before_insert": ["crm.volteo_powiadomienia.wzbogac_notification_log"],
	},
	"Communication": {
		"after_insert": ["crm.utils.on_communication_insert"],
		"on_update": ["crm.utils.on_communication_update"],
	},
	"Comment": {
		# Zadanie H (2026-11-05): crm.api.czas_kontaktu.on_comment_insert jedzie
		# obok istniejacego crm.utils.on_comment_insert, nie go zastepuje ani nie
		# modyfikuje - osobna automatyzacja (czas do pierwszego kontaktu z
		# pierwszej notatki CC/backoffice), wlaczana/wylaczana przez Volteo
		# Automatyzacja (klucz czas_kontaktu_z_notatki).
		"after_insert": ["crm.utils.on_comment_insert", "crm.api.czas_kontaktu.on_comment_insert"],
		"on_update": ["crm.api.comment.on_update"],
	},
	"WhatsApp Message": {
		"validate": ["crm.api.whatsapp.validate"],
		"on_update": ["crm.api.whatsapp.on_update"],
	},
	# ops#331: kalendarz spotkan na zywo; sygnal bez danych leada, jeden na request.
	"CRM Lead": {
		"on_update": ["crm.api.kalendarz_live.po_zapisie_leada"],
		"on_trash": ["crm.api.kalendarz_live.po_zapisie_leada"],
	},
	"CRM Deal": {
		"on_update": [
			"crm.fcrm.doctype.erpnext_crm_settings.erpnext_crm_settings.create_customer_in_erpnext",
			# ops#287: odswieza data_podpisania wierszy rozliczen (cichy zapis, bez sladu).
			"crm.rozliczenia.odswiez_date_podpisania",
		],
	},
	"Sales Order": {
		"before_validate": [
			"crm.fcrm.doctype.erpnext_crm_settings.erpnext_crm_settings.create_customer_on_sales_order"
		],
	},
	"Item": {
		"after_insert": ["crm.integrations.erpnext.item.after_insert"],
		"on_update": ["crm.integrations.erpnext.item.on_update"],
		"before_rename": ["crm.integrations.erpnext.item.before_rename"],
		"after_rename": ["crm.integrations.erpnext.item.after_rename"],
		"on_trash": ["crm.integrations.erpnext.item.on_trash"],
	},
	"User Permission": {
		"before_validate": ["crm.integrations.erpnext.user_permission.before_validate"],
		"after_insert": ["crm.integrations.erpnext.user_permission.after_insert"],
		"on_update": ["crm.integrations.erpnext.user_permission.on_update"],
		"on_trash": ["crm.integrations.erpnext.user_permission.on_trash"],
	},
	"DocShare": {
		"before_validate": ["crm.integrations.erpnext.doc_share.before_validate"],
		"after_insert": ["crm.integrations.erpnext.doc_share.after_insert"],
		"on_update": ["crm.integrations.erpnext.doc_share.on_update"],
		"on_trash": ["crm.integrations.erpnext.doc_share.on_trash"],
	},
	"User": {
		"before_validate": ["crm.api.live_demo.validate_user"],
		"validate_reset_password": ["crm.api.live_demo.validate_reset_password"],
	},
	"File": {
		# No public files, ever (owner decision, 2026-08-18). See
		# crm/permissions/file_privacy.py for why `before_validate` (not
		# `before_insert` or plain `validate`) is the event that actually
		# enforces this -- `before_insert` alone cannot stop the
		# controller's own save_file() from writing a public file first.
		# Nazwy systemowe (umowa, formularz kredytowy) są zarezerwowane -- poza
		# generatorem (crm.permissions.file_nazwy_systemowe.plik_systemowy) nikt
		# nie może wstawić File o takiej nazwie (ops#77).
		# ops#307: pierwszy na liscie `before_insert` jest straznik protokolu
		# montazu (tylko administracja i backoffice). `after_insert` i `on_trash`
		# zastepuja ogolny komentarz "Attachment" wlasnym sladem Volteo dla obu
		# sekcji Montazu (galeria i protokol).
		"before_insert": [
			"crm.api.montaz.strzez_protokolu_przed_wgraniem",
			"crm.permissions.file_privacy.enforce_private_on_insert",
			"crm.permissions.file_nazwy_systemowe.blokuj_nazwy_systemowe",
		],
		"before_validate": ["crm.permissions.file_privacy.enforce_private_on_validate"],
		"after_insert": ["crm.api.montaz.slad_po_wgraniu"],
		"on_trash": ["crm.api.montaz.slad_po_usunieciu"],
	},
	# Audyt specjalny Czyste Powietrze -- doctype tworzy ops/crm-audyt-cp.py
	# (nie istnieje jeszcze na świeżym/lokalnym site). doc_events na
	# nieistniejącym doctype są bezpieczne -- Frappe rozwiązuje hooki leniwie,
	# dopiero gdy dokument tego typu faktycznie próbuje się zapisać/usunąć.
	"Volteo Audyt CP": {
		"before_save": ["crm.api.audyt_cp.lock_guard"],
		"on_trash": ["crm.api.audyt_cp.delete_guard"],
	},
	"Volteo Oswiadczenie Poufnosci": {
		# Deleting a signed declaration (e.g. an admin forcing re-sign) must
		# invalidate the positive-verdict cache immediately -- see
		# crm.api.oswiadczenie._CACHE_KLUCZ.
		"on_trash": ["crm.api.oswiadczenie.po_usunieciu_oswiadczenia"],
	},
	# Wpisy Trify na szansie CP (ops#75) -- doctype tworzy ops/crm-trify.py
	# (nie istnieje jeszcze na świeżym/lokalnym site). doc_events na
	# nieistniejącym doctype są bezpieczne -- patrz komentarz przy
	# "Volteo Audyt CP" wyżej. after_insert, nie on_update: Backend ma prawo
	# write na ten doctype, więc edycja istniejącego wpisu nie może ponownie
	# wysłać powiadomienia o wzmiance.
	# ops#371: blokada formularza umowy po pierwszym podpisie w Autenti.
	"Volteo Umowa": {"validate": ["crm.permissions.umowa_blokada.validate"]},
	# Rozliczenia prowizji (ops#280) -- doctype tworzy ops (issue ops#279).
	"Volteo Rozliczenie": {
		"validate": ["crm.rozliczenia.waliduj_wiersz"],
		"after_insert": ["crm.rozliczenia.po_zmianie_wiersza"],
		"on_update": ["crm.rozliczenia.po_zmianie_wiersza"],
		"on_trash": ["crm.rozliczenia.po_zmianie_wiersza"],
	},
	# Grafik dyzurow SMS (ops#313) -- doctype tworzy ops/crm-sms-dyzury.py (nie
	# istnieje jeszcze na swiezym/lokalnym site). Hook na nieistniejacym doctype
	# jest bezpieczny, patrz komentarz przy "Volteo Audyt CP".
	"Volteo Dyzur SMS": {"validate": ["crm.api.dyzury.validate_dyzur"]},
	# Grafik dostepnosci handlowcow w kalendarzu (b82) -- doctype tworzy ops
	# (wzor skryptu w docs/ops/crm-dostepnosc.py); na swiezym/lokalnym site go
	# nie ma. Hook na nieistniejacym doctype jest bezpieczny, patrz komentarz
	# przy "Volteo Audyt CP".
	"Volteo Dostepnosc": {
		"validate": ["crm.api.kalendarz.validate_dostepnosc"],
		# ops#331: sygnal realtime "kalendarz zmieniony" (jeden na request, po commicie).
		"on_update": ["crm.api.kalendarz_live.po_zapisie_dostepnosci"],
		"on_trash": ["crm.api.kalendarz_live.po_zapisie_dostepnosci"],
	},
	"Volteo Trify Update": {
		"validate": ["crm.api.trify.validate"],
		"after_insert": ["crm.api.trify.after_insert"],
	},
	# Fundament notatek na szansie (issue #198, uwaga 43) -- doctype tworzy
	# ops/crm-notatki.py (nie istnieje jeszcze na swiezym/lokalnym site).
	# doc_events na nieistniejacym doctype sa bezpieczne -- patrz komentarz
	# przy "Volteo Audyt CP" wyzej. after_insert, nie on_update: DocPerm daje
	# D2D i Backendowi tylko create (bez edycji z UI, decyzja wlasciciela
	# "pomylka = nowa notatka pod spodem"), wiec ponowny zapis nie moze
	# wyslac powiadomienia o wzmiance drugi raz.
	"Volteo Notatka": {
		"validate": ["crm.api.notatki.validate"],
		"after_insert": ["crm.api.notatki.after_insert"],
		"on_trash": ["crm.api.notatki.on_trash"],
	},
	# Usuniecie jednego formularza kredytowego (nie calej szansy) nie moze
	# utknac na LinkExistsError, gdy jakas notatka wskazuje na niego przez
	# swoje pole `kredyt` -- notatka przezywa, traci tylko powiazanie.
	"Volteo Kredyt": {
		"on_trash": ["crm.api.notatki.odlacz_kredyt"],
	},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"crm.fcrm.doctype.crm_view_settings.crm_view_settings.clear_old_versions",
		"crm.permissions.kalkulator_guard.reconcile_kalkulator_perms",
		"crm.fcrm.doctype.crm_invitation.crm_invitation.expire_invitations",
		"crm.api.notatki.sprzatnij_robocze",
	],
	"daily_long": ["crm.lead_syncing.background_sync.sync_leads_from_sources_daily"],
	"hourly_long": ["crm.lead_syncing.background_sync.sync_leads_from_sources_hourly"],
	"monthly_long": ["crm.lead_syncing.background_sync.sync_leads_from_sources_monthly"],
	"cron": {
		# VOLTEO (ops#352): alert "lead bez zmian przez X godzin", co godzine, uruchomienia o 08:00 do 20:00 wlacznie
		"0 8-20 * * *": ["crm.api.lead_bez_zmian.sprawdz_leady_bez_zmian"],
		# VOLTEO (ops#464): przypomnienie w dniu kolejnego kontaktu (Decyzja, Odlozone), raz dziennie o 08:00
		"0 8 * * *": ["crm.api.przypomnienie_kolejny_kontakt.wyslij_przypomnienia"],
		"*/5 * * * *": ["crm.lead_syncing.background_sync.sync_leads_from_sources_5_minutes"],
		"*/10 * * * *": [
			"crm.lead_syncing.background_sync.sync_leads_from_sources_10_minutes",
			"crm.integrations.autenti.api.poll_autenti_status",
		],
		"*/15 * * * *": [
			"crm.lead_syncing.background_sync.sync_leads_from_sources_15_minutes",
			# VOLTEO (SMS do handlowca): kolejka SMS odlozonych przez cisze nocna 21:00 do 08:00
			"crm.api.sms_handlowiec.przetworz_odroczone",
			# VOLTEO (SMS o leadzie z reguly): kolejka SMS do handlowca odlozonych przez cisze nocna
			"crm.api.sms_lead_bezposredni.przetworz_odroczone",
		],
	},
}

# Testing
# -------

before_tests = "crm.tests.before_tests"

# Overriding Methods
# ------------------------------
#
# Straznik filtrow permlevel na whitelisted endpointach rdzenia (ops#80,
# druga warstwa luki z ops#79) — kazdy wrapper w crm/api/volteo_filtry_guard.py
# sprawdza filters/or_filters, po czym deleguje do oryginalu bez zmiany
# zwracanej wartosci. Patrz docstring tego modulu.
override_whitelisted_methods = {
	"frappe.client.get_list": "crm.api.volteo_filtry_guard.get_list",
	"frappe.client.get_count": "crm.api.volteo_filtry_guard.get_count",
	"frappe.client.get_value": "crm.api.volteo_filtry_guard.get_value",
	"frappe.desk.reportview.get": "crm.api.volteo_filtry_guard.get",
	"frappe.desk.reportview.get_count": "crm.api.volteo_filtry_guard.reportview_get_count",
	"frappe.desk.reportview.export_query": "crm.api.volteo_filtry_guard.export_query",
	"frappe.desk.search.search_link": "crm.api.volteo_filtry_guard.search_link",
	# ops#180: odpowiedz zapisu bez pol permlevel
	"frappe.client.set_value": "crm.api.volteo_zapis_guard.set_value",
	"frappe.client.insert": "crm.api.volteo_zapis_guard.insert",
	"frappe.client.save": "crm.api.volteo_zapis_guard.save",
	"frappe.client.submit": "crm.api.volteo_zapis_guard.submit",
	# ops#372: run_doc_method i runserverobj dokladaja dokument do odpowiedzi bez filtra
	"run_doc_method": "crm.api.volteo_zapis_guard.run_doc_method",
	"runserverobj": "crm.api.volteo_zapis_guard.run_doc_method",
	# ops#420: konta z drugim skladnikiem bez logowania linkiem i auto-logowania po resecie hasla
	"frappe.www.login.login_via_key": "crm.api.volteo_2fa_guard.login_via_key",
	"frappe.core.doctype.user.user.update_password": "crm.api.volteo_2fa_guard.update_password",
	# ops#422: Reset OTP Secret otwiera okno rejestracji
	"frappe.twofactor.reset_otp_secret": "crm.api.volteo_2fa_rejestracja.reset_otp_secret",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# "Task": "crm.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

ignore_links_on_delete = ["Failed Lead Sync Log"]

# Request Events
# ----------------
# First-login NDA gate: blocks /api/* for users created after the deploy-time
# cutoff who haven't signed the confidentiality declaration yet (fail-open on
# any error -- see crm.api.oswiadczenie._wymaga_oswiadczenia).
before_request = [
	"crm.api.oswiadczenie.before_request",
	"crm.api.volteo_zapis_guard.before_request",  # ops#180
]
after_request = ["crm.api.volteo_zapis_guard.after_request"]  # ops#372

# Job Events
# ----------
# before_job = ["crm.utils.before_job"]
# after_job = ["crm.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# {
# "doctype": "{doctype_1}",
# "filter_by": "{filter_by}",
# "redact_fields": ["{field_1}", "{field_2}"],
# "partial": 1,
# },
# {
# "doctype": "{doctype_2}",
# "filter_by": "{filter_by}",
# "partial": 1,
# },
# {
# "doctype": "{doctype_3}",
# "strict": False,
# },
# {
# "doctype": "{doctype_4}"
# }
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# "crm.auth.validate"
# ]

after_migrate = [
	"crm.fcrm.doctype.fcrm_settings.fcrm_settings.after_migrate",
	"crm.api.whatsapp.add_roles",
	"crm.install.add_default_scripts",
]

standard_dropdown_items = [
	{
		"name1": "app_selector",
		"label": "Apps",
		"type": "Route",
		"route": "#",
		"is_standard": 1,
	},
	{
		"name1": "settings",
		"label": "Settings",
		"type": "Route",
		"icon": "settings",
		"route": "#",
		"is_standard": 1,
	},
	{
		"name1": "login_to_fc",
		"label": "Login to Frappe Cloud",
		"type": "Route",
		"route": "#",
		"is_standard": 1,
	},
	{
		"name1": "about",
		"label": "About",
		"type": "Route",
		"icon": "info",
		"route": "#",
		"is_standard": 1,
	},
	{
		"name1": "separator",
		"label": "",
		"type": "Separator",
		"is_standard": 1,
	},
	{
		"name1": "logout",
		"label": "Log out",
		"type": "Route",
		"icon": "log-out",
		"route": "#",
		"is_standard": 1,
	},
]
