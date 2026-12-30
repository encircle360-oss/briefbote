from decimal import Decimal
from unittest import TestCase

from briefbote.dunning import letter
from briefbote.dunning.letter import Facts

TYPE = "1. Mahnung - BSP"
CLAIMING = Facts(receivables=True, dunning_type=TYPE, level=True, bank=True, text=True)


class FindingsTest(TestCase):
	def test_a_dunning_of_a_level_with_text_and_account_claims_what_it_carries(self):
		self.assertEqual(letter.findings(CLAIMING), [])

	def test_without_forderungsbote_charges_no_rule_computed_stand_alone(self):
		facts = Facts(receivables=False, dunning_type=TYPE, level=False, bank=False, text=False, charges=True)
		self.assertEqual(letter.findings(facts), [(letter.NO_RECEIVABLES, ())])

	def test_charges_of_a_dunning_type_that_is_no_level_name_it(self):
		facts = Facts(
			receivables=True, dunning_type="Mahnart - BSP", level=False, bank=False, text=False, charges=True
		)
		self.assertEqual(letter.findings(facts), [(letter.NOT_A_LEVEL, ("Mahnart - BSP",))])

	def test_a_reminder_without_charges_needs_no_rule(self):
		"""Without Forderungsbote or for a Dunning Type without level it asks for payment as ever."""
		for receivables, level in ((False, False), (True, False)):
			with self.subTest(receivables=receivables, level=level):
				facts = Facts(
					receivables=receivables, dunning_type="Mahnart - BSP", level=level, bank=True, text=True
				)
				self.assertEqual(letter.findings(facts), [])

	def test_a_reminder_without_charges_still_needs_its_text_and_an_account(self):
		"""It asks for payment, and a request to pay needs the account to pay to."""
		facts = Facts(receivables=False, dunning_type="Mahnart - BSP", level=False, bank=True, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NO_TEXT, ("Mahnart - BSP",))])
		facts = Facts(receivables=False, dunning_type="Mahnart - BSP", level=False, bank=False, text=True)
		self.assertEqual(letter.findings(facts), [(letter.NO_BANK, ())])

	def test_a_problem_of_interest_counts_only_for_a_level_of_an_installed_forderungsbote(self):
		facts = Facts(
			receivables=False, dunning_type=TYPE, level=False, bank=True, text=True, interest_problem="x"
		)
		self.assertEqual(letter.findings(facts), [])

	def test_the_reason_forderungsbote_gives_for_interest_it_cannot_compute_is_printed(self):
		facts = Facts(
			receivables=True,
			dunning_type=TYPE,
			level=True,
			bank=False,
			text=True,
			interest_problem="No rate is known for 01.07.2027.",
			charges=True,
		)
		self.assertEqual(
			letter.findings(facts),
			[(letter.INTEREST_UNKNOWN, ("No rate is known for 01.07.2027.",)), (letter.NO_BANK, ())],
		)

	def test_a_letter_that_could_claim_needs_its_text(self):
		facts = Facts(receivables=True, dunning_type=TYPE, level=True, bank=True, text=False)
		self.assertEqual(letter.findings(facts), [(letter.NO_TEXT, (TYPE,))])

	def test_a_letter_that_cannot_say_where_to_pay_is_not_asked_for_its_text(self):
		facts = Facts(receivables=True, dunning_type=TYPE, level=True, bank=False, text=False, charges=True)
		self.assertEqual(letter.findings(facts), [(letter.NO_BANK, ())])

	def test_the_finding_names_the_settings_by_their_name_in_the_language_of_the_letter(self):
		self.assertIn("Business Document Settings", letter.NO_BANK)
		self.assertNotIn("Einstellungen", letter.NO_BANK)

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


class InvoiceColumnTest(TestCase):
	def test_short_numbers_keep_the_usual_width(self):
		self.assertEqual(letter.invoice_column([Decimal(20)]), letter.INVOICE_COLUMN)
		self.assertEqual(letter.invoice_column([]), letter.INVOICE_COLUMN)

	def test_a_long_number_gets_the_room_it_needs(self):
		self.assertEqual(letter.invoice_column([Decimal(20), Decimal(36)]), Decimal(38))

	def test_the_column_takes_at_most_its_limit_from_the_amounts(self):
		self.assertEqual(letter.invoice_column([Decimal(60)]), letter.INVOICE_COLUMN_MOST)
