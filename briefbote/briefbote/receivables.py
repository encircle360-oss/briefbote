"""What the printouts read of Forderungsbote, the app of the family that owns the claim after the invoice: whether a
mode of payment is collected by SEPA direct debit, the creditor identifier of a company, the SEPA mandate an invoice
names, whether a customer is a consumer and the printed title of a reference rate.

Forderungsbote is never imported: it is looked up at call time where it is installed and describes the interface
Briefbote reads (briefbote/setup/owner.py), through the functions and data its page Interfaces
(docs/en/interfaces.md of Forderungsbote) lists. An installed Forderungsbote that is too old counts as absent, and the
check of the settings says so. The declaration of direct debit comes from its
function, which needs no right. The creditor identifier and the mandate are read from its documented field and
DocType by name, as a printout reads customer, address and bank account, so that the same invoice prints the same for
everyone who prints it, a customer in the portal included. Without Forderungsbote no mode of payment is collected by
direct debit, no company has a creditor identifier and no invoice names a mandate, and a consumer is a customer of
type Individual.
"""

import frappe

from briefbote.setup import owner

APP = owner.APP
MANDATE = "SEPA Mandate"
CREDITOR_FIELD = "sepa_creditor_identifier"
CONSUMER_FIELD = "consumer"


def state() -> str:
	"""absent, too old or ready (briefbote/setup/owner.py), asked once per request."""
	if frappe.flags.briefbote_receivables is None:
		present = APP in frappe.get_installed_apps()
		description = None
		if present:
			try:
				description = frappe.get_attr(f"{APP}.api.describe")()
			except AttributeError:
				description = None
		frappe.flags.briefbote_receivables = owner.state(present, description)
	return frappe.flags.briefbote_receivables


def installed() -> bool:
	"""Whether Forderungsbote is installed and speaks the interface Briefbote reads."""
	return state() == owner.READY


def function(name: str):
	"""A function of the interface of Forderungsbote; only to be called where it is installed."""
	return frappe.get_attr(f"{APP}.api.{name}")


def is_direct_debit(mode_of_payment: str | None) -> bool:
	"""Whether the mode of payment is collected by SEPA direct debit."""
	return bool(mode_of_payment) and installed() and bool(function("is_sepa_direct_debit")(mode_of_payment))


def creditor_identifier(company: str | None) -> str:
	"""The SEPA creditor identifier of the company, or an empty text."""
	if not company or not installed():
		return ""
	return frappe.get_cached_value("Company", company, CREDITOR_FIELD) or ""


def mandate(name: str | None) -> frappe._dict | None:
	"""The SEPA mandate an invoice names, with the IBAN of its account. A submitted invoice prints its mandate as it
	reads now, also once disabled, as it prints the other master data it links to."""
	if not name or not installed():
		return None
	found = frappe.db.get_value(MANDATE, name, ["mandate_reference", "scheme", "bank_account"], as_dict=True)
	if not found:
		return None
	found.iban = (
		found.bank_account and frappe.db.get_value("Bank Account", found.bank_account, "iban")
	) or ""
	return found


def reference_rate_title(series: str | None, language: str | None) -> str:
	"""The title a letter prints for a reference rate in its language, as Forderungsbote gives it; the name of the
	series where it cannot, or where the user may not read the series."""
	if not series or not installed():
		return series or ""
	try:
		return function("reference_rate_title")(series, language) or series
	except frappe.PermissionError:
		return series


def consumer(customer: str | None) -> bool:
	"""Whether the customer is a consumer: the mark Consumer of Forderungsbote, which every rule of dunning reads, where
	it is installed; else a customer of type Individual."""
	if not customer:
		return False
	if installed():
		return bool(frappe.get_cached_value("Customer", customer, CONSUMER_FIELD))
	return frappe.get_cached_value("Customer", customer, "customer_type") == "Individual"
