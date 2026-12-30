"""What keeps a dunning letter from its claim, and which charges it prints.

The claim is Forderungsbote's: it makes the Dunning of a level, computes and stores its interest by period, its flat
sum and its payment deadline, renders the letter text of the level and refuses charges the law does not allow
(docs/en/dunning.md of Forderungsbote). The letter prints what the Dunning carries. It claims nothing where
Forderungsbote is not there, where the Dunning is of no level of Forderungsbote, where Forderungsbote reports that the
interest cannot be computed, where the Dunning carries no letter text, or where the company names no account to pay
to; a finding says why. docs/mahnung.md describes the letter.
"""

from dataclasses import dataclass

NO_RECEIVABLES = "Forderungsbote, which computes interest, fee and deadline of a Dunning by its level, is not installed, so this Dunning is computed by no rule of default."
NOT_A_LEVEL = "The Dunning Type {0} is no level of Forderungsbote, so interest, fee and deadline of this Dunning are computed by no rule of default; choose a Dunning Type with a level."
INTEREST_UNKNOWN = "Forderungsbote cannot compute the interest of this Dunning: {0}"
NO_TEXT = "The Dunning carries no letter text; give its Dunning Type {0} a Dunning Letter Text in the language of the Dunning."
NO_BANK = "No bank account is chosen in the Einstellungen Geschäftspost, so the request to transfer cannot say where to pay."
FINDINGS = (NO_RECEIVABLES, NOT_A_LEVEL, INTEREST_UNKNOWN, NO_TEXT, NO_BANK)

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


def findings(facts: Facts) -> list[Finding]:
	"""The findings that stand instead of a claim. Without Forderungsbote or a level nothing else is asked; the text
	is asked for only of a letter that could claim."""
	if not facts.receivables:
		return [(NO_RECEIVABLES, ())]
	if not facts.level:
		return [(NOT_A_LEVEL, (facts.dunning_type,))]
	found: list[Finding] = []
	if facts.interest_problem:
		found.append((INTEREST_UNKNOWN, (facts.interest_problem,)))
	if not facts.bank:
		found.append((NO_BANK, ()))
	if not found and not facts.text:
		found.append((NO_TEXT, (facts.dunning_type,)))
	return found
