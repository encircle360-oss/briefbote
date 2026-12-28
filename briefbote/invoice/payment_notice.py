"""The payment notice of an invoice that asks to be paid: the request to transfer to the account in the footer and,
for the instalments the company collects by SEPA direct debit, the announcement of the debit instead.

ERPNext 16 gives each row of the payment schedule the mode of payment of its payment term (get_payment_term_details in
erpnext/controllers/accounts_controller.py); the Einstellungen Geschäftspost name the mode of payment that means SEPA
direct debit. The announcement is the pre-notification of the SEPA Core Direct Debit Scheme Rulebook (EPC016-06,
version 2025, PT-04.02): it states the amount and the due date of each collection. Where the company has a creditor
identifier and the customer a mandate, it also names the scheme of the mandate, its reference, the creditor
identifier and, masked, the debited account, as is customary. Every text stands here, in English, and in German in
briefbote/translations/de.csv. docs/rechnung.md describes the notice.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from briefbote.invoice import sepa

TRANSFER = "Please transfer {0} by {1} to the account below, stating the invoice number."
TRANSFER_INSTALMENTS = (
	"Please transfer the amount in instalments to the account below, stating the invoice number:"
)
TRANSFER_FOLLOWING = (
	"Please transfer the following instalments to the account below, stating the invoice number:"
)
INSTALMENT = "{0} by {1}"
DEBIT = (
	"We will collect the invoice amount of {0} from your account by SEPA direct debit "
	"on the due date {1}. Please do not transfer the amount."
)
DEBIT_PART = (
	"We will collect {0} from your account by SEPA direct debit on the due date {1}. "
	"Please do not transfer this amount."
)
DEBIT_INSTALMENTS = (
	"We will collect the invoice amount from your account by SEPA direct debit in instalments:"
)
DEBIT_FOLLOWING = "We will collect the following instalments from your account by SEPA direct debit:"
DEBIT_INSTALMENT = "{0} on the due date {1}"
NO_TRANSFER = "Please do not transfer the amount."
NO_TRANSFER_INSTALMENTS = "Please do not transfer these instalments."
# Under a mandate: {0} amount, {1} scheme, {2} mandate reference, {3} creditor identifier, {4} account, {5} due date.
MANDATE_DEBIT = (
	"We will collect the amount of {0} by {1} under mandate {2}, creditor identifier {3}, from {4} "
	"on the due date {5}. Please do not transfer the amount."
)
MANDATE_DEBIT_PART = (
	"We will collect the amount of {0} by {1} under mandate {2}, creditor identifier {3}, from {4} "
	"on the due date {5}. Please do not transfer this amount."
)
MANDATE_DEBIT_INSTALMENTS = "We will collect the invoice amount in instalments by {0} under mandate {1}, creditor identifier {2}, from {3}:"
MANDATE_DEBIT_FOLLOWING = (
	"We will collect the following instalments by {0} under mandate {1}, creditor identifier {2}, from {3}:"
)
YOUR_ACCOUNT = "your account"
YOUR_ACCOUNT_IBAN = "your account IBAN {0}"
SCHEME_NAMES = {
	sepa.CORE: "SEPA core direct debit",
	sepa.B2B: "SEPA business-to-business direct debit",
}
TEXTS = (
	TRANSFER,
	TRANSFER_INSTALMENTS,
	TRANSFER_FOLLOWING,
	INSTALMENT,
	DEBIT,
	DEBIT_PART,
	DEBIT_INSTALMENTS,
	DEBIT_FOLLOWING,
	DEBIT_INSTALMENT,
	NO_TRANSFER,
	NO_TRANSFER_INSTALMENTS,
	MANDATE_DEBIT,
	MANDATE_DEBIT_PART,
	MANDATE_DEBIT_INSTALMENTS,
	MANDATE_DEBIT_FOLLOWING,
	YOUR_ACCOUNT,
	YOUR_ACCOUNT_IBAN,
	*SCHEME_NAMES.values(),
)


@dataclass(frozen=True, slots=True)
class Instalment:
	"""An instalment of the payment schedule with its amount and day as the document prints them."""

	amount: str
	due: str
	debited: bool = False


@dataclass(frozen=True, slots=True)
class Mandate:
	"""The mandate a debit is collected under, with the creditor identifier of the company and the IBAN of the
	debited account as the invoice prints it, masked; no IBAN where the mandate names no account."""

	reference: str
	creditor_identifier: str
	scheme: str
	iban: str = ""


# A text with the values it is filled with; a value may itself be a text to translate, such as the name of a scheme.
type Line = tuple[str, tuple]


def is_debited(mode_of_payment: str | None, direct_debit: str | None) -> bool:
	"""Whether an instalment is collected by SEPA direct debit: its mode of payment is that of the settings."""
	return bool(direct_debit) and mode_of_payment == direct_debit


def asks_transfer(instalments: Sequence[Instalment]) -> bool:
	return any(not instalment.debited for instalment in instalments)


def _under(mandate: Mandate) -> tuple:
	"""Scheme, reference, creditor identifier and account of the sentence that announces a debit under a mandate."""
	account = (YOUR_ACCOUNT_IBAN, (mandate.iban,)) if mandate.iban else (YOUR_ACCOUNT, ())
	return ((SCHEME_NAMES[mandate.scheme], ()), mandate.reference, mandate.creditor_identifier, account)


def lines(instalments: Sequence[Instalment], account: bool, mandate: Mandate | None = None) -> list[Line]:
	"""The lines of the notice: first the request to transfer what is not debited, only with an account to pay to;
	then the announcement of what is debited, which needs no account of the company, under the mandate where there is
	one."""
	transfers = [instalment for instalment in instalments if not instalment.debited] if account else []
	debits = [instalment for instalment in instalments if instalment.debited]
	whole = len(debits) == len(instalments)
	found: list[Line] = []
	if len(transfers) == 1:
		found.append((TRANSFER, (transfers[0].amount, transfers[0].due)))
	elif transfers:
		found.append((TRANSFER_FOLLOWING if debits else TRANSFER_INSTALMENTS, ()))
		found += [(INSTALMENT, (instalment.amount, instalment.due)) for instalment in transfers]
	if len(debits) == 1 and mandate:
		amount, due = debits[0].amount, debits[0].due
		found.append((MANDATE_DEBIT if whole else MANDATE_DEBIT_PART, (amount, *_under(mandate), due)))
	elif len(debits) == 1:
		found.append((DEBIT if whole else DEBIT_PART, (debits[0].amount, debits[0].due)))
	elif debits:
		if mandate:
			found.append((MANDATE_DEBIT_INSTALMENTS if whole else MANDATE_DEBIT_FOLLOWING, _under(mandate)))
		else:
			found.append((DEBIT_INSTALMENTS if whole else DEBIT_FOLLOWING, ()))
		found += [(DEBIT_INSTALMENT, (instalment.amount, instalment.due)) for instalment in debits]
		found.append((NO_TRANSFER if whole else NO_TRANSFER_INSTALMENTS, ()))
	return found


def render(found: Sequence[Line], translate: Callable[[str], str]) -> list[str]:
	"""Each line in the language of the document: its text and each text among its values translated, then filled
	in."""
	return [_text(line, translate) for line in found]


def _text(line: Line, translate: Callable[[str], str]) -> str:
	text, values = line
	return translate(text).format(
		*(_text(value, translate) if isinstance(value, tuple) else value for value in values)
	)
