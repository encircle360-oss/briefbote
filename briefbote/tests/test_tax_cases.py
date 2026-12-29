"""The tax case of a document from the classification of its tax template, which Steuerbote stores on the template, on
a site: the notice by its key, a template without classification, a site without the fields, the reason of an exempt
Gutschrift, and the status of a small business, which ERP-Germany or Steuerbote gives by company and day. Briefbote
reads the fields by their names and never imports another app. Where the owning apps are not installed,
print_documents.py adds their fields exactly as they define them, and the class removes them again; the CI runs the
class once more with Steuerbote installed and its real fields."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing, setup, tax_cases
from briefbote.invoice import completeness
from briefbote.invoice.document import UNCLASSIFIED, Notice, TaxCase
from briefbote.setup import check as checks
from briefbote.tests import print_documents as documents

SALES = "Sales Taxes and Charges Template"
PURCHASE = "Purchase Taxes and Charges Template"


class TaxCaseTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	@classmethod
	def tearDownClass(cls):
		documents.remove_provider_fields()
		super().tearDownClass()

	def setUp(self):
		frappe.db.savepoint("tax_cases_test")
		self.addCleanup(frappe.db.rollback, save_point="tax_cases_test")

	def invoice(self, name: str):
		return frappe.get_doc("Sales Invoice", name)

	def test_the_classification_of_a_template_gives_category_and_notice(self):
		self.assertEqual(
			tax_cases.classification(SALES, f"Lieferung in Drittland - {documents.ABBR}"),
			TaxCase("G", "export"),
		)
		self.assertEqual(
			tax_cases.classification(PURCHASE, f"Bauleistungen nach § 13b UStG - {documents.ABBR}"),
			TaxCase("AE", "reverse-charge"),
		)

	def test_no_template_and_a_template_without_case_are_unclassified(self):
		self.assertIs(tax_cases.classification(SALES, None), UNCLASSIFIED)
		self.assertIs(tax_cases.classification(SALES, ""), UNCLASSIFIED)
		template = documents.insert(
			SALES, name="Ohne Steuerfall - BSP", title="Ohne Steuerfall", company=documents.COMPANY
		)
		self.assertIs(tax_cases.classification(SALES, template), UNCLASSIFIED)

	def test_the_invoice_prints_the_notice_its_template_gives(self):
		with print_language("de"):
			invoice = printing.briefbote_invoice(self.invoice("RE-2026-0106"))
		self.assertTrue(any("§ 4 Nr. 1 Buchst. a" in notice for notice in invoice["notices"]))

	def test_without_the_fields_of_steuerbote_no_notice_of_a_tax_case_prints(self):
		apps = [app for app in frappe.get_installed_apps() if app != tax_cases.CLASSIFYING_APP]
		with (
			patch.object(tax_cases, "available", return_value=False),
			patch.object(frappe, "get_installed_apps", return_value=apps),
		):
			self.assertIs(
				tax_cases.classification(SALES, f"Lieferung in Drittland - {documents.ABBR}"), UNCLASSIFIED
			)
			with print_language("de"):
				invoice = printing.briefbote_invoice(self.invoice("RE-2026-0106"))
			messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertEqual(invoice["notices"], [])
		self.assertIn(checks.NO_CLASSIFICATION, messages)

	def test_steuerbote_without_its_fields_is_told_apart_from_no_steuerbote(self):
		installed = [*frappe.get_installed_apps(), tax_cases.CLASSIFYING_APP]
		with (
			patch.object(tax_cases, "available", return_value=False),
			patch.object(frappe, "get_installed_apps", return_value=installed),
			patch.object(tax_cases, "small_business_provider", return_value=None),
		):
			self.assertEqual(tax_cases.classification_state(), checks.FIELDS_MISSING)
			messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertIn(checks.CLASSIFICATION_FIELDS_MISSING, messages)
		self.assertNotIn(checks.NO_CLASSIFICATION, messages)

	def test_the_check_names_a_template_without_case(self):
		template = documents.insert(
			SALES, name="Ohne Steuerfall - BSP", title="Ohne Steuerfall", company=documents.COMPANY
		)
		messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertIn(checks.UNMAPPED_SALES.format(template), messages)

	def test_a_small_business_on_the_day_of_the_invoice_says_so_whatever_its_template(self):
		"""With the app that owns the status installed, as the CI runs this class with Steuerbote: the company is a
		small business in the year of the invoice, so the intra-Community supply prints the notice of § 19 UStG."""
		if tax_cases.small_business_provider() is None:
			self.skipTest("No app provides the small-business status on this site")
		frappe.db.set_value(
			"Annual Filing Year", documents.status_row(documents.COMPANY, 2026), "kleinunternehmer", 1
		)
		with print_language("de"):
			invoice = printing.briefbote_invoice(self.invoice("RE-2026-0104"))
		self.assertIn("§ 19 UStG", invoice["notices"][0])
		self.assertFalse(any("innergemeinschaftliche" in notice for notice in invoice["notices"]))
		self.assertNotIn("Unsere USt-IdNr.", dict(invoice["info"]))

	def test_the_day_of_the_status_is_the_last_day_of_the_service(self):
		with (
			patch.object(tax_cases, "small_business_provider", return_value="provider.is_small_business"),
			patch.object(tax_cases, "_ask", return_value=False) as ask,
		):
			printing.briefbote_invoice(self.invoice("KB-2026-0001"))
		ask.assert_called_once_with("provider.is_small_business", documents.SMALL_COMPANY, date(2026, 11, 30))

	def test_a_missing_day_is_refused(self):
		for day in (None, ""):
			with self.subTest(day=day), self.assertRaises(frappe.ValidationError):
				tax_cases.small_business(documents.COMPANY, day)

	def test_without_an_app_for_the_status_the_check_warns(self):
		with patch.object(tax_cases, "small_business_provider", return_value=None):
			findings = {finding["message"]: finding["level"] for finding in setup.check(documents.COMPANY)}
		self.assertEqual(findings.get(checks.NO_SMALL_BUSINESS_PROVIDER), checks.WARNING)

	def test_an_unknown_status_is_a_finding_of_the_invoice_and_of_the_check(self):
		"""The app answers None for the day: the invoice prints as a regular taxpayer's, with the finding that says so
		and where to maintain the status."""
		with (
			patch.object(
				tax_cases, "small_business_provider", return_value=tax_cases.SMALL_BUSINESS_PROVIDERS[1][1]
			),
			patch.object(tax_cases, "_ask", return_value=None),
		):
			self.assertIsNone(tax_cases.small_business(documents.COMPANY, date(2026, 11, 20)))
			with print_language("de"):
				invoice = printing.briefbote_invoice(self.invoice("RE-2026-0101"))
				expected = printing.t(completeness.SMALL_BUSINESS_UNKNOWN).format("30.11.2026", "Steuerbote")
			messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertIn(expected, invoice["findings"])
		self.assertTrue(
			any(message.startswith("The small-business status of the company") for message in messages)
		)
		self.assertTrue(any("Umsatzsteuer" in label for label, _amount, _style in invoice["totals"]))

	def test_an_erp_germany_without_the_function_is_no_provider(self):
		with (
			patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "erp_germany"]),
			patch.object(tax_cases, "_resolves", return_value=False),
		):
			self.assertIsNone(tax_cases.small_business_provider())
			self.assertFalse(tax_cases.small_business(documents.COMPANY, date(2026, 11, 20)))

	def test_steuerbote_derives_what_the_printouts_read(self):
		"""On the fields of the real app, as the CI runs this class with Steuerbote: print_documents.py sets only the
		case and saves, Steuerbote's hook derives the category and the notice."""
		if tax_cases.CLASSIFYING_APP not in frappe.get_installed_apps():
			self.skipTest("Steuerbote is not installed on this site")
		expected = {
			f"{title} - {abbr}": value.tax_case
			for abbr, templates in (
				(documents.ABBR, documents.TEMPLATES),
				(documents.SMALL_ABBR, documents.SMALL_TEMPLATES),
			)
			for title, (value, _rate, _reason) in templates.items()
		}
		for name, tax_case in expected.items():
			with self.subTest(template=name):
				self.assertEqual(tax_cases.classification(SALES, name), tax_case)
		for title, (value, _rate) in documents.PURCHASE_TEMPLATES.items():
			with self.subTest(template=title):
				self.assertEqual(
					tax_cases.classification(PURCHASE, f"{title} - {documents.ABBR}"), value.tax_case
				)

	def test_the_status_comes_from_erp_germany_before_steuerbote(self):
		with patch.object(tax_cases, "_resolves", return_value=True):
			self.provider_order()

	def provider_order(self):
		with patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "briefbote"]):
			self.assertIsNone(tax_cases.small_business_provider())
		with patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "steuerbote"]):
			self.assertEqual(
				tax_cases.small_business_provider(), "steuerbote.steuerbote.tax_cases.is_small_business"
			)
		with patch.object(
			frappe, "get_installed_apps", return_value=["frappe", "erpnext", "steuerbote", "erp_germany"]
		):
			self.assertEqual(tax_cases.small_business_provider(), "erp_germany.identity.is_small_business")

	def test_the_template_of_a_small_business_gives_the_notice_too(self):
		self.assertEqual(
			tax_cases.classification(SALES, f"Kleinunternehmer - {documents.SMALL_ABBR}").notice_key,
			Notice.SMALL_BUSINESS,
		)

	def test_the_gutschrift_reads_its_case_from_the_purchase_template(self):
		with print_language("de"):
			gutschrift = printing.briefbote_self_billing(frappe.get_doc("Purchase Invoice", "GS-2026-0003"))
		self.assertIn("§ 19 UStG", " ".join(gutschrift["notices"]))

	def gutschrift_with(self, reason: str):
		"""The Gutschrift GS-2026-0001 printed on a purchase template of the case „Tax Exempt“ with the reason."""
		template = documents.insert(
			PURCHASE,
			name=f"Steuerfrei Einkauf - {documents.ABBR}",
			title="Steuerfrei Einkauf",
			company=documents.COMPANY,
		)
		frappe.db.set_value(
			PURCHASE,
			template,
			{
				"steuerbote_tax_case": "Tax Exempt",
				"steuerbote_vat_category": "E",
				"steuerbote_tax_notice": "exempt",
				tax_cases.PURCHASE_REASON_FIELD: reason,
			},
		)
		doc = frappe.get_doc("Purchase Invoice", "GS-2026-0001")
		doc.taxes_and_charges = template
		with print_language("de"):
			return printing.briefbote_self_billing(doc)

	def test_an_exempt_gutschrift_prints_the_reason_of_its_template(self):
		gutschrift = self.gutschrift_with("§ 4 Nr. 14 UStG")
		self.assertIn("Steuerfreie Leistung: § 4 Nr. 14 UStG", gutschrift["notices"])
		self.assertEqual(gutschrift["findings"], [])

	def test_an_exempt_gutschrift_without_reason_is_incomplete(self):
		gutschrift = self.gutschrift_with("")
		with print_language("de"):
			self.assertIn(printing.t(completeness.EXEMPTION_REASON), gutschrift["findings"])

	def test_an_exempt_invoice_without_reason_is_incomplete(self):
		invoice = self.invoice("RE-2026-0108")
		invoice.tax_exemption_reason = ""
		with print_language("de"):
			found = printing.briefbote_invoice(invoice)
			self.assertIn(printing.t(completeness.EXEMPTION_REASON), found["findings"])
