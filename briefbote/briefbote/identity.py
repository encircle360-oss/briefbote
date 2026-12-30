"""What the printouts read of ERP-Germany, the app of the family that keeps the legal and tax identity of a company:
the particulars a business letter and an invoice must name (registered office, register, management, liable partners,
chair of the supervisory board, USt-IdNr. and Steuernummer), each as it was valid on the day of the document, and
whether the company was a small business under § 19 UStG on a day.

ERP-Germany is never imported: it is looked up at call time where it is installed and describes interface 1 of its
identity with the functions Briefbote calls (briefbote/setup/identity_source.py), through the functions its page
Schnittstellen (docs/schnittstellen.md of ERP-Germany) lists. Where it is not, or is too old, or has not set up its
fields yet, Briefbote prints what ERPNext itself keeps (name, address, contact, the USt-IdNr. of the field tax_id and
the register of the fields register_type, register_number and register_court where they exist) and a finding that
names what the document lacks and why; it never prints a shorter footer without saying so.
"""

from datetime import date

import frappe

from briefbote.setup import identity_source as source

APP = source.APP
DERIVED = "first_day_derived"
ABSENT = (
	"ERP-Germany, which keeps the legal and tax identity of the company, is not installed, so this document lacks the "
	"registered office, the management and the Steuernummer it must name. Install ERP-Germany and maintain the tab "
	"Legal and Tax of the company."
)
TOO_OLD = (
	"The installed ERP-Germany does not keep the legal and tax identity of the company yet, so this document lacks the "
	"registered office, the management and the Steuernummer it must name. Update ERP-Germany and maintain the tab "
	"Legal and Tax of the company."
)
NOT_SET_UP = (
	"ERP-Germany has not set up the legal and tax identity on the company yet, so this document lacks the registered "
	"office, the management and the Steuernummer it must name. Run bench migrate."
)
FINDINGS = {source.ABSENT: ABSENT, source.TOO_OLD: TOO_OLD, source.NOT_SET_UP: NOT_SET_UP}
NO_MANAGEMENT_ON_DAY = (
	"ERP-Germany names nobody of the management of the company in office on {0}, the day of this document, so it lacks "
	"the management it must name. Enter the term of office on the tab Legal and Tax of the company."
)
NO_TAX_ID_ON_DAY = (
	"ERP-Germany names neither a VAT ID nor a Steuernummer of the company valid on {0}, the day of this document, so it "
	"lacks the number it must name. Enter its validity on the tab Legal and Tax of the company."
)
NO_REGISTERED_OFFICE = (
	"ERP-Germany names no registered office of the company, which a document of its legal form must name. "
	"Enter it on the tab Legal and Tax of the company."
)
DAY_FINDINGS = (NO_MANAGEMENT_ON_DAY, NO_TAX_ID_ON_DAY, NO_REGISTERED_OFFICE)
# The legal forms of ERP-Germany whose documents need not name a registered office, unless the company is registered.
WITHOUT_OFFICE = ("", "Einzelunternehmen", "GbR", "Other")
MANAGEMENT_ROLES = (
	"Managing Director",
	"Executive Board Chair",
	"Executive Board Member",
	"Personally Liable Partner",
	"Owner",
)
TAX_KINDS = ("Tax Number", "VAT ID")


def description() -> dict:
	"""What ERP-Germany says of its identity (describe()), empty where it is not installed or too old."""
	if APP not in frappe.get_installed_apps():
		return {}
	try:
		return frappe.get_attr(f"{APP}.identity.describe")() or {}
	except AttributeError, ImportError:
		return {}


def state() -> str:
	"""absent, too old, not set up or ready (briefbote/setup/identity_source.py), asked once per request."""
	if frappe.flags.briefbote_identity is None:
		present = APP in frappe.get_installed_apps()
		frappe.flags.briefbote_identity = source.state(present, description() or None)
	return frappe.flags.briefbote_identity


def marks_derived_days(table: str) -> bool:
	"""Whether ERP-Germany's table has the mark of a derived first day (describe()["row_fields"]); an older ERP-Germany
	has not, and the mark is not set then."""
	return table in ((description().get("row_fields") or {}).get(DERIVED) or ())


def installed() -> bool:
	"""Whether ERP-Germany keeps the identity Briefbote reads."""
	return state() == source.READY


def finding() -> str:
	"""Why the printouts lack particulars of the identity, in English for translation; empty where ERP-Germany keeps it."""
	return FINDINGS.get(state(), "")


def function(name: str):
	"""A function of erp_germany.identity; only to be called where it is installed."""
	return frappe.get_attr(f"{APP}.identity.{name}")


def legal_block(company: str, day: date, lang: str | None = None) -> dict | None:
	"""The particulars of the company as they were valid on the day, in the language lang, else that of the print; None
	where ERP-Germany does not keep them."""
	if not company or not installed():
		return None
	return function("legal_block")(company, day, lang or frappe.local.lang)


def small_business(company: str, day: date) -> bool | None:
	"""Whether the company was a small business on the day, as ERP-Germany says: True, False, or None where it knows
	no tax regime for the day, or does not keep the identity."""
	if not installed():
		return None
	status = function("is_small_business")(company, day)
	return None if status is None else bool(status)


def gaps(company: str, particulars) -> list[str]:
	"""What the document must name of the company and ERP-Germany does not give: the registered office of a company
	whose legal form or register asks for it, management where it has rows of the management but none in office on the
	day of the document, a VAT ID or Steuernummer where it has rows of them but none valid then."""
	if not company or not installed():
		return []
	found = []
	if not particulars.registered_office:
		form = frappe.db.get_value("Company", company, ["legal_form", "register_number"], as_dict=True) or {
			{}
		}
		if (form.get("legal_form") or "") not in WITHOUT_OFFICE or form.get("register_number"):
			found.append(NO_REGISTERED_OFFICE)
	management = particulars.managing_directors or particulars.executive_board or particulars.liable_partners
	if not management and frappe.db.count(
		"Company Officer", {"parent": company, "parenttype": "Company", "role": ("in", MANAGEMENT_ROLES)}
	):
		found.append(NO_MANAGEMENT_ON_DAY)
	if not (particulars.vat_id or particulars.tax_number) and frappe.db.count(
		"Company Tax Registration", {"parent": company, "parenttype": "Company", "kind": ("in", TAX_KINDS)}
	):
		found.append(NO_TAX_ID_ON_DAY)
	return found
