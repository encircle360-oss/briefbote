from types import SimpleNamespace
from unittest import TestCase

from briefbote.invoice import sepa

# The example identifier of the Deutsche Bundesbank, with check digits that are correct.
EXAMPLE = "DE98ZZZ09999999999"
CUSTOMER_IBAN = "DE89370400440532013000"


class CreditorIdentifierTest(TestCase):
	def test_the_example_of_the_bundesbank_is_valid(self):
		self.assertTrue(sepa.creditor_identifier_valid(EXAMPLE))

	def test_spaces_and_lower_case_are_written_as_the_identifier_is_printed(self):
		self.assertEqual(sepa.normalized_creditor_identifier(" de98 zzz0 9999 9999 99 "), EXAMPLE)
		self.assertTrue(sepa.creditor_identifier_valid("de98 ZZZ 09999999999"))

	def test_wrong_check_digits_are_invalid(self):
		self.assertFalse(sepa.creditor_identifier_valid("DE97ZZZ09999999999"))
		self.assertFalse(sepa.creditor_identifier_valid("DE98ZZZ09999999998"))

	def test_the_creditor_business_code_does_not_count_for_the_check_digits(self):
		self.assertTrue(sepa.creditor_identifier_valid("DE98ABC09999999999"))

	def test_a_german_identifier_has_eighteen_characters(self):
		"""DE + check digits + business code + an eleven-character national identifier."""
		self.assertFalse(sepa.creditor_identifier_valid("DE98ZZZ0999999999"))
		self.assertFalse(sepa.creditor_identifier_valid("DE98ZZZ099999999999"))

	def test_an_identifier_of_another_country_is_checked_by_the_same_rule(self):
		"""Check digits computed over the national part and the country code of an invented identifier."""
		national = "0000000000000001"
		digits = 98 - int("".join(str(int(char, 36)) for char in national + "AT00")) % 97
		self.assertTrue(sepa.creditor_identifier_valid(f"AT{digits:02d}ZZZ{national}"))
		self.assertFalse(sepa.creditor_identifier_valid(f"AT{(digits + 1) % 100:02d}ZZZ{national}"))

	def test_a_malformed_identifier_is_invalid(self):
		for value in (
			"",
			"DE",
			"DE98ZZZ",
			"1E98ZZZ09999999999",
			"DEXXZZZ09999999999",
			"DE98ZZZ0999999999!",
			"DE98ZZZ" + "9" * 29,
		):
			with self.subTest(value=value):
				self.assertFalse(sepa.creditor_identifier_valid(value))


class MandateReferenceTest(TestCase):
	def test_letters_digits_and_the_characters_of_the_sepa_set_are_a_reference(self):
		for value in ("MDT-2026-0001", "A", "kunde 4711/2026", "(1)+2.3,4'5?6:7", "X" * 35):
			with self.subTest(value=value):
				self.assertTrue(sepa.mandate_reference_valid(value))

	def test_a_reference_has_at_most_35_characters(self):
		self.assertFalse(sepa.mandate_reference_valid("X" * 36))

	def test_a_reference_is_not_empty(self):
		self.assertFalse(sepa.mandate_reference_valid(""))
		self.assertFalse(sepa.mandate_reference_valid("   "))

	def test_characters_outside_the_sepa_set_are_no_reference(self):
		for value in ("MDT_1", "Müller-1", "MDT#1", "MDT&1", "MDT@1"):
			with self.subTest(value=value):
				self.assertFalse(sepa.mandate_reference_valid(value))

	def test_a_reference_neither_begins_nor_ends_with_a_slash_nor_holds_two_in_a_row(self):
		for value in ("/MDT1", "MDT1/", "MDT//1"):
			with self.subTest(value=value):
				self.assertFalse(sepa.mandate_reference_valid(value))

	def test_a_reference_neither_begins_nor_ends_with_a_space(self):
		self.assertFalse(sepa.mandate_reference_valid(" MDT1"))
		self.assertFalse(sepa.mandate_reference_valid("MDT1 "))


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
	def test_each_scheme_has_the_code_of_a_collection_file(self):
		self.assertEqual(sepa.SCHEMES, {sepa.CORE: "CORE", sepa.B2B: "B2B"})


class EInvoiceDebitTest(TestCase):
	def debit(self, modes=("Lastschrift",), **changes):
		values = {
			"modes": modes,
			"direct_debit": "Lastschrift",
			"creditor_identifier": EXAMPLE,
			"mandate_reference": "MDT-1",
			"iban": CUSTOMER_IBAN,
		} | changes
		return sepa.einvoice_debit(**values)

	def test_an_invoice_debited_as_a_whole_with_identifier_and_mandate_is_a_debit(self):
		self.assertEqual(self.debit(), sepa.EInvoiceDebit("MDT-1", EXAMPLE, CUSTOMER_IBAN))
		self.assertEqual(
			self.debit(("Lastschrift", "Lastschrift")), sepa.EInvoiceDebit("MDT-1", EXAMPLE, CUSTOMER_IBAN)
		)

	def test_the_debited_account_is_written_without_spaces_and_in_capitals(self):
		self.assertEqual(self.debit(iban="de89 3704 0044 0532 0130 00").iban, CUSTOMER_IBAN)

	def test_a_mandate_without_an_account_is_a_debit_without_one(self):
		self.assertEqual(self.debit(iban=None), sepa.EInvoiceDebit("MDT-1", EXAMPLE, ""))

	def test_a_mixed_schedule_stays_as_the_e_invoice_was_written(self):
		self.assertIsNone(self.debit(("Lastschrift", "Überweisung")))
		self.assertIsNone(self.debit(("Lastschrift", None)))

	def test_without_schedule_setting_identifier_or_mandate_nothing_is_written(self):
		self.assertIsNone(self.debit(()))
		self.assertIsNone(self.debit(direct_debit=None))
		self.assertIsNone(self.debit(creditor_identifier=""))
		self.assertIsNone(self.debit(creditor_identifier="DE97ZZZ09999999999"))
		self.assertIsNone(self.debit(mandate_reference=None))


class Children:
	"""A list of elements as the drafthorse model holds one: children, add and a new empty element."""

	def __init__(self, make):
		self.children = []
		self.make = make

	def add(self, item):
		self.children.append(item)

	def empty_element(self):
		return self.make()


def means(iban: str = "", bic: str = "") -> SimpleNamespace:
	return SimpleNamespace(
		type_code="58",
		payer_account=SimpleNamespace(iban=""),
		payee_account=SimpleNamespace(
			iban=iban, account_name="Beispiel GmbH" if iban else "", proprietary_id=""
		),
		payee_institution=SimpleNamespace(bic=bic),
	)


def terms() -> SimpleNamespace:
	return SimpleNamespace(debit_mandate_id="")


def einvoice(payment_means: list, payment_terms: list) -> SimpleNamespace:
	settlement = SimpleNamespace(
		creditor_reference_id="", payment_means=Children(means), terms=Children(terms)
	)
	for item in payment_means:
		settlement.payment_means.add(item)
	for item in payment_terms:
		settlement.terms.add(item)
	return SimpleNamespace(trade=SimpleNamespace(settlement=settlement))


class WriteDebitTest(TestCase):
	def test_the_debit_replaces_the_transfer_with_code_59_mandate_identifier_and_debited_account(self):
		document = einvoice([means("DE02120300000000202051", "BSPLDEB1XXX")], [terms(), terms()])
		sepa.write_debit(document, sepa.EInvoiceDebit("MDT-1", EXAMPLE, CUSTOMER_IBAN))
		settlement = document.trade.settlement
		self.assertEqual(settlement.creditor_reference_id, EXAMPLE)
		(written,) = settlement.payment_means.children
		self.assertEqual(written.type_code, sepa.DIRECT_DEBIT_CODE)
		self.assertEqual(written.payer_account.iban, CUSTOMER_IBAN)
		self.assertEqual(
			(
				written.payee_account.iban,
				written.payee_account.account_name,
				written.payee_account.proprietary_id,
			),
			("", "", ""),
		)
		self.assertEqual(written.payee_institution.bic, "")
		self.assertEqual([term.debit_mandate_id for term in settlement.terms.children], ["MDT-1", "MDT-1"])

	def test_without_an_account_the_debited_account_stays_empty(self):
		document = einvoice([means()], [terms()])
		sepa.write_debit(document, sepa.EInvoiceDebit("MDT-1", EXAMPLE, ""))
		self.assertEqual(document.trade.settlement.payment_means.children[0].payer_account.iban, "")

	def test_a_document_without_payment_means_or_terms_gets_one_of_each(self):
		document = einvoice([], [])
		sepa.write_debit(document, sepa.EInvoiceDebit("MDT-1", EXAMPLE, CUSTOMER_IBAN))
		settlement = document.trade.settlement
		self.assertEqual([item.type_code for item in settlement.payment_means.children], ["59"])
		self.assertEqual([item.debit_mandate_id for item in settlement.terms.children], ["MDT-1"])


class DefaultMandateTest(TestCase):
	"""Which enabled mandate of its company and customer an invoice gets when it names none."""

	def test_the_only_mandate_is_the_default(self):
		self.assertEqual(sepa.default_mandate([("MDT-00001", False)]), "MDT-00001")

	def test_of_several_mandates_the_one_marked_as_default(self):
		self.assertEqual(
			sepa.default_mandate([("MDT-00001", False), ("MDT-00002", True), ("MDT-00003", False)]),
			"MDT-00002",
		)

	def test_of_several_mandates_without_a_default_none(self):
		self.assertIsNone(sepa.default_mandate([("MDT-00001", False), ("MDT-00002", False)]))

	def test_without_a_mandate_none(self):
		self.assertIsNone(sepa.default_mandate([]))
