from dataclasses import replace
from unittest import TestCase

from briefbote.setup import check, identity_source, owner
from briefbote.setup.check import Company, Finding

COMPLETE = Company(
	name="Beispiel GmbH",
	has_settings=True,
	blank_paper=True,
	logo=True,
	address=True,
	registered_office=True,
	register=True,
	management=True,
	vat_id=True,
	tax_number=True,
	bank_accounts=1,
	unmapped_sales=(),
	unmapped_purchase=(),
)


class CheckTest(TestCase):
	def test_a_complete_company_lacks_nothing(self):
		self.assertEqual(check.findings(COMPLETE), [])

	def test_advance_invoices_switched_on_point_to_the_warnings_of_their_page(self):
		"""docs/anzahlungsrechnung.md: the VAT of an advance twice in the books of ERPNext, no e-invoice."""
		self.assertEqual(
			check.findings(replace(COMPLETE, advance_invoices=True)),
			[Finding(check.INFO, check.ADVANCE_INVOICES, ())],
		)

	def test_without_settings_the_company_prints_with_the_defaults(self):
		company = Company(name="Beispiel GmbH", has_settings=False)
		self.assertIn(Finding(check.ERROR, check.NO_SETTINGS, ("Beispiel GmbH",)), check.findings(company))

	def test_names_each_missing_particular_of_the_company(self):
		company = Company(
			name="Beispiel GmbH",
			has_settings=True,
			blank_paper=True,
			logo=False,
			address=False,
			registered_office=False,
			register=False,
			management=False,
			vat_id=False,
			tax_number=False,
			bank_accounts=0,
			unmapped_sales=("Nullsteuersatz nach § 12 Abs. 3 UStG - BSP",),
			unmapped_purchase=("Lieferung aus der EU - BSP",),
		)
		self.assertEqual(
			check.findings(company),
			[
				Finding(check.ERROR, check.NO_ADDRESS, ()),
				Finding(check.ERROR, check.NO_TAX_ID, ()),
				Finding(check.WARNING, check.NO_REGISTERED_OFFICE, ()),
				Finding(check.WARNING, check.NO_REGISTER, ()),
				Finding(check.WARNING, check.NO_MANAGEMENT, ()),
				Finding(check.WARNING, check.NO_BANK, ()),
				Finding(check.INFO, check.NO_LOGO, ()),
				Finding(check.WARNING, check.UNMAPPED_SALES, ("Nullsteuersatz nach § 12 Abs. 3 UStG - BSP",)),
				Finding(check.INFO, check.UNMAPPED_PURCHASE, ("Lieferung aus der EU - BSP",)),
			],
		)

	def test_without_steuerbote_the_check_names_the_app_that_classifies_the_templates(self):
		company = replace(
			COMPLETE, classification=check.APP_MISSING, unmapped_sales=("Lieferung in Drittland - BSP",)
		)
		self.assertEqual(check.findings(company), [Finding(check.WARNING, check.NO_CLASSIFICATION, ())])
		self.assertIn("Steuerbote", check.NO_CLASSIFICATION)

	def test_steuerbote_without_its_fields_is_an_error_of_its_own(self):
		company = replace(COMPLETE, classification=check.FIELDS_MISSING)
		self.assertEqual(
			check.findings(company), [Finding(check.ERROR, check.CLASSIFICATION_FIELDS_MISSING, ())]
		)
		self.assertIn("bench migrate", check.CLASSIFICATION_FIELDS_MISSING)

	def test_without_erp_germany_the_check_names_the_missing_source_instead_of_each_particular(self):
		"""Without the source of the identity the printouts lack its particulars, each with a finding."""
		for state, text in (
			(identity_source.ABSENT, check.IDENTITY_ABSENT),
			(identity_source.TOO_OLD, check.IDENTITY_TOO_OLD),
			(identity_source.NOT_SET_UP, check.IDENTITY_NOT_SET_UP),
		):
			with self.subTest(state=state):
				company = replace(COMPLETE, identity=state, registered_office=False, management=False)
				self.assertEqual(check.findings(company), [Finding(check.ERROR, text, ())])
		for words in ("ERP-Germany", "registered office", "Steuernummer", "finding"):
			with self.subTest(words=words):
				self.assertIn(words, check.IDENTITY_ABSENT)

	def test_an_unknown_small_business_status_of_today_is_a_warning(self):
		company = replace(COMPLETE, small_business_unknown=("29.12.2026", "Steuerbote"))
		self.assertEqual(
			check.findings(company),
			[Finding(check.WARNING, check.SMALL_BUSINESS_UNKNOWN, ("29.12.2026", "Steuerbote"))],
		)

	def test_without_forderungsbote_the_check_says_that_no_invoice_announces_a_direct_debit(self):
		"""A site with the print app alone prints every invoice; only the debit needs the app that keeps mandates."""
		self.assertEqual(
			check.findings(replace(COMPLETE, receivables=owner.ABSENT)),
			[Finding(check.INFO, check.NO_RECEIVABLES, ())],
		)
		for words in ("Forderungsbote", "SEPA direct debit", "transfer"):
			with self.subTest(words=words):
				self.assertIn(words, check.NO_RECEIVABLES)

	def test_an_installed_forderungsbote_that_is_too_old_is_an_error_that_says_to_update_it(self):
		self.assertEqual(
			check.findings(replace(COMPLETE, receivables=owner.TOO_OLD)),
			[Finding(check.ERROR, check.RECEIVABLES_TOO_OLD, ())],
		)
		self.assertIn("Update Forderungsbote", check.RECEIVABLES_TOO_OLD)

	def test_a_level_without_letter_text_and_a_dunning_type_without_level_are_warnings(self):
		"""Their dunning letters print a finding instead of a claim (briefbote/dunning/letter.py)."""
		company = replace(
			COMPLETE, levels_without_text=("1. Mahnung - BSP",), types_without_level=("Mahnart - BSP",)
		)
		self.assertEqual(
			check.findings(company),
			[
				Finding(check.WARNING, check.LEVEL_WITHOUT_TEXT, ("1. Mahnung - BSP",)),
				Finding(check.INFO, check.TYPE_WITHOUT_LEVEL, ("Mahnart - BSP",)),
			],
		)

	def test_without_forderungsbote_the_check_says_that_charged_dunning_letters_print_a_finding(self):
		self.assertIn(
			"a dunning letter that carries interest or a fee prints a finding", check.NO_RECEIVABLES
		)

	def test_the_unknown_status_names_every_document_that_carries_its_finding(self):
		for words in (
			"invoice",
			"quotation",
			"order confirmation",
			"proforma invoice",
			"delivery note with prices",
		):
			with self.subTest(words=words):
				self.assertIn(words, check.SMALL_BUSINESS_UNKNOWN)

	def test_a_template_without_case_names_steuerbote(self):
		for text in (check.UNMAPPED_SALES, check.UNMAPPED_PURCHASE):
			with self.subTest(text=text):
				self.assertIn("Steuerbote", text)

	def test_on_pre_printed_paper_the_paper_carries_logo_and_particulars(self):
		company = Company(
			name="Beispiel GmbH",
			has_settings=True,
			blank_paper=False,
			address=True,
			vat_id=True,
		)
		self.assertEqual(check.findings(company), [Finding(check.WARNING, check.NO_BANK, ())])

	def test_one_of_steuernummer_and_vat_id_is_enough(self):
		self.assertEqual(check.findings(replace(COMPLETE, vat_id=False)), [])


class LetterheadCheckTest(TestCase):
	def test_a_logo_that_cannot_be_read_or_has_no_size_is_a_warning(self):
		found = check.findings(replace(COMPLETE, logo_readable=False))
		self.assertEqual(found, [Finding(check.WARNING, check.LOGO_UNREADABLE, ())])

	def test_a_logo_on_pre_printed_paper_does_not_print(self):
		self.assertEqual(check.findings(replace(COMPLETE, blank_paper=False, logo_readable=False)), [])

	def test_particulars_that_need_more_than_four_lines_in_a_block_of_the_foot_are_a_warning(self):
		found = check.findings(
			replace(COMPLETE, foot_overflows=(("Register and Management", "5", "English"),))
		)
		self.assertEqual(
			found, [Finding(check.WARNING, check.FOOT_TOO_LONG, ("Register and Management", "5", "English"))]
		)

	def test_pre_printed_paper_has_no_foot_to_fit(self):
		found = check.findings(
			replace(
				COMPLETE, blank_paper=False, foot_overflows=(("Register and Management", "5", "English"),)
			)
		)
		self.assertNotIn(check.FOOT_TOO_LONG, [finding.text for finding in found])

	def test_a_return_address_that_does_not_fit_the_remarks_zone_is_a_warning(self):
		found = check.findings(replace(COMPLETE, return_address_fits=False))
		self.assertEqual(found, [Finding(check.WARNING, check.RETURN_ADDRESS_TOO_LONG, ())])

	def test_a_steuernummer_left_in_the_earlier_settings_is_shown_with_its_value(self):
		"""The rule against values holds for logs and the output of a migration, not for the check a user opens."""
		company = replace(COMPLETE, left_tax_number="12/345/67890")
		self.assertEqual(
			check.findings(company), [Finding(check.WARNING, check.LEFT_TAX_NUMBER, ("12/345/67890",))]
		)
		self.assertIn("tab Legal and Tax", check.LEFT_TAX_NUMBER)

	def test_the_particulars_left_in_the_earlier_settings_are_shown_with_their_values(self):
		left = ((check.LEFT_REGISTERED_OFFICE, "Musterstadt"), (check.LEFT_MANAGEMENT, "Erika Mustermann"))
		company = replace(COMPLETE, left_particulars=left)
		self.assertEqual(
			check.findings(company), [Finding(check.WARNING, text, (value,)) for text, value in left]
		)
