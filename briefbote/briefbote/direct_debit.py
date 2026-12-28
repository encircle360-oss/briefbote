"""The SEPA mandate of a Sales Invoice and the SEPA direct debit in its e-invoice.

eu_einvoice calls the method after_einvoice_generation of a Sales Invoice with the document of drafthorse it has built,
before it writes the XML (get_einvoice in eu_einvoice/european_e_invoice/einvoice.py); Briefbote hooks into it in
hooks.py. Without eu_einvoice nothing calls the hook, and Briefbote imports neither eu_einvoice nor drafthorse: the
debit is written by the fields of the document it is handed (briefbote/invoice/sepa.py).
"""

import frappe
from frappe import _
from frappe.utils import flt

from briefbote.briefbote.printing import MANDATE, sepa_mandate, settings
from briefbote.invoice import payment_notice, sepa

# Saving a draft and submitting it; cancelling or amending the fields allowed on submit leaves the mandate alone.
CHOOSING = ("save", "submit")


def set_mandate(doc, method: str) -> None:
	"""On saving: a draft whose payment schedule has a row collected by SEPA direct debit and that names no mandate
	gets the only enabled mandate of its company and customer, or the default of several (briefbote/invoice/sepa.py);
	a mandate the invoice names must be enabled and belong to its company and customer."""
	if getattr(doc, "_action", "save") not in CHOOSING:
		return
	if not doc.get("sepa_mandate") and _debits(doc):
		enabled = frappe.get_all(
			MANDATE,
			filters={"company": doc.company, "customer": doc.customer, "disabled": 0},
			fields=["name", "is_default"],
			order_by="name",
		)
		doc.sepa_mandate = sepa.default_mandate([(row.name, bool(row.is_default)) for row in enabled])
	if doc.get("sepa_mandate"):
		_check(doc)


def _debits(doc) -> bool:
	direct_debit = settings(doc.company).get("direct_debit_mode_of_payment")
	return any(
		payment_notice.is_debited(row.get("mode_of_payment"), direct_debit)
		for row in doc.get("payment_schedule") or ()
		if flt(row.payment_amount)
	)


def _check(doc) -> None:
	mandate = frappe.db.get_value(
		MANDATE, doc.sepa_mandate, ["company", "customer", "disabled"], as_dict=True
	)
	if not mandate or mandate.company != doc.company or mandate.customer != doc.customer:
		frappe.throw(
			_("The SEPA mandate {0} is no mandate of {1} for {2}.").format(
				doc.sepa_mandate, doc.customer, doc.company
			)
		)
	if mandate.disabled:
		frappe.throw(_("The SEPA mandate {0} is disabled.").format(doc.sepa_mandate))


def write_einvoice_debit(doc, method: str, einvoice) -> None:
	"""Write the debit into the e-invoice of an invoice the company collects as a whole by SEPA direct debit, with
	its creditor identifier and the mandate the invoice names; leave every other e-invoice as eu_einvoice wrote it."""
	config = settings(doc.company)
	mandate = sepa_mandate(doc.get("sepa_mandate"))
	debit = sepa.einvoice_debit(
		modes=[
			row.get("mode_of_payment") for row in doc.get("payment_schedule") or () if flt(row.payment_amount)
		],
		direct_debit=config.get("direct_debit_mode_of_payment"),
		creditor_identifier=config.get("creditor_identifier"),
		mandate_reference=mandate.mandate_reference if mandate else None,
		iban=mandate.iban if mandate else None,
	)
	if debit:
		sepa.write_debit(einvoice, debit)
