"""Setting up Briefbote without the desk: what a company lacks for its printouts, whitelisted for scripts that provision
a site through the REST API; docs/einrichtung.md shows the call. The tax case of each tax template is Steuerbote's
(briefbote/briefbote/tax_cases.py); the check names the templates without one.
"""

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_default_address
from frappe.translate import print_language
from frappe.utils import cint, formatdate, getdate, nowdate

from briefbote.briefbote import base_rates, printing, receivables, tax_cases
from briefbote.dunning import bundesbank, interest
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
	tax_id = frappe.db.get_value("Company", company, "tax_id")
	particulars = printing.company_particulars(company, config)
	return checks.Company(
		name=company,
		has_settings=True,
		blank_paper=config.stationery == printing.BLANK_PAPER,
		logo=bool(config.logo),
		address=bool(config.company_address or get_default_address("Company", company)),
		registered_office=bool(config.registered_office),
		register=bool(particulars.register_court and particulars.register_number),
		management=bool(particulars.managing_directors or particulars.executive_board),
		vat_id=bool(tax_id),
		tax_number=bool(config.tax_number),
		bank_accounts=len(config.bank_accounts),
		logo_readable=not config.logo or bool(printing.logo_proportions(config.logo, company)),
		return_address_fits=not config.print_return_address or letter.return_address(particulars).fits,
		foot_overflows=_foot_overflows(particulars),
		advance_invoices=bool(cint(frappe.db.get_single_value("Selling Settings", "enable_proforma_invoice")))
		and bool(frappe.db.exists("Print Format", {"name": printing.ADVANCE_FORMAT, "disabled": 0})),
		classification=tax_cases.classification_state(),
		small_business_provider=tax_cases.small_business_provider() is not None,
		small_business_unknown=_small_business_unknown(company),
		unmapped_sales=_unclassified(tax_cases.SALES_TEMPLATE, company),
		unmapped_purchase=_unclassified(tax_cases.PURCHASE_TEMPLATE, company),
		receivables=receivables.installed(),
	)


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


@frappe.whitelist()
def check(company: str) -> list[dict]:
	"""What the company lacks for its printouts: a list of level and message, in the language of the user."""
	_allow(company)
	return [
		{"level": finding.level, "message": _(finding.text).format(*finding.values)}
		for finding in checks.findings(_company(company))
	] + _base_rate(company)


def _base_rate(company: str) -> list[dict]:
	"""Warnings where the settings hold no base rate for today or none for the half-year of today, so that dunning
	letters can check their interest (briefbote/dunning/interest.py), and where the switched-on retrieval from the
	Bundesbank has stopped succeeding (briefbote/briefbote/base_rates.py)."""
	if not frappe.db.exists(SETTINGS, company):
		return []
	settings = frappe.get_doc(SETTINGS, company)
	rates = base_rates.stored(settings)
	today = getdate(nowdate())
	messages = base_rates.overdue(settings)
	missing = interest.missing_half_year(rates, today)
	if missing:
		newest = max(row.valid_from for row in rates)
		messages.insert(
			0,
			_(interest.MISSING_HALF_YEAR).format(
				formatdate(missing), formatdate(newest), bundesbank.ANNOUNCEMENT
			),
		)
	elif not interest.covers(rates, today, today):
		messages.insert(0, _(interest.NO_BASE_RATE_TODAY).format(formatdate(today)))
	return [{"level": checks.WARNING, "message": message} for message in messages]
