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
installing Forderungsbote first takes them over, and the next migration runs this patch again. Without either, the
custom field, whose link would lead to a DocType no app ships, is removed; its column and the empty table stay, and
Forderungsbote finds them when it is installed later.

The columns of the settings are read by name, since the patch runs before the DocType loses its fields; Frappe keeps a
column after its field is gone."""

import frappe

APP = "forderungsbote"
MODULE = "Forderungsbote"
DOCTYPE = "SEPA Mandate"
FIELD = "Sales Invoice-sepa_mandate"
SETTINGS = "Business Document Settings"
INSTALL_FIRST = (
	"Briefbote no longer keeps SEPA direct debit, and this site holds SEPA mandates or direct-debit settings in the "
	"Einstellungen Geschäftspost. Install Forderungsbote first (bench --site {0} install-app forderungsbote): it takes "
	"over the mandates, the creditor identifiers and the mode of payment for direct debit. Then run bench migrate again."
)


def execute():
	if APP in frappe.get_installed_apps():
		hand_over()
		copy_settings()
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


def copy_settings() -> None:
	"""A company keeps a creditor identifier it already has in Forderungsbote; a mode of payment that is gone is
	skipped. Briefbote stored an identifier only once its check digits were checked, as Forderungsbote checks them."""
	for company, identifier in _settings_rows("company", "creditor_identifier"):
		if (
			identifier
			and frappe.db.exists("Company", company)
			and not frappe.db.get_value("Company", company, "sepa_creditor_identifier")
		):
			frappe.db.set_value("Company", company, "sepa_creditor_identifier", identifier)
	for (mode,) in _settings_rows("direct_debit_mode_of_payment"):
		if mode and frappe.db.exists("Mode of Payment", mode):
			frappe.db.set_value("Mode of Payment", mode, "sepa_direct_debit", 1)
