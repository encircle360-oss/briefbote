from unittest import TestCase

from briefbote.invoice import document, self_billing
from briefbote.invoice.document import UNCLASSIFIED, Kind, TaxCase


class TitleTest(TestCase):
	def test_every_title_carries_the_word_gutschrift(self):
		"""§ 14 Abs. 4 Satz 1 Nr. 10 UStG; the German of each title is checked in test_translations."""
		self.assertEqual(
			self_billing.TITLES,
			{
				Kind.INVOICE: "Self-Billing Invoice",
				Kind.CORRECTION: "Correction of the Self-Billing Invoice",
				Kind.CANCELLATION: "Cancellation of the Self-Billing Invoice",
				Kind.CREDIT: "Correction of the Self-Billing Invoice",
			},
		)


DOMESTIC = TaxCase("S")
REVERSE_CHARGE = TaxCase("AE", "reverse-charge")
SMALL_BUSINESS = TaxCase("E", "small-business")
EXEMPT = TaxCase("E", "exempt")
ACQUISITION = TaxCase("K")


class CaseTest(TestCase):
	def test_only_a_supply_taxable_in_germany_shows_tax(self):
		cases = (DOMESTIC, REVERSE_CHARGE, SMALL_BUSINESS, EXEMPT, ACQUISITION, UNCLASSIFIED)
		self.assertEqual({case for case in cases if self_billing.charges_tax(case)}, {DOMESTIC, UNCLASSIFIED})


class NoticeTest(TestCase):
	def test_says_first_that_the_recipient_settles_by_self_billing(self):
		self.assertEqual(self_billing.notices(DOMESTIC), [(self_billing.SELF_BILLING, ())])
		self.assertEqual(self_billing.notices(UNCLASSIFIED), [(self_billing.SELF_BILLING, ())])

	def test_each_case_without_tax_says_why(self):
		self.assertEqual(
			self_billing.notices(REVERSE_CHARGE),
			[(self_billing.SELF_BILLING, ()), (document.REVERSE_CHARGE, ())],
		)
		self.assertEqual(
			self_billing.notices(SMALL_BUSINESS),
			[(self_billing.SELF_BILLING, ()), (document.SMALL_BUSINESS, ())],
		)
		self.assertEqual(
			self_billing.notices(EXEMPT, "§ 4 Nr. 11 UStG"),
			[(self_billing.SELF_BILLING, ()), (document.EXEMPT, ("§ 4 Nr. 11 UStG",))],
		)
		self.assertEqual(self_billing.notices(EXEMPT), [(self_billing.SELF_BILLING, ())])

	def test_a_supplier_abroad_gets_no_notice_of_german_law(self):
		"""Art. 219a of the VAT Directive: the invoice of a supplier in another member state follows its state."""
		self.assertEqual(self_billing.notices(ACQUISITION), [(self_billing.SELF_BILLING, ())])


class TaxIdTest(TestCase):
	def test_a_number_that_starts_with_the_code_of_a_country_is_a_vat_id(self):
		"""§ 14 Abs. 4 Satz 1 Nr. 2 UStG: the Steuernummer or the USt-IdNr. of the supplier, named as what it is."""
		self.assertEqual(self_billing.tax_id_label("DE111111111"), self_billing.VAT_ID)
		self.assertEqual(self_billing.tax_id_label(" atu12345678"), self_billing.VAT_ID)
		self.assertEqual(self_billing.tax_id_label("21/815/08150"), self_billing.TAX_NUMBER)
		self.assertEqual(self_billing.tax_id_label("2181508150"), self_billing.TAX_NUMBER)
		self.assertEqual(self_billing.tax_id_label(""), self_billing.TAX_NUMBER)
