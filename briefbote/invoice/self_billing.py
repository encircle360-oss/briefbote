"""The self-billing invoice, Gutschrift: the recipient of a supply settles it with the supplier by a document it issues
itself, as agreed beforehand (§ 14 Abs. 2 Satz 5 UStG). It is an invoice of the supplier: it carries the word
„Gutschrift“ (§ 14 Abs. 4 Satz 1 Nr. 10 UStG) and the Steuernummer or USt-IdNr. of the supplier (Nr. 2), the
supplier's tax as Umsatzsteuer, and the notices of the supplier's tax case. docs/gutschrift.md names the sources.

The tax case is the classification of the purchase tax template (briefbote/briefbote/tax_cases.py). Briefbote prints the
notices of a supplier in Germany; a supplier in another member state invoices by the rules of its own state (Art. 219a
of the VAT Directive), which Briefbote does not print yet.
"""

from briefbote.invoice import document
from briefbote.invoice.document import Kind

TITLES = {
	Kind.INVOICE: "Self-Billing Invoice",
	Kind.CORRECTION: "Correction of the Self-Billing Invoice",
	Kind.CANCELLATION: "Cancellation of the Self-Billing Invoice",
	Kind.CREDIT: "Correction of the Self-Billing Invoice",
}

# § 14 Abs. 2 Satz 5 UStG.
SELF_BILLING = "Settled by the recipient of the supply by self-billing (Section 14(2) sentence 5 UStG)."


def charges_tax(tax_case: document.TaxCase) -> bool:
	"""Whether the Gutschrift shows the supplier's German tax, by the classification of its purchase tax template."""
	return document.charges_tax(tax_case, small_business=False)


def notices(tax_case: document.TaxCase, exemption_reason: str = "") -> list[document.Text]:
	found: list[document.Text] = [(SELF_BILLING, ())]
	key = tax_case.notice_key
	if key is document.Notice.REVERSE_CHARGE:
		found.append((document.REVERSE_CHARGE, ()))
	elif key is document.Notice.SMALL_BUSINESS:
		found.append((document.SMALL_BUSINESS, ()))
	elif key is document.Notice.EXEMPT and exemption_reason:
		found.append((document.EXEMPT, (exemption_reason,)))
	return found


VAT_ID = "Your VAT ID"
TAX_NUMBER = "Your Tax Number"


def tax_id_label(number: str) -> str:
	"""Whether the number of the supplier is an USt-IdNr., which begins with the code of its country, or a
	Steuernummer."""
	compact = "".join(number.split()).upper()
	return VAT_ID if len(compact) > 2 and compact[:2].isalpha() else TAX_NUMBER
