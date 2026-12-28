"""The SEPA mandate a Sales Invoice names on a site: which one a draft gets when it names none, which one it may name,
and that a copy keeps it."""

import frappe

from briefbote.briefbote import direct_debit
from briefbote.tests import print_documents as documents
from briefbote.tests import sepa_mandates as mandates
from briefbote.tests.test_direct_debit_printing import DEBIT, DirectDebitCase

OTHER_CUSTOMER = "Beispiel Bau GmbH"


class InvoiceMandateTest(DirectDebitCase):
	def setUp(self):
		mandates.remove_mandates()
		self.addCleanup(mandates.remove_mandates)
		self.set_setting(DEBIT)

	def saved(self, doc):
		"""The invoice as the event validate leaves it when a draft is saved."""
		doc.docstatus = 0
		direct_debit.set_mandate(doc, "validate")
		return doc

	def test_the_sales_invoice_has_the_field(self):
		field = frappe.get_meta("Sales Invoice").get_field("sepa_mandate")
		self.assertEqual((field.fieldtype, field.options), ("Link", mandates.DOCTYPE))

	def test_a_draft_gets_the_only_enabled_mandate_of_its_company_and_customer(self):
		only = mandates.mandate().insert()
		mandates.mandate("MDT-2026-0002", disabled=1).insert()
		mandates.mandate("MDT-2026-0003", company=documents.LONG_COMPANY).insert()
		self.assertEqual(self.saved(self.invoice("Muster Lastschrift")).sepa_mandate, only.name)

	def test_of_several_enabled_mandates_a_draft_gets_the_default(self):
		mandates.mandate().insert()
		default = mandates.mandate("MDT-2026-0002", is_default=1).insert()
		self.assertEqual(self.saved(self.invoice("Muster Lastschrift")).sepa_mandate, default.name)

	def test_of_several_enabled_mandates_without_a_default_a_draft_gets_none(self):
		mandates.mandate().insert()
		mandates.mandate("MDT-2026-0002").insert()
		self.assertFalse(self.saved(self.invoice("Muster Lastschrift")).get("sepa_mandate"))

	def test_a_mandate_chosen_on_the_invoice_stays(self):
		mandates.mandate(is_default=1).insert()
		chosen = mandates.mandate("MDT-2026-0002").insert()
		doc = self.invoice("Muster Lastschrift")
		doc.sepa_mandate = chosen.name
		self.assertEqual(self.saved(doc).sepa_mandate, chosen.name)

	def test_an_invoice_that_debits_nothing_gets_no_mandate(self):
		mandates.mandate().insert()
		self.assertFalse(self.saved(self.invoice(None)).get("sepa_mandate"))

	def test_a_mandate_of_another_company_or_customer_is_refused(self):
		for other in (
			mandates.mandate("MDT-2026-0002", company=documents.LONG_COMPANY).insert(),
			mandates.mandate("MDT-2026-0003", customer=OTHER_CUSTOMER).insert(),
		):
			with self.subTest(mandate=other.mandate_reference):
				doc = self.invoice("Muster Lastschrift")
				doc.sepa_mandate = other.name
				self.assertRaises(frappe.ValidationError, self.saved, doc)

	def test_a_disabled_mandate_is_refused(self):
		disabled = mandates.mandate(disabled=1).insert()
		doc = self.invoice("Muster Lastschrift")
		doc.sepa_mandate = disabled.name
		self.assertRaises(frappe.ValidationError, self.saved, doc)

	def test_a_submitted_invoice_keeps_a_mandate_disabled_since(self):
		"""Only saving a draft or submitting it checks the mandate; cancelling or printing a submitted invoice
		does not."""
		mandate = mandates.mandate(disabled=1).insert()
		doc = self.invoice("Muster Lastschrift")
		doc.sepa_mandate = mandate.name
		doc._action = "cancel"
		direct_debit.set_mandate(doc, "validate")
		self.assertEqual(doc.sepa_mandate, mandate.name)

	def test_a_copy_of_the_invoice_keeps_its_mandate(self):
		"""An amendment, a duplicate and the copies of a recurring invoice are made with frappe.copy_doc."""
		mandates.mandate().insert()
		chosen = mandates.mandate("MDT-2026-0002").insert()
		doc = self.invoice("Muster Lastschrift")
		doc.sepa_mandate = chosen.name
		self.assertEqual(frappe.copy_doc(doc).sepa_mandate, chosen.name)
