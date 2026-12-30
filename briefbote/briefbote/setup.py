"""Setting up Briefbote without the desk: what a company lacks for its printouts, whitelisted for scripts that provision
a site through the REST API; docs/einrichtung.md shows the call. The tax case of each tax template is Steuerbote's
(briefbote/briefbote/tax_cases.py); the check names the templates without one.
"""

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_default_address
from frappe.translate import print_language
from frappe.utils import cint, formatdate, getdate, nowdate

from briefbote.briefbote import identity, printing, receivables, tax_cases
from briefbote.layout import letter
from briefbote.setup import check as checks

SETTINGS = printing.SETTINGS
# Who may read what a company lacks: the roles that may change the settings.
ROLES = ("Accounts Manager", "System Manager")


def _allow(company: str) -> None:
	"""The role first, then the company: a user limited to some companies of the site by User Permissions reads and
	sets up only those, as the settings themselves allow."""
	if not set(ROLES) & set(frappe.get_roles()):
		frappe.throw(
			_("Only an Accounts Manager or a System Manager may set up Briefbote."), frappe.PermissionError
		)
	frappe.has_permission("Company", "read", doc=company, throw=True)


# The languages a document prints in, with their names for the check.
PRINT_LANGUAGES = {"de": "German", "en": "English"}


def _foot_overflows(particulars: letter.Company) -> tuple[tuple[str, str, str], ...]:
	"""Each block of the footer that needs more than four lines, in each language of the printouts, in the words of
	the user."""
	found = []
	for language, label in PRINT_LANGUAGES.items():
		with print_language(language):
			overflows = letter.foot_overflows(particulars, printing.t)
		found += [
			(_(name, context=printing.CONTEXT), str(lines), _(label, context=printing.CONTEXT))
			for name, lines in overflows
		]
	return tuple(found)


def _templates(doctype: str, company: str) -> list[str]:
	return frappe.get_all(doctype, filters={"company": company, "disabled": 0}, pluck="name", order_by="name")


def _company(company: str) -> checks.Company:
	if not frappe.db.exists(SETTINGS, company):
		return checks.Company(name=company, has_settings=False)
	config = frappe.get_doc(SETTINGS, company)
	particulars = printing.company_particulars(company, config, getdate(nowdate()))
	return checks.Company(
		name=company,
		has_settings=True,
		blank_paper=config.stationery == printing.BLANK_PAPER,
		logo=bool(config.logo),
		address=bool(config.company_address or get_default_address("Company", company)),
		registered_office=bool(particulars.registered_office),
		register=bool(particulars.register_court and particulars.register_number),
		management=bool(
			particulars.managing_directors or particulars.executive_board or particulars.liable_partners
		),
		vat_id=bool(particulars.vat_id),
		tax_number=bool(particulars.tax_number),
		bank_accounts=len(config.bank_accounts),
		logo_readable=not config.logo or bool(printing.logo_proportions(config.logo, company)),
		return_address_fits=not config.print_return_address or letter.return_address(particulars).fits,
		foot_overflows=_foot_overflows(particulars),
		advance_invoices=bool(cint(frappe.db.get_single_value("Selling Settings", "enable_proforma_invoice")))
		and bool(frappe.db.exists("Print Format", {"name": printing.ADVANCE_FORMAT, "disabled": 0})),
		classification=tax_cases.classification_state(),
		identity=identity.state(),
		left_tax_number=_left_tax_number(company),
		left_particulars=_left_particulars(company),
		small_business_unknown=_small_business_unknown(company),
		unmapped_sales=_unclassified(tax_cases.SALES_TEMPLATE, company),
		unmapped_purchase=_unclassified(tax_cases.PURCHASE_TEMPLATE, company),
		receivables=receivables.state(),
		**_dunning_types(company),
	)


def _left_tax_number(company: str) -> str:
	"""The Steuernummer the earlier settings held, where ERP-Germany holds none for the company yet; Frappe keeps the
	column of the field the settings no longer have."""
	if not identity.installed() or "tax_number" not in frappe.db.get_table_columns(SETTINGS):
		return ""
	number = (frappe.db.get_value(SETTINGS, company, "tax_number") or "").strip()
	if not number or frappe.db.count(
		"Company Tax Registration", {"parent": company, "parenttype": "Company", "kind": "Tax Number"}
	):
		return ""
	return number


def _left_particulars(company: str) -> tuple[tuple[str, str], ...]:
	"""What the earlier settings hold and ERP-Germany does not, with its value, for a person to enter: registered
	office, register and management; Frappe keeps the columns of the fields the settings no longer have."""
	if not identity.installed():
		return ()
	columns = set(frappe.db.get_table_columns(SETTINGS))
	wanted = [
		column
		for column in (
			"registered_office",
			"register_court",
			"register_number",
			"managing_directors",
			"executive_board",
			"supervisory_board_chair",
		)
		if column in columns
	]
	if not wanted:
		return ()
	old = frappe.db.get_value(SETTINGS, company, wanted, as_dict=True) or {}
	held = (
		frappe.db.get_value(
			"Company", company, ["registered_office", "register_number", "register_court"], as_dict=True
		)
		or {}
	)
	found = []
	if (old.get("registered_office") or "").strip() and not held.get("registered_office"):
		found.append((checks.LEFT_REGISTERED_OFFICE, old.registered_office.strip()))
	register = ", ".join(
		part
		for part in ((old.get("register_court") or "").strip(), (old.get("register_number") or "").strip())
		if part
	)
	if register and not (held.get("register_number") or held.get("register_court")):
		found.append((checks.LEFT_REGISTER, register))
	management = ", ".join(
		line.strip()
		for column in ("managing_directors", "executive_board", "supervisory_board_chair")
		for line in (old.get(column) or "").splitlines()
		if line.strip()
	)
	if management and not frappe.db.count("Company Officer", {"parent": company, "parenttype": "Company"}):
		found.append((checks.LEFT_MANAGEMENT, management))
	return tuple(found)


def _unclassified(doctype: str, company: str) -> tuple[str, ...]:
	if not tax_cases.available(doctype):
		return ()
	return tax_cases.unclassified(doctype, _templates(doctype, company))


def _small_business_unknown(company: str) -> tuple[str, ...]:
	"""Today and the app to maintain it in, where the app that gives the small-business status knows none for today."""
	function = tax_cases.small_business_provider()
	today = getdate(nowdate())
	if function is None or tax_cases.small_business(company, today) is not None:
		return ()
	return (formatdate(today), tax_cases.provider_name(function))


def _dunning_types(company: str) -> dict:
	"""The Dunning Types of the company whose letters claim nothing: a level of Forderungsbote without a Dunning
	Letter Text, and a Dunning Type that is no level (briefbote/dunning/letter.py)."""
	if not receivables.installed():
		return {}
	types = frappe.get_all(
		"Dunning Type", filters={"company": company}, fields=["name", "dunning_level"], order_by="name"
	)
	texts = set(
		frappe.get_all(
			"Dunning Letter Text",
			filters={"parenttype": "Dunning Type", "parent": ("in", [row.name for row in types] or [""])},
			pluck="parent",
		)
	)
	return {
		"levels_without_text": tuple(
			row.name for row in types if row.dunning_level and row.name not in texts
		),
		"types_without_level": tuple(row.name for row in types if not row.dunning_level),
	}


@frappe.whitelist()
def check(company: str) -> list[dict]:
	"""What the company lacks for its printouts: a list of level and message, in the language of the user."""
	_allow(company)
	return [
		{"level": finding.level, "message": _(finding.text).format(*finding.values)}
		for finding in checks.findings(_company(company))
	]
