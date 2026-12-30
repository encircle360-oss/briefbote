"""An unknown small-business status on the documents of sales that print their prices and tax as the invoice will:
the Angebot, the Auftragsbestätigung, the Proforma-Rechnung and a Lieferschein with prices print as a regular taxpayer's, as the invoice
does, and carry the same finding under a heading of their own, never silently. A Lieferschein without prices prints
nothing the status decides. The app that gives the status is Steuerbote here; it answers None for the day."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing, sales, tax_cases
from briefbote.invoice import completeness
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_sales as sales_documents
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT

STEUERBOTE = tax_cases.SMALL_BUSINESS_PROVIDERS[1][1]
QUOTATION = "AN-2026-0001"
ORDER = "AB-2026-0001"
UNPRICED_NOTE = "LS-2026-0001"
PRICED_NOTE = "KL-2026-0001"
PROFORMA = "PRO-2026-0001"


class UnknownSmallBusinessTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		sales_documents.run()

	def status(self, answer: bool | None):
		"""Steuerbote gives the status and answers as given for every day."""
		for patcher in (
			patch.object(tax_cases, "small_business_provider", return_value=STEUERBOTE),
			patch.object(tax_cases, "_ask", return_value=answer),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def printed(self, doctype: str, name: str) -> dict:
		method = {
			"Quotation": sales.briefbote_quotation,
			"Sales Order": sales.briefbote_sales_order,
			"Delivery Note": sales.briefbote_delivery_note,
			"Proforma Invoice": sales.briefbote_proforma,
		}[doctype]
		doc = (
			frappe.get_doc(doctype, name).get_sales_order_copy()
			if doctype == "Proforma Invoice"
			else frappe.get_doc(doctype, name)
		)
		with print_language("de"):
			found = method(doc)
			expected = printing.t(completeness.SMALL_BUSINESS_UNKNOWN).format(
				printing._date(printing.status_day(doc)), "Steuerbote"
			)
		return found, expected

	def test_quotation_confirmation_proforma_and_a_priced_delivery_note_name_the_unknown_status(self):
		self.status(None)
		for doctype, name in (
			("Quotation", QUOTATION),
			("Sales Order", ORDER),
			("Proforma Invoice", PROFORMA),
			("Delivery Note", PRICED_NOTE),
		):
			with self.subTest(document=name):
				found, expected = self.printed(doctype, name)
				self.assertEqual(found["findings"], [expected])
				self.assertEqual(
					found["findings_title"],
					"Dieses Dokument ist unvollständig und darf so nicht versandt werden:",
				)

	def test_they_print_as_a_regular_taxpayers_document_meanwhile(self):
		self.status(None)
		found, _expected = self.printed("Quotation", QUOTATION)
		self.assertTrue(any("Umsatzsteuer" in label for label, _amount, _style in found["totals"]))

	def test_a_delivery_note_without_prices_prints_nothing_the_status_decides(self):
		self.status(None)
		found, _expected = self.printed("Delivery Note", UNPRICED_NOTE)
		self.assertEqual(found["findings"], [])

	def test_a_known_status_leaves_them_without_finding(self):
		self.status(False)
		for doctype, name in (
			("Quotation", QUOTATION),
			("Sales Order", ORDER),
			("Proforma Invoice", PROFORMA),
			("Delivery Note", PRICED_NOTE),
		):
			with self.subTest(document=name):
				self.assertEqual(self.printed(doctype, name)[0]["findings"], [])

	def test_the_print_formats_print_the_finding_above_the_positions(self):
		self.status(None)
		for doctype, name, print_format in (
			("Quotation", QUOTATION, "Angebot"),
			("Sales Order", ORDER, "Auftragsbestätigung"),
			("Delivery Note", PRICED_NOTE, "Lieferschein"),
		):
			with self.subTest(print_format=print_format), print_language("de"):
				html = frappe.get_print(doctype, name, print_format, no_letterhead=0)
				self.assertIn("Dieses Dokument ist unvollständig und darf so nicht versandt werden:", html)
				self.assertLess(
					html.index('<div class="bb-findings">'), html.index('<table class="bb-positions')
				)
				self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])
