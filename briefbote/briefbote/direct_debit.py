"""The SEPA direct debit in the e-invoice of a Sales Invoice.

eu_einvoice calls the method after_einvoice_generation of a Sales Invoice with the document of drafthorse it has built,
before it writes the XML (get_einvoice in eu_einvoice/european_e_invoice/einvoice.py); Briefbote hooks into it in
hooks.py. Without eu_einvoice nothing calls the hook, and Briefbote imports neither eu_einvoice nor drafthorse: the
debit is written by the fields of the document it is handed (briefbote/invoice/sepa.py).
"""

from frappe.utils import flt

from briefbote.briefbote.printing import sepa_mandate, settings
from briefbote.invoice import sepa


def write_einvoice_debit(doc, method: str, einvoice) -> None:
	"""Write the debit into the e-invoice of an invoice the company collects as a whole by SEPA direct debit, with
	its creditor identifier and the mandate of the customer; leave every other e-invoice as eu_einvoice wrote it."""
	config = settings(doc.company)
	mandate = sepa_mandate(doc.company, doc.customer)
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
