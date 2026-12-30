"""What an invoice prints of a SEPA direct debit beyond its sentences: the schemes of a mandate by the names
Forderungsbote stores them under, and the IBAN of the debited account, masked. Mandates, creditor identifiers and
which mode of payment is collected by direct debit are Forderungsbote's (briefbote/briefbote/receivables.py).
"""

import re

# The schemes of a mandate as the DocType SEPA Mandate of Forderungsbote stores them.
CORE = "SEPA Core Direct Debit"
B2B = "SEPA B2B Direct Debit"
# What an invoice leaves of an IBAN at each end.
SHOWN = 4


def _compact(value: str | None) -> str:
	return re.sub(r"\s+", "", value or "").upper()


def masked_iban(iban: str | None) -> str:
	"""The IBAN of the debited account as the invoice prints it: the first and the last four characters, the rest
	as X, in groups of four. A value too short to keep anything hidden is hidden entirely."""
	compact = _compact(iban)
	if len(compact) <= 2 * SHOWN:
		masked = "X" * len(compact)
	else:
		masked = compact[:SHOWN] + "X" * (len(compact) - 2 * SHOWN) + compact[-SHOWN:]
	return " ".join(masked[index : index + 4] for index in range(0, len(masked), 4))
