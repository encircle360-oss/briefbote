from datetime import date
from decimal import Decimal
from unittest import TestCase

from briefbote.invoice import document
from briefbote.invoice.document import UNCLASSIFIED, Kind, Notice, TaxCase


class KindTest(TestCase):
	def test_an_invoice_that_is_no_return_is_an_invoice(self):
		self.assertIs(document.kind_of(False, "", Decimal("119.00"), None), Kind.INVOICE)

	def test_a_return_against_an_invoice_that_reverses_it_in_full_is_a_cancellation(self):
		self.assertIs(
			document.kind_of(True, "RE-1", Decimal("-119.00"), Decimal("119.00")), Kind.CANCELLATION
		)

	def test_a_return_against_an_invoice_for_part_of_it_is_a_correction(self):
		self.assertIs(document.kind_of(True, "RE-1", Decimal("-50.00"), Decimal("119.00")), Kind.CORRECTION)

	def test_a_return_against_an_invoice_whose_amount_is_unknown_is_a_correction(self):
		self.assertIs(document.kind_of(True, "RE-1", Decimal("-119.00"), None), Kind.CORRECTION)

	def test_a_return_without_an_invoice_is_a_commercial_credit(self):
		self.assertIs(document.kind_of(True, "", Decimal("-20.00"), None), Kind.CREDIT)

	def test_no_kind_is_titled_gutschrift_alone_which_is_the_word_for_self_billing(self):
		self.assertEqual(
			{kind: document.TITLES[kind] for kind in Kind},
			{
				Kind.INVOICE: "Invoice",
				Kind.CANCELLATION: "Cancellation Invoice",
				Kind.CORRECTION: "Invoice Correction",
				Kind.CREDIT: "Commercial Credit Note",
			},
		)


# The classifications Steuerbote stores on a sales tax template: the VAT category of EN 16931 and the key of the
# notice (steuerbote_vat_category, steuerbote_tax_notice).
DOMESTIC = TaxCase("S")
ZERO_RATE = TaxCase("Z")
INTRA_COMMUNITY_SUPPLY = TaxCase("K", "intra-community-supply")
EU_SERVICE = TaxCase("AE", "eu-service")
REVERSE_CHARGE = TaxCase("AE", "reverse-charge")
EXPORT = TaxCase("G", "export")
NON_EU_SERVICE = TaxCase("O", "non-eu-service")
EXEMPT = TaxCase("E", "exempt")
SMALL_BUSINESS = TaxCase("E", "small-business")
NOT_TAXABLE = TaxCase("O")
CASES = (
	DOMESTIC,
	ZERO_RATE,
	INTRA_COMMUNITY_SUPPLY,
	EU_SERVICE,
	REVERSE_CHARGE,
	EXPORT,
	NON_EU_SERVICE,
	EXEMPT,
	SMALL_BUSINESS,
	NOT_TAXABLE,
	UNCLASSIFIED,
)


class CaseTest(TestCase):
	def test_the_notice_keys_are_those_of_the_catalogue_of_steuerbote(self):
		self.assertEqual(
			[notice.value for notice in Notice],
			[
				"small-business",
				"reverse-charge",
				"intra-community-supply",
				"export",
				"eu-service",
				"non-eu-service",
				"exempt",
			],
		)

	def test_a_key_briefbote_does_not_know_is_no_notice(self):
		self.assertIsNone(TaxCase("S", "triangulation").notice_key)
		self.assertIs(EXPORT.notice_key, Notice.EXPORT)
		self.assertIsNone(UNCLASSIFIED.notice_key)

	def test_the_eu_cases_name_both_vat_ids(self):
		both = {case for case in CASES if document.needs_both_vat_ids(case, small_business=False)}
		self.assertEqual(both, {INTRA_COMMUNITY_SUPPLY, EU_SERVICE})

	def test_a_small_business_names_no_vat_id_of_the_recipient(self):
		self.assertFalse(document.needs_both_vat_ids(INTRA_COMMUNITY_SUPPLY, small_business=True))

	def test_a_case_without_german_tax_shows_none(self):
		self.assertEqual(
			{case for case in CASES if document.charges_tax(case, small_business=False)},
			{DOMESTIC, ZERO_RATE, UNCLASSIFIED},
		)
		self.assertFalse(document.charges_tax(DOMESTIC, small_business=True))


class NoticeTest(TestCase):
	def test_a_domestic_taxable_supply_needs_no_notice(self):
		self.assertEqual(document.notices(Kind.INVOICE, DOMESTIC), [])
		self.assertEqual(document.notices(Kind.INVOICE, ZERO_RATE), [])

	def test_a_document_without_classification_prints_no_notice_of_a_tax_case(self):
		self.assertEqual(document.notices(Kind.INVOICE, UNCLASSIFIED), [])
		self.assertEqual(document.notices(Kind.INVOICE, NOT_TAXABLE), [])

	def test_each_case_without_german_tax_says_why(self):
		expected = {
			INTRA_COMMUNITY_SUPPLY: [(document.INTRA_COMMUNITY_SUPPLY, ())],
			EU_SERVICE: [(document.EU_SERVICE, ())],
			REVERSE_CHARGE: [(document.REVERSE_CHARGE, ())],
			EXPORT: [(document.EXPORT, ())],
			NON_EU_SERVICE: [(document.NON_EU_SERVICE, ())],
			SMALL_BUSINESS: [(document.SMALL_BUSINESS, ())],
		}
		for case, notices in expected.items():
			with self.subTest(case=case):
				self.assertEqual(document.notices(Kind.INVOICE, case), notices)

	def test_the_reverse_charge_notices_carry_the_words_of_the_law(self):
		for text in (document.EU_SERVICE, document.REVERSE_CHARGE):
			with self.subTest(text=text):
				self.assertIn("Reverse charge", text)
		self.assertIn("Section 13b UStG", document.REVERSE_CHARGE)
		self.assertIn("Section 3a(2) UStG", document.EU_SERVICE)

	def test_an_exempt_supply_names_its_reason(self):
		self.assertEqual(
			document.notices(Kind.INVOICE, EXEMPT, exemption_reason="Section 4 No. 14 UStG"),
			[(document.EXEMPT, ("Section 4 No. 14 UStG",))],
		)

	def test_an_exempt_supply_without_a_reason_has_no_notice_and_the_proof_finds_it(self):
		self.assertEqual(document.notices(Kind.INVOICE, EXEMPT), [])

	def test_a_small_business_says_so_whatever_the_case(self):
		self.assertEqual(
			document.notices(Kind.INVOICE, EXPORT, small_business=True), [(document.SMALL_BUSINESS, ())]
		)

	def test_a_commercial_credit_says_that_it_is_no_self_billing_invoice(self):
		self.assertEqual(document.notices(Kind.CREDIT, DOMESTIC), [(document.COMMERCIAL_CREDIT, ())])
		self.assertEqual(
			document.notices(Kind.CREDIT, EXPORT),
			[(document.COMMERCIAL_CREDIT, ()), (document.EXPORT, ())],
		)


class ServiceTest(TestCase):
	def test_the_period_of_the_invoice_comes_first(self):
		service = document.service(
			posting_date=date(2026, 11, 30),
			from_date=date(2026, 11, 1),
			to_date=date(2026, 11, 30),
			item_periods=[(date(2026, 10, 1), date(2026, 10, 31))],
			delivery_dates=[date(2026, 11, 3)],
		)
		self.assertEqual(service, (document.SERVICE_PERIOD, (date(2026, 11, 1), date(2026, 11, 30))))

	def test_without_one_the_periods_of_the_items_span_the_service(self):
		service = document.service(
			posting_date=date(2026, 11, 30),
			item_periods=[(date(2026, 10, 1), date(2026, 10, 31)), (date(2026, 11, 1), date(2026, 11, 15))],
		)
		self.assertEqual(service, (document.SERVICE_PERIOD, (date(2026, 10, 1), date(2026, 11, 15))))

	def test_without_periods_the_day_of_one_delivery_is_the_delivery_date(self):
		service = document.service(posting_date=date(2026, 11, 30), delivery_dates=[date(2026, 11, 3)] * 2)
		self.assertEqual(service, (document.DELIVERY_DATE, (date(2026, 11, 3),)))

	def test_several_deliveries_span_a_delivery_period(self):
		service = document.service(
			posting_date=date(2026, 11, 30), delivery_dates=[date(2026, 11, 13), date(2026, 11, 3)]
		)
		self.assertEqual(service, (document.DELIVERY_PERIOD, (date(2026, 11, 3), date(2026, 11, 13))))

	def test_without_any_the_date_of_the_invoice_is_named_as_the_date_of_the_service(self):
		"""UStAE 14.5 Abs. 16: the date must be stated even where it is that of the invoice."""
		service = document.service(posting_date=date(2026, 11, 30))
		self.assertEqual(service, (document.SERVICE_DATE, (date(2026, 11, 30),)))

	def test_an_invoice_period_needs_both_ends(self):
		service = document.service(posting_date=date(2026, 11, 30), from_date=date(2026, 11, 1))
		self.assertEqual(service, (document.SERVICE_DATE, (date(2026, 11, 30),)))

	def test_items_without_a_full_period_do_not_count(self):
		service = document.service(
			posting_date=date(2026, 11, 30), item_periods=[(date(2026, 11, 1), None), (None, None)]
		)
		self.assertEqual(service, (document.SERVICE_DATE, (date(2026, 11, 30),)))


class ConsumerTest(TestCase):
	def test_tells_a_consumer_when_he_defaults_without_a_reminder(self):
		"""§ 286 Abs. 3 Satz 1 BGB: against a consumer only where the invoice points it out."""
		self.assertIn("30 days", document.CONSUMER_DEFAULT)
		self.assertIn("Section 286(3) BGB", document.CONSUMER_DEFAULT)

	def test_tells_a_consumer_of_the_default_only_where_he_has_an_instalment_to_transfer(self):
		"""An invoice collected entirely by SEPA direct debit leaves the consumer nothing to pay himself."""
		self.assertTrue(document.tells_default(document.Kind.INVOICE, consumer=True, transfers=True))
		self.assertFalse(document.tells_default(document.Kind.INVOICE, consumer=True, transfers=False))

	def test_tells_no_business_and_no_correction_of_the_default(self):
		self.assertFalse(document.tells_default(document.Kind.INVOICE, consumer=False, transfers=True))
		for kind in (document.Kind.CANCELLATION, document.Kind.CORRECTION, document.Kind.CREDIT):
			with self.subTest(kind=kind):
				self.assertFalse(document.tells_default(kind, consumer=True, transfers=True))
