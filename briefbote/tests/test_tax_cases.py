"""The tax case of a document from the classification of its tax template, which Steuerbote stores on the template, on
a site: the notice by its key, a template without classification, a site without the fields, and the status of a small
business, which Steuerbote gives by company and day. Briefbote reads the fields by their names and never imports
Steuerbote; print_documents.py adds them as Steuerbote does."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing, setup, tax_cases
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
		with patch.object(tax_cases, "available", return_value=False), print_language("de"):
			self.assertIs(
				tax_cases.classification(SALES, f"Lieferung in Drittland - {documents.ABBR}"), UNCLASSIFIED
			)
			invoice = printing.briefbote_invoice(self.invoice("RE-2026-0106"))
			messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertEqual(invoice["notices"], [])
		self.assertIn(frappe._(checks.NO_CLASSIFICATION), messages)

	def test_the_check_names_a_template_without_case(self):
		template = documents.insert(
			SALES, name="Ohne Steuerfall - BSP", title="Ohne Steuerfall", company=documents.COMPANY
		)
		messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertIn(checks.UNMAPPED_SALES.format(template), messages)

	def test_a_small_business_on_the_day_of_the_invoice_says_so_whatever_its_template(self):
		with patch.object(tax_cases, "small_business", return_value=True) as small, print_language("de"):
			invoice = printing.briefbote_invoice(self.invoice("RE-2026-0104"))
		small.assert_called_with(documents.COMPANY, date(2026, 11, 20))
		self.assertIn("§ 19 UStG", invoice["notices"][0])
		self.assertFalse(any("innergemeinschaftliche" in notice for notice in invoice["notices"]))
		self.assertNotIn("Unsere USt-IdNr.", dict(invoice["info"]))

	def test_the_template_of_a_small_business_gives_the_notice_too(self):
		self.assertEqual(
			tax_cases.classification(SALES, f"Kleinunternehmer - {documents.SMALL_ABBR}").notice_key,
			Notice.SMALL_BUSINESS,
		)

	def test_the_status_of_a_small_business_comes_from_steuerbote_when_it_is_there(self):
		with patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "briefbote"]):
			self.assertFalse(tax_cases.small_business(documents.COMPANY, date(2026, 11, 20)))
		asked = []
		with (
			patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "steuerbote"]),
			patch.object(
				frappe, "get_attr", return_value=lambda company, day: asked.append((company, day)) or 1
			),
		):
			self.assertTrue(tax_cases.small_business(documents.COMPANY, date(2026, 11, 20)))
		self.assertEqual(asked, [(documents.COMPANY, date(2026, 11, 20))])

	def test_the_gutschrift_reads_its_case_from_the_purchase_template(self):
		with print_language("de"):
			gutschrift = printing.briefbote_self_billing(frappe.get_doc("Purchase Invoice", "GS-2026-0003"))
		self.assertIn("§ 19 UStG", " ".join(gutschrift["notices"]))
