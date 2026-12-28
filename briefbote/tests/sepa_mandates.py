"""SEPA mandates of the customer of the documents of the proof, for the tests of the site. Every name, account and
reference is invented: the creditor identifier is the example of the Deutsche Bundesbank, the IBAN an example IBAN of
German banking literature, both with valid check digits."""

import frappe

from briefbote.invoice import sepa
from briefbote.tests import print_documents as documents

CUSTOMER = "Kunde Muster AG"
CREDITOR_IDENTIFIER = "DE98ZZZ09999999999"
CUSTOMER_BANK = "Kundenbank Beispiel"
CUSTOMER_IBAN = "DE89370400440532013000"
MASKED_IBAN = "DE89 XXXX XXXX XXXX XX30 00"
REFERENCE = "MDT-2026-0001"
DOCTYPE = "SEPA Mandate"


def customer_bank_account(customer: str = CUSTOMER, iban: str = CUSTOMER_IBAN) -> str:
	"""The account of the customer at an invented bank, created on the first call."""
	if not frappe.db.exists("Bank", CUSTOMER_BANK):
		frappe.get_doc({"doctype": "Bank", "bank_name": CUSTOMER_BANK, "swift_number": "BSPKDEB1XXX"}).insert(
			ignore_permissions=True
		)
	name = frappe.db.get_value("Bank Account", {"party_type": "Customer", "party": customer, "iban": iban})
	if name:
		return name
	return (
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": f"Konto {customer}",
				"bank": CUSTOMER_BANK,
				"party_type": "Customer",
				"party": customer,
				"iban": iban,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def mandate(
	reference: str = REFERENCE,
	company: str = documents.COMPANY,
	customer: str = CUSTOMER,
	scheme: str = sepa.CORE,
	bank_account: str | None = None,
	disabled: int = 0,
	is_default: int = 0,
):
	"""A new mandate, not yet saved."""
	return frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"company": company,
			"customer": customer,
			"mandate_reference": reference,
			"scheme": scheme,
			"date_of_signature": "2026-11-02",
			"bank_account": bank_account,
			"disabled": disabled,
			"is_default": is_default,
		}
	)


def remove_mandates() -> None:
	for name in frappe.get_all(DOCTYPE, pluck="name"):
		frappe.delete_doc(DOCTYPE, name, ignore_permissions=True, force=True)
