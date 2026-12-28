"""The payment notice of the print format Rechnung on a site, for a company that collects by SEPA direct debit: the
mode of payment of the Einstellungen Geschäftspost, carried by the terms of a Payment Terms Template into the payment
schedule of an invoice as ERPNext 16 copies it (get_payment_terms in erpnext/controllers/accounts_controller.py)."""

import frappe
from erpnext.controllers.accounts_controller import get_payment_terms
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing
from briefbote.invoice import completeness
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_sales as sales_documents

DEBIT = "SEPA-Lastschrift"
TRANSFER = "Überweisung Muster"
INVOICE = "RE-2026-0101"
FINAL_INVOICE = "RE-2026-0401"
SETTING = "direct_debit_mode_of_payment"
TERMS = {
	"Lastschrift 14 Tage": (DEBIT, 14),
	"Lastschrift 30 Tage": (DEBIT, 30),
	"Überweisung 14 Tage": (TRANSFER, 14),
}
TEMPLATES = {
	"Muster Lastschrift": (("Lastschrift 14 Tage", 100),),
	"Muster Lastschrift in Raten": (("Lastschrift 14 Tage", 50), ("Lastschrift 30 Tage", 50)),
	"Muster gemischt": (("Überweisung 14 Tage", 50), ("Lastschrift 30 Tage", 50)),
}


def make_payment_terms() -> None:
	for mode in (DEBIT, TRANSFER):
		if not frappe.db.exists("Mode of Payment", mode):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": mode, "type": "Bank"}).insert(
				ignore_permissions=True
			)
	for name, (mode, days) in TERMS.items():
		if not frappe.db.exists("Payment Term", name):
			frappe.get_doc(
				{
					"doctype": "Payment Term",
					"payment_term_name": name,
					"invoice_portion": 100,
					"mode_of_payment": mode,
					"due_date_based_on": "Day(s) after invoice date",
					"credit_days": days,
				}
			).insert(ignore_permissions=True)
	for name, rows in TEMPLATES.items():
		if not frappe.db.exists("Payment Terms Template", name):
			template = frappe.new_doc("Payment Terms Template")
			template.template_name = name
			for term, portion in rows:
				mode, days = TERMS[term]
				template.append(
					"terms",
					{
						"payment_term": term,
						"invoice_portion": portion,
						"mode_of_payment": mode,
						"due_date_based_on": "Day(s) after invoice date",
						"credit_days": days,
					},
				)
			template.insert(ignore_permissions=True)


class DirectDebitPrintingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		sales_documents.run()
		make_payment_terms()

	def set_setting(self, value: str | None, company: str = documents.COMPANY) -> None:
		before = frappe.db.get_value("Business Document Settings", company, SETTING)
		frappe.db.set_value("Business Document Settings", company, SETTING, value)
		frappe.clear_document_cache("Business Document Settings", company)

		def restore():
			frappe.db.set_value("Business Document Settings", company, SETTING, before)
			frappe.clear_document_cache("Business Document Settings", company)

		self.addCleanup(restore)

	def invoice(self, template: str | None, name: str = INVOICE):
		"""The invoice with the payment schedule ERPNext makes from the template, as an invoice of a customer with
		those payment terms has it."""
		doc = frappe.get_doc("Sales Invoice", name)
		if template:
			rows = get_payment_terms(template, doc.posting_date, doc.grand_total, doc.base_grand_total)
			doc.set("payment_schedule", [])
			for row in rows:
				doc.append("payment_schedule", row)
			doc.due_date = rows[-1].due_date
		return doc

	def printed(self, doc) -> dict:
		with print_language("de"):
			return printing.briefbote_invoice(doc)

	def test_erpnext_copies_the_mode_of_payment_of_each_term_into_the_payment_schedule(self):
		doc = self.invoice("Muster gemischt")
		self.assertEqual([row.mode_of_payment for row in doc.payment_schedule], [TRANSFER, DEBIT])

	def test_a_debited_invoice_announces_the_debit_instead_of_asking_for_a_transfer(self):
		self.set_setting(DEBIT)
		doc = self.invoice("Muster Lastschrift")
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Den Rechnungsbetrag von {doc.get_formatted('grand_total')} ziehen wir frühestens am "
				f"{printing._date(doc.due_date)} per SEPA-Lastschrift von Ihrem Konto ein. "
				"Bitte überweisen Sie den Betrag nicht."
			],
		)

	def test_debited_instalments_announce_each_debit_and_ask_for_no_transfer(self):
		self.set_setting(DEBIT)
		doc = self.invoice("Muster Lastschrift in Raten")
		first, second = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				"Den Rechnungsbetrag ziehen wir in Raten per SEPA-Lastschrift von Ihrem Konto ein:",
				f"{first.get_formatted('payment_amount', doc)} frühestens am {printing._date(first.due_date)}",
				f"{second.get_formatted('payment_amount', doc)} frühestens am {printing._date(second.due_date)}",
				"Bitte überweisen Sie den Betrag nicht.",
			],
		)

	def test_a_mixed_schedule_asks_to_transfer_only_the_instalment_that_is_not_debited(self):
		self.set_setting(DEBIT)
		doc = self.invoice("Muster gemischt")
		transfer, debit = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Bitte überweisen Sie {transfer.get_formatted('payment_amount', doc)} bis zum "
				f"{printing._date(transfer.due_date)} auf das unten genannte Konto unter Angabe der "
				"Rechnungsnummer.",
				f"Den Betrag von {debit.get_formatted('payment_amount', doc)} ziehen wir frühestens am "
				f"{printing._date(debit.due_date)} per SEPA-Lastschrift von Ihrem Konto ein. "
				"Bitte überweisen Sie diesen Betrag nicht.",
			],
		)

	def test_without_the_setting_the_invoice_asks_for_a_transfer_as_before(self):
		self.set_setting(None)
		doc = self.invoice("Muster gemischt")
		first, second = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				"Bitte überweisen Sie den Betrag in Raten auf das unten genannte Konto unter Angabe der "
				"Rechnungsnummer:",
				f"{first.get_formatted('payment_amount', doc)} bis zum {printing._date(first.due_date)}",
				f"{second.get_formatted('payment_amount', doc)} bis zum {printing._date(second.due_date)}",
			],
		)

	def test_an_invoice_whose_terms_carry_no_debited_mode_asks_for_a_transfer_as_before(self):
		self.set_setting(DEBIT)
		doc = self.invoice(None)
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Bitte überweisen Sie {doc.get_formatted('grand_total')} bis zum {printing._date(doc.due_date)} "
				"auf das unten genannte Konto unter Angabe der Rechnungsnummer."
			],
		)

	def test_the_debit_prints_without_a_bank_account_and_without_the_finding_of_a_missing_one(self):
		self.set_setting(DEBIT, documents.LONG_COMPANY)
		doc = self.invoice("Muster Lastschrift", "HB-2026-0001")
		printed = self.printed(doc)
		self.assertEqual(len(printed["payment"]), 1)
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein", printed["payment"][0])
		with print_language("de"):
			self.assertNotIn(printing.t(completeness.NO_BANK), printed["findings"])

	def test_without_a_bank_account_a_mixed_schedule_announces_the_debit_and_names_the_missing_account(self):
		self.set_setting(DEBIT, documents.LONG_COMPANY)
		printed = self.printed(self.invoice("Muster gemischt", "HB-2026-0001"))
		self.assertEqual(len(printed["payment"]), 1)
		self.assertTrue(printed["payment"][0].startswith("Den Betrag von"))
		with print_language("de"):
			self.assertIn(printing.t(completeness.NO_BANK), printed["findings"])

	def test_a_debited_final_invoice_announces_the_remainder_after_the_advances(self):
		"""The customer owes 11.804,80 €, as the final invoice asks for it by transfer
		(briefbote/tests/test_advance_printing.py)."""
		self.set_setting(DEBIT)
		doc = self.invoice("Muster Lastschrift", FINAL_INVOICE)
		payment = self.printed(doc)["payment"]
		self.assertTrue(payment[0].startswith("Den Rechnungsbetrag von 11.804,80 € ziehen wir frühestens am"))
