from unittest import TestCase

from briefbote.invoice import payment_notice, sepa
from briefbote.invoice.payment_notice import Instalment, Mandate

WHOLE = Instalment("1.190,00 €", "15.12.2026")
FIRST = Instalment("595,00 €", "15.12.2026")
SECOND = Instalment("595,00 €", "15.01.2027")
THIRD = Instalment("400,00 €", "15.02.2027")
IDENTIFIER = "DE98ZZZ09999999999"
MANDATE = Mandate("MDT-2026-0001", IDENTIFIER, sepa.CORE, "DE89 XXXX XXXX XXXX XX30 00")
CORE = (payment_notice.SCHEME_NAMES[sepa.CORE], ())
ACCOUNT = (payment_notice.YOUR_ACCOUNT_IBAN, ("DE89 XXXX XXXX XXXX XX30 00",))


def debited(instalment: Instalment) -> Instalment:
	return Instalment(instalment.amount, instalment.due, debited=True)


class TransferTest(TestCase):
	def test_one_instalment_asks_for_a_transfer_of_the_amount_by_its_day(self):
		self.assertEqual(
			payment_notice.lines([WHOLE], account=True),
			[(payment_notice.TRANSFER, ("1.190,00 €", "15.12.2026"))],
		)

	def test_several_instalments_ask_for_a_transfer_of_each_by_its_day(self):
		self.assertEqual(
			payment_notice.lines([FIRST, SECOND], account=True),
			[
				(payment_notice.TRANSFER_INSTALMENTS, ()),
				(payment_notice.INSTALMENT, ("595,00 €", "15.12.2026")),
				(payment_notice.INSTALMENT, ("595,00 €", "15.01.2027")),
			],
		)

	def test_without_an_account_to_pay_to_nothing_asks_for_a_transfer(self):
		self.assertEqual(payment_notice.lines([WHOLE], account=False), [])
		self.assertEqual(payment_notice.lines([FIRST, SECOND], account=False), [])

	def test_nothing_to_pay_asks_for_nothing(self):
		self.assertEqual(payment_notice.lines([], account=True), [])

	def test_the_request_keeps_its_wording(self):
		self.assertEqual(
			payment_notice.TRANSFER,
			"Please transfer {0} by {1} to the account below, stating the invoice number.",
		)
		self.assertEqual(
			payment_notice.TRANSFER_INSTALMENTS,
			"Please transfer the amount in instalments to the account below, stating the invoice number:",
		)
		self.assertEqual(payment_notice.INSTALMENT, "{0} by {1}")


class DirectDebitTest(TestCase):
	def test_one_debited_instalment_announces_the_debit_of_the_invoice_amount_instead_of_a_transfer(self):
		self.assertEqual(
			payment_notice.lines([debited(WHOLE)], account=True),
			[(payment_notice.DEBIT, ("1.190,00 €", "15.12.2026"))],
		)

	def test_several_debited_instalments_announce_each_debit_and_ask_for_no_transfer(self):
		self.assertEqual(
			payment_notice.lines([debited(FIRST), debited(SECOND)], account=True),
			[
				(payment_notice.DEBIT_INSTALMENTS, ()),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.12.2026")),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.01.2027")),
				(payment_notice.NO_TRANSFER, ()),
			],
		)

	def test_the_debit_needs_no_account_of_the_company(self):
		self.assertEqual(
			payment_notice.lines([debited(WHOLE)], account=False),
			[(payment_notice.DEBIT, ("1.190,00 €", "15.12.2026"))],
		)

	def test_a_mixed_schedule_asks_to_transfer_only_what_is_not_debited_and_then_announces_the_debit(self):
		self.assertEqual(
			payment_notice.lines([FIRST, debited(SECOND)], account=True),
			[
				(payment_notice.TRANSFER, ("595,00 €", "15.12.2026")),
				(payment_notice.DEBIT_PART, ("595,00 €", "15.01.2027")),
			],
		)

	def test_a_mixed_schedule_lists_the_instalments_of_each_way_of_payment(self):
		self.assertEqual(
			payment_notice.lines([FIRST, debited(SECOND), THIRD, debited(THIRD)], account=True),
			[
				(payment_notice.TRANSFER_FOLLOWING, ()),
				(payment_notice.INSTALMENT, ("595,00 €", "15.12.2026")),
				(payment_notice.INSTALMENT, ("400,00 €", "15.02.2027")),
				(payment_notice.DEBIT_FOLLOWING, ()),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.01.2027")),
				(payment_notice.DEBIT_INSTALMENT, ("400,00 €", "15.02.2027")),
				(payment_notice.NO_TRANSFER_INSTALMENTS, ()),
			],
		)

	def test_a_mixed_schedule_without_an_account_announces_only_the_debit(self):
		self.assertEqual(
			payment_notice.lines([FIRST, debited(SECOND)], account=False),
			[(payment_notice.DEBIT_PART, ("595,00 €", "15.01.2027"))],
		)

	def test_only_an_instalment_that_is_not_debited_asks_for_a_transfer(self):
		self.assertTrue(payment_notice.asks_transfer([WHOLE]))
		self.assertTrue(payment_notice.asks_transfer([FIRST, debited(SECOND)]))
		self.assertFalse(payment_notice.asks_transfer([debited(FIRST), debited(SECOND)]))
		self.assertFalse(payment_notice.asks_transfer([]))

	def test_an_instalment_is_debited_where_its_mode_of_payment_is_the_one_of_the_settings(self):
		self.assertTrue(payment_notice.is_debited("SEPA-Lastschrift", "SEPA-Lastschrift"))
		self.assertFalse(payment_notice.is_debited("Überweisung", "SEPA-Lastschrift"))
		self.assertFalse(payment_notice.is_debited("", "SEPA-Lastschrift"))
		self.assertFalse(payment_notice.is_debited("", ""))
		self.assertFalse(payment_notice.is_debited(None, None))

	def test_the_debit_names_the_due_date_itself(self):
		"""SEPA Core Direct Debit Scheme Rulebook (EPC016-06), PT-04.02: the pre-notification states amount and due
		date of the collection."""
		self.assertEqual(
			payment_notice.DEBIT,
			"We will collect the invoice amount of {0} from your account by SEPA direct debit on the due date {1}. "
			"Please do not transfer the amount.",
		)
		self.assertEqual(payment_notice.DEBIT_INSTALMENT, "{0} on the due date {1}")
		self.assertEqual([text for text in payment_notice.TEXTS if "earliest" in text], [])

	def test_every_text_is_listed_for_the_translations(self):
		self.assertEqual(
			set(payment_notice.TEXTS),
			{
				payment_notice.TRANSFER,
				payment_notice.TRANSFER_INSTALMENTS,
				payment_notice.TRANSFER_FOLLOWING,
				payment_notice.INSTALMENT,
				payment_notice.DEBIT,
				payment_notice.DEBIT_PART,
				payment_notice.DEBIT_INSTALMENTS,
				payment_notice.DEBIT_FOLLOWING,
				payment_notice.DEBIT_INSTALMENT,
				payment_notice.NO_TRANSFER,
				payment_notice.NO_TRANSFER_INSTALMENTS,
				payment_notice.MANDATE_DEBIT,
				payment_notice.MANDATE_DEBIT_PART,
				payment_notice.MANDATE_DEBIT_INSTALMENTS,
				payment_notice.MANDATE_DEBIT_FOLLOWING,
				payment_notice.YOUR_ACCOUNT,
				payment_notice.YOUR_ACCOUNT_IBAN,
				*payment_notice.SCHEME_NAMES.values(),
			},
		)


class MandateTest(TestCase):
	def test_one_debited_instalment_names_scheme_mandate_identifier_account_and_due_date(self):
		self.assertEqual(
			payment_notice.lines([debited(WHOLE)], account=True, mandate=MANDATE),
			[
				(
					payment_notice.MANDATE_DEBIT,
					("1.190,00 €", CORE, "MDT-2026-0001", IDENTIFIER, ACCOUNT, "15.12.2026"),
				)
			],
		)

	def test_a_mandate_without_an_account_names_only_your_account(self):
		mandate = Mandate("MDT-2026-0001", IDENTIFIER, sepa.CORE)
		((_text, values),) = payment_notice.lines([debited(WHOLE)], account=True, mandate=mandate)
		self.assertEqual(values[4], (payment_notice.YOUR_ACCOUNT, ()))

	def test_a_b2b_mandate_names_the_business_to_business_scheme(self):
		mandate = Mandate("MDT-2026-0001", IDENTIFIER, sepa.B2B)
		((_text, values),) = payment_notice.lines([debited(WHOLE)], account=True, mandate=mandate)
		self.assertEqual(values[1], (payment_notice.SCHEME_NAMES[sepa.B2B], ()))

	def test_debited_instalments_name_the_mandate_in_the_sentence_before_them(self):
		self.assertEqual(
			payment_notice.lines([debited(FIRST), debited(SECOND)], account=True, mandate=MANDATE),
			[
				(payment_notice.MANDATE_DEBIT_INSTALMENTS, (CORE, "MDT-2026-0001", IDENTIFIER, ACCOUNT)),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.12.2026")),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.01.2027")),
				(payment_notice.NO_TRANSFER, ()),
			],
		)

	def test_a_mixed_schedule_asks_for_the_transfer_and_names_the_mandate_of_the_debit(self):
		self.assertEqual(
			payment_notice.lines([FIRST, debited(SECOND)], account=True, mandate=MANDATE),
			[
				(payment_notice.TRANSFER, ("595,00 €", "15.12.2026")),
				(
					payment_notice.MANDATE_DEBIT_PART,
					("595,00 €", CORE, "MDT-2026-0001", IDENTIFIER, ACCOUNT, "15.01.2027"),
				),
			],
		)
		self.assertEqual(
			payment_notice.lines([FIRST, debited(SECOND), debited(THIRD)], account=True, mandate=MANDATE),
			[
				(payment_notice.TRANSFER, ("595,00 €", "15.12.2026")),
				(payment_notice.MANDATE_DEBIT_FOLLOWING, (CORE, "MDT-2026-0001", IDENTIFIER, ACCOUNT)),
				(payment_notice.DEBIT_INSTALMENT, ("595,00 €", "15.01.2027")),
				(payment_notice.DEBIT_INSTALMENT, ("400,00 €", "15.02.2027")),
				(payment_notice.NO_TRANSFER_INSTALMENTS, ()),
			],
		)

	def test_a_mandate_does_not_change_the_request_to_transfer(self):
		self.assertEqual(
			payment_notice.lines([WHOLE], account=True, mandate=MANDATE),
			payment_notice.lines([WHOLE], account=True),
		)

	def test_the_single_debit_keeps_its_wording(self):
		self.assertEqual(
			payment_notice.MANDATE_DEBIT,
			"We will collect the amount of {0} by {1} under mandate {2}, creditor identifier {3}, from {4} on the "
			"due date {5}. Please do not transfer the amount.",
		)


def upper(text: str) -> str:
	return text.upper()


class RenderTest(TestCase):
	def test_each_text_and_each_part_inside_it_is_translated_before_it_is_filled_in(self):
		found = payment_notice.lines([debited(WHOLE)], account=True, mandate=MANDATE)
		self.assertEqual(
			payment_notice.render(found, upper),
			[
				"WE WILL COLLECT THE AMOUNT OF 1.190,00 € BY SEPA CORE DIRECT DEBIT UNDER MANDATE MDT-2026-0001, "
				"CREDITOR IDENTIFIER DE98ZZZ09999999999, FROM YOUR ACCOUNT IBAN DE89 XXXX XXXX XXXX XX30 00 ON THE "
				"DUE DATE 15.12.2026. PLEASE DO NOT TRANSFER THE AMOUNT."
			],
		)

	def test_a_text_without_parts_is_translated_and_filled_in(self):
		self.assertEqual(
			payment_notice.render([(payment_notice.INSTALMENT, ("595,00 €", "15.12.2026"))], upper),
			["595,00 € BY 15.12.2026"],
		)
