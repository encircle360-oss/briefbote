"""What the printouts read of Forderungsbote, the app of the family that owns the claim after the invoice: whether a
mode of payment is collected by SEPA direct debit, the creditor identifier of a company and the SEPA mandate an
invoice names.

Forderungsbote is never imported: it is looked up at call time where it is installed, through the functions and data
its page Interfaces (docs/en/interfaces.md of Forderungsbote) lists. The declaration of direct debit comes from its
function, which needs no right. The creditor identifier and the mandate are read from its documented field and
DocType by name, as a printout reads customer, address and bank account, so that the same invoice prints the same for
everyone who prints it, a customer in the portal included. Without Forderungsbote no mode of payment is collected by
direct debit, no company has a creditor identifier and no invoice names a mandate.
"""

import frappe

APP = "forderungsbote"
MANDATE = "SEPA Mandate"
CREDITOR_FIELD = "sepa_creditor_identifier"


def installed() -> bool:
	return APP in frappe.get_installed_apps()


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
