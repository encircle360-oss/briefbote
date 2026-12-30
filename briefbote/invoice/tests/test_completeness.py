from unittest import TestCase

from briefbote.invoice import completeness
from briefbote.invoice.completeness import Facts


class MissingTest(TestCase):
	def test_a_complete_invoice_lacks_nothing(self):
		self.assertEqual(completeness.missing(Facts()), [])
		self.assertEqual(completeness.missing(Facts(taxable=True, charges_tax=True)), [])

	def test_each_missing_particular_has_its_finding(self):
		cases = {
			Facts(recipient_address=False): completeness.RECIPIENT_ADDRESS,
			Facts(issuer_tax_id=False): completeness.OWN_TAX_ID,
			Facts(issuer_tax_id=False, self_billing=True): completeness.SUPPLIER_TAX_ID,
			Facts(service_date=False): completeness.SERVICE_DATE,
			Facts(taxable=True, charges_tax=False): completeness.NO_TAX,
			Facts(bases_known=False): completeness.TAX_BASE,
			Facts(needs_both_vat_ids=True, recipient_vat_id=False): completeness.RECIPIENT_VAT_ID,
			Facts(needs_both_vat_ids=True, own_vat_id=False): completeness.OWN_VAT_ID,
		}
		for facts, text in cases.items():
			with self.subTest(text=text):
				self.assertEqual(completeness.missing(facts), [text])

	def test_an_exempt_document_without_the_reason_of_its_exemption_is_incomplete(self):
		"""§ 14 Abs. 4 Satz 1 Nr. 8 UStG, also on an invoice of at most 250 euros (§ 33 Satz 1 Nr. 4 UStDV) and on a
		Gutschrift."""
		for facts in (
			Facts(exempt_without_reason=True),
			Facts(exempt_without_reason=True, small_amount=True),
			Facts(exempt_without_reason=True, self_billing=True),
		):
			with self.subTest(facts=facts):
				self.assertEqual(completeness.missing(facts), [completeness.EXEMPTION_REASON])

	def test_an_unknown_small_business_status_is_a_finding_of_every_invoice(self):
		"""The document prints as a regular taxpayer's; without the finding nobody would see that this was guessed."""
		for facts in (
			Facts(small_business_unknown=True),
			Facts(small_business_unknown=True, small_amount=True),
		):
			with self.subTest(facts=facts):
				self.assertEqual(completeness.missing(facts), [completeness.SMALL_BUSINESS_UNKNOWN])
		self.assertIn("{0}", completeness.SMALL_BUSINESS_UNKNOWN)
		self.assertIn("{1}", completeness.SMALL_BUSINESS_UNKNOWN)

	def test_a_taxable_supply_without_tax_but_with_its_reason_lacks_nothing(self):
		self.assertEqual(completeness.missing(Facts(taxable=True, charges_tax=False, states_reason=True)), [])

	def test_an_invoice_of_at_most_250_euros_needs_no_recipient_number_or_date(self):
		"""§ 33 UStDV, but not in the cases of § 14a UStG (§ 33 Satz 3 UStDV)."""
		facts = Facts(small_amount=True, recipient_address=False, issuer_tax_id=False, service_date=False)
		self.assertEqual(completeness.missing(facts), [])
		self.assertEqual(
			completeness.missing(Facts(small_amount=True, recipient_address=False, needs_both_vat_ids=True)),
			[completeness.RECIPIENT_ADDRESS],
		)
		self.assertEqual(
			completeness.missing(Facts(small_amount=True, taxable=True, charges_tax=False)),
			[completeness.NO_TAX],
		)

	def test_a_commercial_credit_is_no_invoice(self):
		self.assertEqual(
			completeness.missing(Facts(credit=True, recipient_address=False, issuer_tax_id=False)), []
		)

	def test_the_findings_follow_the_order_of_the_law(self):
		facts = Facts(recipient_address=False, issuer_tax_id=False, service_date=False, bases_known=False)
		self.assertEqual(
			completeness.missing(facts),
			[
				completeness.RECIPIENT_ADDRESS,
				completeness.OWN_TAX_ID,
				completeness.SERVICE_DATE,
				completeness.TAX_BASE,
			],
		)


class SelfBillingRolesTest(TestCase):
	def test_a_gutschrift_names_the_supplier_as_the_party_whose_particulars_are_missing(self):
		"""§ 14 Abs. 2 Satz 5 UStG: the recipient of the supply issues the Gutschrift; it is addressed to the supplier,
		the leistender Unternehmer, whose address and number it must carry."""
		found = completeness.missing(Facts(self_billing=True, recipient_address=False, issuer_tax_id=False))
		self.assertEqual(found, [completeness.SUPPLIER_ADDRESS, completeness.SUPPLIER_TAX_ID])
		self.assertIn("supplier", completeness.SUPPLIER_ADDRESS)
		self.assertNotIn("recipient", completeness.SUPPLIER_ADDRESS)

	def test_an_invoice_names_its_recipient(self):
		self.assertEqual(
			completeness.missing(Facts(recipient_address=False)), [completeness.RECIPIENT_ADDRESS]
		)

	def test_no_finding_of_a_gutschrift_calls_the_supplier_the_recipient(self):
		every = completeness.missing(
			Facts(
				self_billing=True,
				recipient_address=False,
				issuer_tax_id=False,
				service_date=False,
				taxable=True,
				charges_tax=False,
				bases_known=False,
			)
		)
		self.assertEqual([text for text in every if "recipient" in text.lower()], [])


class BankTest(TestCase):
	def test_an_invoice_that_asks_for_a_transfer_names_an_account(self):
		"""A request to transfer that cannot say where to is no request a customer can follow."""
		self.assertEqual(
			completeness.missing(Facts(asks_payment=True, bank_account=False)), [completeness.NO_BANK]
		)
		self.assertEqual(completeness.missing(Facts(asks_payment=True, bank_account=True)), [])
		self.assertEqual(completeness.missing(Facts(asks_payment=False, bank_account=False)), [])
		self.assertIn(completeness.NO_BANK, completeness.TEXTS)
		self.assertNotIn("Einstellungen", completeness.NO_BANK)


class DirectDebitTest(TestCase):
	def test_an_announced_debit_names_the_missing_creditor_identifier(self):
		self.assertEqual(
			completeness.missing(Facts(announces_debit=True, creditor_identifier=False)),
			[completeness.NO_CREDITOR_IDENTIFIER],
		)

	def test_an_announced_debit_names_the_missing_mandate(self):
		self.assertEqual(
			completeness.missing(Facts(announces_debit=True, mandate=False)), [completeness.NO_MANDATE]
		)

	def test_an_announced_debit_names_both_when_both_are_missing(self):
		self.assertEqual(
			completeness.missing(Facts(announces_debit=True, creditor_identifier=False, mandate=False)),
			[completeness.NO_CREDITOR_IDENTIFIER, completeness.NO_MANDATE],
		)

	def test_without_an_announced_debit_neither_is_missing(self):
		self.assertEqual(completeness.missing(Facts(creditor_identifier=False, mandate=False)), [])
		self.assertEqual(completeness.missing(Facts(announces_debit=True)), [])

	def test_the_findings_are_listed_for_the_translations(self):
		self.assertIn(completeness.NO_CREDITOR_IDENTIFIER, completeness.TEXTS)
		self.assertIn(completeness.NO_MANDATE, completeness.TEXTS)


class MandateFindingTest(TestCase):
	def test_the_finding_says_that_the_invoice_names_no_mandate(self):
		"""It covers a customer without a mandate as well as one with several of which the invoice names none."""
		self.assertTrue(completeness.NO_MANDATE.startswith("The invoice names no SEPA mandate"))

	def test_the_creditor_identifier_is_missing_on_the_company_where_forderungsbote_keeps_it(self):
		self.assertIn("on the company", completeness.NO_CREDITOR_IDENTIFIER)
		self.assertNotIn("Einstellungen Geschäftspost", completeness.NO_CREDITOR_IDENTIFIER)


class PricedDocumentTest(TestCase):
	"""Quotation, order confirmation and a delivery note with prices print their tax as the invoice will."""

	def test_an_unknown_small_business_status_is_their_finding(self):
		self.assertEqual(completeness.missing_for_prices(True), [completeness.SMALL_BUSINESS_UNKNOWN])

	def test_a_known_status_leaves_them_without_finding(self):
		self.assertEqual(completeness.missing_for_prices(False), [])

	def test_their_findings_are_not_headed_as_those_of_an_invoice(self):
		self.assertNotIn("invoice", completeness.DOCUMENT_HEADING)
		self.assertIn(completeness.DOCUMENT_HEADING, completeness.TEXTS)
