app_name = "briefbote"
app_title = "Briefbote"
app_publisher = "encircle360 GmbH"
app_description = "Print formats for the business documents of German companies in ERPNext, laid out to DIN 5008: from the quotation through invoice, credit note and dunning letter to the purchase order"
app_email = "oss@encircle360.com"
app_license = "AGPL-3.0-or-later"
app_home = "/desk/geschäftspost"

required_apps = ["frappe/erpnext"]

# The apps screen and the app switcher of the desk list an app from this entry. Briefbote also mounts its dock on the
# rail of ERPNext (dock/briefbote), and where the desk has that rail, Frappe keeps a mounted app off the apps screen;
# the entry still offers Briefbote as the default app of a user.
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": "/assets/briefbote/images/briefbote-logo.svg",
		"title": app_title,
		"route": app_home,
		"has_permission": "briefbote.permissions.has_app_permission",
	}
]

# The icon of the module on the rail and in the header of its sidebar.
app_include_icons = ["/assets/briefbote/icons/module-icons.svg"]

# The field that marks a Purchase Invoice as a self-billing invoice (Gutschrift). The block Über Briefbote of the
# workspace is a Custom HTML Block, which has no module; bench migrate imports it
# anew each time.
fixtures = [
	{"dt": "Custom Field", "filters": [["module", "=", "Briefbote"]]},
	{"dt": "Custom HTML Block", "filters": [["name", "=", "Über Briefbote"]]},
]

# What the print formats read beyond the fields of their document (briefbote/briefbote/printing.py).
jinja = {
	"methods": [
		"briefbote.briefbote.printing.briefbote_letter",
		"briefbote.briefbote.printing.briefbote_invoice",
		"briefbote.briefbote.printing.briefbote_self_billing",
		"briefbote.briefbote.annex.briefbote_timesheets",
		"briefbote.briefbote.printing.briefbote_page_counter",
		"briefbote.briefbote.sales.briefbote_quotation",
		"briefbote.briefbote.sales.briefbote_sales_order",
		"briefbote.briefbote.sales.briefbote_proforma",
		"briefbote.briefbote.sales.briefbote_advance_invoice",
		"briefbote.briefbote.sales.briefbote_delivery_letter",
		"briefbote.briefbote.sales.briefbote_delivery_note",
		"briefbote.briefbote.dunning.briefbote_dunning",
		"briefbote.briefbote.dunning.briefbote_dunning_language",
		"briefbote.briefbote.receipt.briefbote_payment",
		"briefbote.briefbote.receipt.briefbote_payment_letter",
		"briefbote.briefbote.receipt.briefbote_remittance",
		"briefbote.briefbote.purchase.briefbote_purchase_order",
		"briefbote.briefbote.purchase.briefbote_request_letter",
		"briefbote.briefbote.purchase.briefbote_request_for_quotation",
		"briefbote.briefbote.purchase.briefbote_return_letter",
		"briefbote.briefbote.purchase.briefbote_purchase_return",
		"briefbote.briefbote.sales.briefbote_packing_letter",
		"briefbote.briefbote.sales.briefbote_packing_slip",
		"briefbote.briefbote.correspondence.briefbote_business_letter_frame",
		"briefbote.briefbote.correspondence.briefbote_business_letter",
	]
}

# The print format Geschäftsbrief and its entries in the menu exist only where another app brings the Business Letter
# (briefbote/briefbote/optional): they follow the DocTypes of the site after installing and migrating, when another
# app is installed and before one is uninstalled.
after_install = "briefbote.briefbote.optional.sync"
after_migrate = ["briefbote.briefbote.optional.sync", "briefbote.briefbote.identity_handover.execute"]
after_app_install = ["briefbote.briefbote.optional.app_installed"]
before_app_uninstall = ["briefbote.briefbote.optional.app_uninstalling"]
before_uninstall = ["briefbote.briefbote.identity_handover.forget"]

# The print view of the desk: its button Drucken prints the PDF of the generator for the print formats of Briefbote,
# not the preview of the browser (briefbote/public/js/print_view.js).
page_js = {"print": "public/js/print_view.js"}

# A Sales Invoice whose timesheets hold other hours than its positions in the unit of time bill gets a warning on saving
# (briefbote/briefbote/annex.py); it is saved nonetheless. So is a Business Letter without a subject
# (briefbote/briefbote/correspondence.py): DIN 5008 makes a subject usual, not required. The event does nothing on a
# site without the DocType. The SEPA mandate of an invoice and the debit in its e-invoice are Forderungsbote's. On
# submitting, a Sales Invoice stores whether its printout points a consumer to default after 30 days, which Briefbote
# answers Forderungsbote (briefbote/briefbote/dunning.py).
doc_events = {
	"Sales Invoice": {
		"validate": ["briefbote.briefbote.annex.warn_on_mismatch"],
		"before_submit": "briefbote.briefbote.dunning.store_consumer_notice",
	},
	"Business Letter": {"validate": "briefbote.briefbote.correspondence.warn_without_subject"},
}

# Forderungsbote asks whether an invoice pointed a consumer to default 30 days after due date and receipt (§ 286
# Abs. 3 Satz 1 BGB); Briefbote knows it from the rule the print format Rechnung prints the notice by
# (briefbote/briefbote/dunning.py).
forderungsbote_consumer_default_notice = ["briefbote.briefbote.dunning.consumer_default_notice"]
