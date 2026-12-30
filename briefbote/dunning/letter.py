"""What keeps a dunning letter from its claim, and which charges it prints.

The claim is Forderungsbote's: it makes the Dunning of a level, computes and stores its interest by period, its flat
sum and its payment deadline, renders the letter text of the level and refuses charges the law does not allow
(docs/en/dunning.md of Forderungsbote). The letter prints what the Dunning carries. A reminder without interest and
fee needs no rule: it prints its text, the open invoices and the request to pay, also without Forderungsbote or for a
Dunning Type that is no level. The letter claims nothing where it carries interest or a fee that no rule of
Forderungsbote computed, where Forderungsbote reports that the interest cannot be computed, where the Dunning carries
no letter text, or where the company names no account to pay to; a finding says why. docs/mahnung.md describes the
letter.
"""

from dataclasses import dataclass
from decimal import Decimal

NO_RECEIVABLES = "This Dunning carries interest or a fee, but Forderungsbote, which computes them by the level of a Dunning, is not installed, so no rule of default computed them."
NOT_A_LEVEL = "This Dunning carries interest or a fee, but its Dunning Type {0} is no level of Forderungsbote, so no rule of default computed them; choose a Dunning Type with a level or take the charges off."
INTEREST_UNKNOWN = "Forderungsbote cannot compute the interest of this Dunning: {0}"
NO_TEXT = "The Dunning carries no letter text; give its Dunning Type {0} a Dunning Letter Text in the language of the Dunning."
NO_BANK = "No bank account is chosen in the Business Document Settings, so the request to transfer cannot say where to pay."
FINDINGS = (NO_RECEIVABLES, NOT_A_LEVEL, INTEREST_UNKNOWN, NO_TEXT, NO_BANK)
# The column of the invoice numbers in millimetres: its usual width, the most it takes from the column of the amounts,
# and the space after a number.
INVOICE_COLUMN = Decimal(29)
INVOICE_COLUMN_MOST = Decimal(45)
INVOICE_GAP = Decimal(2)

# A text with the values it is filled with.
type Finding = tuple[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class Facts:
	"""What the Dunning and its company hold for the letter."""

	receivables: bool
	dunning_type: str
	level: bool
	bank: bool
	text: bool
	interest_problem: str = ""
	# Whether the Dunning carries interest or a fee.
	charges: bool = False


def findings(facts: Facts) -> list[Finding]:
	"""The findings that stand instead of a claim. Charges no rule computed stand alone; the text is asked for only of
	a letter that could claim."""
	if facts.charges and not facts.receivables:
		return [(NO_RECEIVABLES, ())]
	if facts.charges and not facts.level:
		return [(NOT_A_LEVEL, (facts.dunning_type,))]
	found: list[Finding] = []
	if facts.receivables and facts.level and facts.interest_problem:
		found.append((INTEREST_UNKNOWN, (facts.interest_problem,)))
	if not facts.bank:
		found.append((NO_BANK, ()))
	if not found and not facts.text:
		found.append((NO_TEXT, (facts.dunning_type,)))
	return found


def invoice_column(widths: list[Decimal]) -> Decimal:
	"""The width of the column of the invoice numbers for numbers of the widths: as wide as the widest needs, at least
	the usual width and at most INVOICE_COLUMN_MOST, so that a number breaks only where it is longer than that."""
	needed = max(widths, default=Decimal(0)) + INVOICE_GAP
	return min(max(needed, INVOICE_COLUMN), INVOICE_COLUMN_MOST)
