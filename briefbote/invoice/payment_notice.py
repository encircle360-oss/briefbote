"""The payment notice of an invoice that asks to be paid: the request to transfer to the account in the footer and,
for the instalments the company collects by SEPA direct debit, the announcement of the debit instead.

ERPNext 16 gives each row of the payment schedule the mode of payment of its payment term (get_payment_term_details in
erpnext/controllers/accounts_controller.py); the Einstellungen Geschäftspost name the mode of payment that means SEPA
direct debit. The announcement states the amount and the earliest day of each debit, as the pre-notification of the
SEPA Core Direct Debit Scheme Rulebook of the European Payments Council asks of the creditor before a collection;
creditor identifier and mandate reference are not printed. docs/rechnung.md describes the notice.
"""

from collections.abc import Sequence
from dataclasses import dataclass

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
	"on {1} at the earliest. Please do not transfer the amount."
)
DEBIT_PART = (
	"We will collect {0} from your account by SEPA direct debit on {1} at the earliest. "
	"Please do not transfer this amount."
)
DEBIT_INSTALMENTS = (
	"We will collect the invoice amount from your account by SEPA direct debit in instalments:"
)
DEBIT_FOLLOWING = "We will collect the following instalments from your account by SEPA direct debit:"
DEBIT_INSTALMENT = "{0} on {1} at the earliest"
NO_TRANSFER = "Please do not transfer the amount."
NO_TRANSFER_INSTALMENTS = "Please do not transfer these instalments."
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
)


@dataclass(frozen=True, slots=True)
class Instalment:
	"""An instalment of the payment schedule with its amount and day as the document prints them."""

	amount: str
	due: str
	debited: bool = False


def is_debited(mode_of_payment: str | None, direct_debit: str | None) -> bool:
	"""Whether an instalment is collected by SEPA direct debit: its mode of payment is that of the settings."""
	return bool(direct_debit) and mode_of_payment == direct_debit


def asks_transfer(instalments: Sequence[Instalment]) -> bool:
	return any(not instalment.debited for instalment in instalments)


def lines(instalments: Sequence[Instalment], account: bool) -> list[tuple[str, tuple[str, ...]]]:
	"""The lines of the notice: first the request to transfer what is not debited, only with an account to pay to;
	then the announcement of what is debited, which needs no account of the company."""
	transfers = [instalment for instalment in instalments if not instalment.debited] if account else []
	debits = [instalment for instalment in instalments if instalment.debited]
	whole = len(debits) == len(instalments)
	found: list[tuple[str, tuple[str, ...]]] = []
	if len(transfers) == 1:
		found.append((TRANSFER, (transfers[0].amount, transfers[0].due)))
	elif transfers:
		found.append((TRANSFER_FOLLOWING if debits else TRANSFER_INSTALMENTS, ()))
		found += [(INSTALMENT, (instalment.amount, instalment.due)) for instalment in transfers]
	if len(debits) == 1:
		found.append((DEBIT if whole else DEBIT_PART, (debits[0].amount, debits[0].due)))
	elif debits:
		found.append((DEBIT_INSTALMENTS if whole else DEBIT_FOLLOWING, ()))
		found += [(DEBIT_INSTALMENT, (instalment.amount, instalment.due)) for instalment in debits]
		found.append((NO_TRANSFER if whole else NO_TRANSFER_INSTALMENTS, ()))
	return found
