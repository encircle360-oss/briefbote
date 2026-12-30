from unittest import TestCase

from briefbote.invoice import sepa

CUSTOMER_IBAN = "DE89370400440532013000"


class MaskedIbanTest(TestCase):
	def test_the_first_and_the_last_four_characters_stay_in_groups_of_four(self):
		self.assertEqual(sepa.masked_iban(CUSTOMER_IBAN), "DE89 XXXX XXXX XXXX XX30 00")

	def test_spaces_and_lower_case_of_the_entry_do_not_matter(self):
		self.assertEqual(sepa.masked_iban("de89 3704 0044 0532 0130 00"), "DE89 XXXX XXXX XXXX XX30 00")

	def test_a_short_iban_is_masked_the_same_way(self):
		self.assertEqual(sepa.masked_iban("NO9386011117947"), "NO93 XXXX XXX7 947")

	def test_no_iban_is_no_text(self):
		self.assertEqual(sepa.masked_iban(""), "")
		self.assertEqual(sepa.masked_iban(None), "")

	def test_a_value_too_short_to_hide_anything_is_hidden_entirely(self):
		self.assertEqual(sepa.masked_iban("DE891234"), "XXXX XXXX")


class SchemeTest(TestCase):
	def test_the_schemes_are_named_as_the_sepa_mandate_of_forderungsbote_stores_them(self):
		self.assertEqual((sepa.CORE, sepa.B2B), ("SEPA Core Direct Debit", "SEPA B2B Direct Debit"))

	def test_mandates_creditor_identifiers_and_the_e_invoice_are_not_kept_here(self):
		"""Forderungsbote checks identifiers and references, chooses the mandate and writes the e-invoice."""
		for name in (
			"creditor_identifier_valid",
			"mandate_reference_valid",
			"default_mandate",
			"einvoice_debit",
			"write_debit",
		):
			with self.subTest(name=name):
				self.assertFalse(hasattr(sepa, name))
