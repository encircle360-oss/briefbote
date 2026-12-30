from unittest import TestCase

from briefbote.dunning import letter
from briefbote.dunning.letter import Facts

TYPE = "1. Mahnung - BSP"
CLAIMING = Facts(receivables=True, dunning_type=TYPE, level=True, bank=True, text=True)


class FindingsTest(TestCase):
	def test_a_dunning_of_a_level_with_text_and_account_claims_what_it_carries(self):
		self.assertEqual(letter.findings(CLAIMING), [])

	def test_without_forderungsbote_the_letter_claims_nothing_and_asks_for_nothing_else(self):
		facts = Facts(receivables=False, dunning_type=TYPE, level=False, bank=False, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NO_RECEIVABLES, ())])

	def test_a_dunning_type_that_is_no_level_is_named(self):
		facts = Facts(receivables=True, dunning_type="Mahnart - BSP", level=False, bank=False, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NOT_A_LEVEL, ("Mahnart - BSP",))])

	def test_the_reason_forderungsbote_gives_for_interest_it_cannot_compute_is_printed(self):
		facts = Facts(
			receivables=True,
			dunning_type=TYPE,
			level=True,
			bank=False,
			text=True,
			interest_problem="No rate is known for 01.07.2027.",
		)
		self.assertEqual(
			letter.findings(facts),
			[(letter.INTEREST_UNKNOWN, ("No rate is known for 01.07.2027.",)), (letter.NO_BANK, ())],
		)

	def test_a_letter_that_could_claim_needs_its_text(self):
		facts = Facts(receivables=True, dunning_type=TYPE, level=True, bank=True, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NO_TEXT, (TYPE,))])

	def test_a_letter_that_cannot_say_where_to_pay_is_not_asked_for_its_text(self):
		facts = Facts(receivables=True, dunning_type=TYPE, level=True, bank=False, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NO_BANK, ())])

	def test_the_charges_of_a_dunning_are_not_checked_here(self):
		"""Forderungsbote refuses a fee towards a consumer or before default and interest beyond the law."""
		for name in ("assess", "Charges", "level", "deadline", "DEFAULTS", "REMINDER_CHARGES"):
			with self.subTest(name=name):
				self.assertFalse(hasattr(letter, name))

	def test_every_finding_is_listed_for_the_translations(self):
		self.assertEqual(
			letter.FINDINGS,
			(
				letter.NO_RECEIVABLES,
				letter.NOT_A_LEVEL,
				letter.INTEREST_UNKNOWN,
				letter.NO_TEXT,
				letter.NO_BANK,
			),
		)
