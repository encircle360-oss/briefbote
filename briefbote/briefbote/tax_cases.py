"""The tax case of a document from the classification of its tax template, and whether its company is a small
business on a day: the one place where Briefbote reads them.

Steuerbote classifies every sales and purchase tax template and stores on it the case (steuerbote_tax_case), the VAT
category of EN 16931 that follows from it (steuerbote_vat_category) and the key of the legal notice
(steuerbote_tax_notice). Briefbote reads these Custom Fields by their names and never imports Steuerbote; where they
are absent, because Steuerbote is not installed, every document is UNCLASSIFIED and prints no notice of a tax case,
and the check of the settings names the app that classifies. The wording of each notice stays Briefbote's
(briefbote/invoice/document.py).

Whether a company is a small business under § 19 UStG on a day is asked of Steuerbote's documented function at the
moment of printing, so that a reprint of an invoice from before a change of the status prints the notice of its own
day; without Steuerbote no company is one.
"""

from datetime import date

import frappe

from briefbote.invoice.document import UNCLASSIFIED, TaxCase

CASE_FIELD = "steuerbote_tax_case"
CATEGORY_FIELD = "steuerbote_vat_category"
NOTICE_FIELD = "steuerbote_tax_notice"
SALES_TEMPLATE = "Sales Taxes and Charges Template"
PURCHASE_TEMPLATE = "Purchase Taxes and Charges Template"
CLASSIFYING_APP = "steuerbote"
SMALL_BUSINESS = "steuerbote.steuerbote.tax_cases.is_small_business"


def available(doctype: str = SALES_TEMPLATE) -> bool:
	"""Whether the templates of the kind carry the classification."""
	meta = frappe.get_meta(doctype)
	return all(meta.has_field(field) for field in (CASE_FIELD, CATEGORY_FIELD, NOTICE_FIELD))


def classification(doctype: str, template: str | None) -> TaxCase:
	"""The tax case of a document with the template; UNCLASSIFIED for no template, a template without case or a site
	without the fields."""
	if not template or not available(doctype):
		return UNCLASSIFIED
	values = frappe.db.get_value(doctype, template, [CASE_FIELD, CATEGORY_FIELD, NOTICE_FIELD], as_dict=True)
	if not values or not values.get(CASE_FIELD):
		return UNCLASSIFIED
	return TaxCase(values.get(CATEGORY_FIELD) or "", values.get(NOTICE_FIELD) or "")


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


def small_business(company: str, day: date) -> bool:
	"""Whether the company is a small business under § 19 UStG on the day, as Steuerbote says."""
	if CLASSIFYING_APP not in frappe.get_installed_apps():
		return False
	return bool(frappe.get_attr(SMALL_BUSINESS)(company, day))
