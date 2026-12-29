"""The tax case of a document from the classification of its tax template, and whether its company is a small
business on a day: the one place where Briefbote reads them.

Steuerbote classifies every sales and purchase tax template and stores on it the case (steuerbote_tax_case), the VAT
category of EN 16931 that follows from it (steuerbote_vat_category), the key of the legal notice
(steuerbote_tax_notice) and, on a purchase template, the reason of an exemption (steuerbote_tax_exemption_reason).
Briefbote reads these Custom Fields by their names and never imports Steuerbote; where they are absent every document
is UNCLASSIFIED and prints no notice of a tax case, and the check of the settings tells a site without Steuerbote
from one whose Steuerbote lacks its fields. The wording of each notice stays Briefbote's (briefbote/invoice/document.py).

Whether a company is a small business under § 19 UStG on a day is asked at the moment of printing, of the first app
of SMALL_BUSINESS_PROVIDERS that is installed: ERP-Germany, which owns the tax regime of a company by period, then
Steuerbote. The day is the last day of the service the document states, so that a reprint of an invoice from before
a change of the status prints the notice of its own day. The answer is True, False or None, where the app knows no
status for the day: such an invoice prints as a regular taxpayer's and carries a finding that names the day and the
app to maintain the status in. An installed app without the function is no provider. Without a provider no company
is one, and the check of the settings warns.
"""

from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate

from briefbote.invoice.document import UNCLASSIFIED, TaxCase
from briefbote.setup import check as checks

CASE_FIELD = "steuerbote_tax_case"
CATEGORY_FIELD = "steuerbote_vat_category"
NOTICE_FIELD = "steuerbote_tax_notice"
PURCHASE_REASON_FIELD = "steuerbote_tax_exemption_reason"
SALES_TEMPLATE = "Sales Taxes and Charges Template"
PURCHASE_TEMPLATE = "Purchase Taxes and Charges Template"
CLASSIFYING_APP = "steuerbote"
# The apps that give the small-business status, the owner first, each with its function by name and its name.
SMALL_BUSINESS_PROVIDERS = (
	("erp_germany", "erp_germany.identity.is_small_business"),
	("steuerbote", "steuerbote.steuerbote.tax_cases.is_small_business"),
)
PROVIDER_NAMES = {
	"erp_germany.identity.is_small_business": "ERP-Germany",
	"steuerbote.steuerbote.tax_cases.is_small_business": "Steuerbote",
}
NO_DAY = "The small-business status of {0} needs the day of the service."


def available(doctype: str = SALES_TEMPLATE) -> bool:
	"""Whether the templates of the kind carry the classification."""
	meta = frappe.get_meta(doctype)
	return all(meta.has_field(field) for field in (CASE_FIELD, CATEGORY_FIELD, NOTICE_FIELD))


def classification_state() -> str:
	"""Whether the templates carry the classification, or why not: Steuerbote missing, or its fields missing."""
	if available():
		return checks.AVAILABLE
	return checks.FIELDS_MISSING if CLASSIFYING_APP in frappe.get_installed_apps() else checks.APP_MISSING


def classification(doctype: str, template: str | None) -> TaxCase:
	"""The tax case of a document with the template; UNCLASSIFIED for no template, a template without case or a site
	without the fields."""
	if not template or not available(doctype):
		return UNCLASSIFIED
	values = frappe.db.get_value(doctype, template, [CASE_FIELD, CATEGORY_FIELD, NOTICE_FIELD], as_dict=True)
	if not values or not values.get(CASE_FIELD):
		return UNCLASSIFIED
	return TaxCase(values.get(CATEGORY_FIELD) or "", values.get(NOTICE_FIELD) or "")


def purchase_reason(template: str | None) -> str:
	"""The reason of an exemption the purchase template names; empty without one or without the field."""
	if not template or not frappe.get_meta(PURCHASE_TEMPLATE).has_field(PURCHASE_REASON_FIELD):
		return ""
	return (frappe.db.get_value(PURCHASE_TEMPLATE, template, PURCHASE_REASON_FIELD) or "").strip()


def unclassified(doctype: str, templates: list[str]) -> tuple[str, ...]:
	"""The templates of the names that have no tax case."""
	if not templates:
		return ()
	cases = dict(
		frappe.get_all(
			doctype, filters={"name": ["in", templates]}, fields=["name", CASE_FIELD], as_list=True
		)
	)
	return tuple(name for name in templates if not cases.get(name))


def small_business_provider() -> str | None:
	"""The function of the first installed app that has it and gives the small-business status; None without one."""
	installed = frappe.get_installed_apps()
	return next(
		(function for app, function in SMALL_BUSINESS_PROVIDERS if app in installed and _resolves(function)),
		None,
	)


def provider_name(function: str) -> str:
	return PROVIDER_NAMES.get(function, function)


def small_business(company: str, day: date | str | None) -> bool | None:
	"""Whether the company is a small business under § 19 UStG on the day, as the app that gives the status says: True,
	False, or None where it knows no status for the day; False without such an app. A missing day is refused, never
	taken as today."""
	if not day:
		frappe.throw(_(NO_DAY).format(company))
	function = small_business_provider()
	if function is None:
		return False
	return _ask(function, company, getdate(day))


def _resolves(function: str) -> bool:
	try:
		frappe.get_attr(function)
	except AttributeError, ImportError:
		return False
	return True


def _ask(function: str, company: str, day: date) -> bool | None:
	status = frappe.get_attr(function)(company, day)
	return None if status is None else bool(status)
