"""Hand SEPA direct debit to Forderungsbote before the files of the apps are synced, in the order Forderungsbote
prescribes for the print app (docs/en/interfaces.md of Forderungsbote, "Shared with the print app"):

1. Where Forderungsbote is installed, the DocType SEPA Mandate and the custom field Sales Invoice-sepa_mandate get its
   module, so that no sync and no later removal of Briefbote drops the mandates or the links of the invoices. The
   creditor identifiers and the mode of payment for direct debit of the Einstellungen Geschäftspost go to the company
   and the mode of payment where Forderungsbote keeps them; what Forderungsbote already holds stays.
2. Briefbote ships neither the JSON of the DocType nor the row of the custom field any more, nor its hooks on the
   Sales Invoice.
3. Nothing of the DocType, its table or the custom field is deleted while it holds anything.

On a site without Forderungsbote that holds mandates or direct-debit settings, the migration stops with what to do:
installing Forderungsbote first takes them over, and the next migration runs this patch again. Frappe has no
maintenance mode for that time: the newer code of Briefbote runs, and invoices ask for a transfer until Forderungsbote
is installed; hence the documentation recommends installing Forderungsbote before updating Briefbote. An installed
Forderungsbote that is too old for the fields this patch writes stops the migration as well, with what to update.

Direct debit was a setting per company and becomes one mark on the mode of payment for the whole site. A company that
uses a marked mode on its invoices without having named it for direct debit announces a direct debit from now on; the
patch names each such company, and each company whose creditor identifier in Forderungsbote differs from the one
Briefbote printed, in the output of the migration and in the Error Log. Without either, the
custom field, whose link would lead to a DocType no app ships, is removed; its column and the empty table stay, and
Forderungsbote finds them when it is installed later.

The columns of the settings are read by name, since the patch runs before the DocType loses its fields; Frappe keeps a
column after its field is gone."""

import frappe

from briefbote.briefbote import receivables
from briefbote.setup import owner

APP = "forderungsbote"
MODULE = "Forderungsbote"
DOCTYPE = "SEPA Mandate"
FIELD = "Sales Invoice-sepa_mandate"
SETTINGS = "Business Document Settings"
TOO_OLD = (
	"Forderungsbote on this site is too old for this update of Briefbote: it does not describe interface {0} with "
	"the functions Briefbote reads. Update Forderungsbote first (bench update --apps forderungsbote, then bench "
	"migrate)."
)
SHARED_MODE = (
	"The mode of payment {0} is now collected by SEPA direct debit for the whole site, since {1} named it for direct "
	"debit. Invoices of {2} use it without having named it, and from now on announce a direct debit. Where {2} is not "
	"to collect by direct debit, give its payment terms a mode of payment of its own."
)
SHARED_TEMPLATE = (
	"The mode of payment {0} is now collected by SEPA direct debit for the whole site, since {1} named it for direct "
	"debit. The payment terms template {2} uses it and belongs to no company; every invoice made with it now announces "
	"a direct debit. Where it serves a company that is not to collect by direct debit, give that company a template "
	"with a mode of payment of its own."
)
OTHER_IDENTIFIER = (
	"{0} has the creditor identifier {1} in Forderungsbote, which is kept; Briefbote printed {2} from its settings. "
	"Check which one is right."
)
LOG_TITLE = "Briefbote: SEPA direct debit handed over to Forderungsbote"
INSTALL_FIRST = (
	"Briefbote no longer keeps SEPA direct debit, and this site holds SEPA mandates or direct-debit settings in the "
	"Einstellungen Geschäftspost. Install Forderungsbote first (bench --site {0} install-app forderungsbote): it takes "
	"over the mandates, the creditor identifiers and the mode of payment for direct debit. Then run bench migrate again."
)


def execute():
	if APP in frappe.get_installed_apps():
		if receivables.state() != owner.READY:
			frappe.throw(TOO_OLD.format(owner.INTERFACE))
		hand_over()
		report(copy_settings())
	elif holds_direct_debit():
		frappe.throw(INSTALL_FIRST.format(frappe.local.site))
	elif frappe.db.exists("Custom Field", FIELD):
		frappe.delete_doc("Custom Field", FIELD, ignore_permissions=True, force=True)


def hand_over() -> None:
	if frappe.db.exists("DocType", DOCTYPE):
		frappe.db.set_value("DocType", DOCTYPE, "module", MODULE, update_modified=False)
		frappe.clear_cache(doctype=DOCTYPE)
	if frappe.db.exists("Custom Field", FIELD):
		frappe.db.set_value("Custom Field", FIELD, "module", MODULE, update_modified=False)


def _settings_rows(*columns: str) -> list[tuple]:
	"""The values of the columns of the settings, where the table and every column exist."""
	if not frappe.db.table_exists(SETTINGS) or not set(columns) <= set(frappe.db.get_table_columns(SETTINGS)):
		return []
	table = frappe.qb.DocType(SETTINGS)
	return frappe.qb.from_(table).select(*(table[column] for column in columns)).run()


def holds_direct_debit() -> bool:
	if frappe.db.table_exists(DOCTYPE) and frappe.db.count(DOCTYPE):
		return True
	return any(
		mode or identifier
		for mode, identifier in _settings_rows("direct_debit_mode_of_payment", "creditor_identifier")
	)


def copy_settings() -> list[str]:
	"""A company keeps a creditor identifier it already has in Forderungsbote; a mode of payment that is gone is
	skipped. Briefbote stored an identifier only once its check digits were checked, as Forderungsbote checks them.
	Returns what a person should look at."""
	notes = []
	for company, identifier in _settings_rows("company", "creditor_identifier"):
		if not identifier or not frappe.db.exists("Company", company):
			continue
		kept = frappe.db.get_value("Company", company, "sepa_creditor_identifier")
		if not kept:
			frappe.db.set_value("Company", company, "sepa_creditor_identifier", identifier)
		elif kept != identifier:
			notes.append(OTHER_IDENTIFIER.format(company, kept, identifier))
	named = {}
	for company, mode in _settings_rows("company", "direct_debit_mode_of_payment"):
		if mode and frappe.db.exists("Mode of Payment", mode):
			frappe.db.set_value("Mode of Payment", mode, "sepa_direct_debit", 1)
			named.setdefault(mode, set()).add(company)
	for mode, companies in sorted(named.items()):
		used, loose = _users_of(mode)
		for company in sorted(used - companies):
			notes.append(SHARED_MODE.format(mode, ", ".join(sorted(companies)), company))
		for template in sorted(loose):
			notes.append(SHARED_TEMPLATE.format(mode, ", ".join(sorted(companies)), template))
	return notes


def _templates_with(mode: str) -> set[str]:
	"""The payment terms templates with a term in the mode of payment."""
	return set(
		frappe.get_all("Payment Terms Template Detail", filters={"mode_of_payment": mode}, pluck="parent")
	)


def _users_of(mode: str) -> tuple[set[str], set[str]]:
	"""The companies that use the mode of payment: in the payment schedule of an invoice, in the payment terms template
	that is their default, or in that of a customer with an account at them; and the templates with the mode that are
	used by no invoice, no company's default and no customer's with an account at a company."""
	schedule = frappe.qb.DocType("Payment Schedule")
	invoice = frappe.qb.DocType("Sales Invoice")
	used = set(
		frappe.qb.from_(schedule)
		.join(invoice)
		.on(schedule.parent == invoice.name)
		.select(invoice.company)
		.distinct()
		.where(schedule.parenttype == "Sales Invoice")
		.where(schedule.mode_of_payment == mode)
		.run(pluck=True)
	)
	templates = _templates_with(mode)
	if not templates:
		return used, set()
	tied = set(
		frappe.get_all(
			"Sales Invoice",
			filters={"payment_terms_template": ("in", templates)},
			pluck="payment_terms_template",
		)
	)
	for company, template in frappe.get_all(
		"Company",
		filters={"payment_terms": ("in", templates)},
		fields=["name", "payment_terms"],
		as_list=True,
	):
		used.add(company)
		tied.add(template)
	customers = frappe.get_all(
		"Customer",
		filters={"payment_terms": ("in", templates)},
		fields=["name", "payment_terms"],
		as_list=True,
	)
	for customer, template in customers:
		companies = frappe.get_all(
			"Party Account", filters={"parenttype": "Customer", "parent": customer}, pluck="company"
		)
		used.update(company for company in companies if company)
		if companies:
			tied.add(template)
	return used, templates - tied


def report(notes: list[str]) -> None:
	"""Each note in the output of the migration and, all together, in the Error Log."""
	for note in notes:
		print(note)  # noqa: T201 - the output of bench migrate is where an operator reads it
	if notes:
		frappe.log_error(title=LOG_TITLE, message="\n\n".join(notes))
