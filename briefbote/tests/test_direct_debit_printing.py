"""The payment notice of the print format Rechnung on a site, for a company that collects by SEPA direct debit: a mode
of payment Forderungsbote marks as collected by SEPA direct debit, carried by the terms of a Payment Terms Template into
the payment schedule of an invoice as ERPNext 16 copies it (get_payment_terms in
erpnext/controllers/accounts_controller.py), the creditor identifier of the company and the mandates of the customer,
all kept by Forderungsbote. CI installs Forderungsbote before these tests; without it no invoice announces a debit."""

from unittest.mock import patch

import frappe
from erpnext.controllers.accounts_controller import get_payment_terms
from frappe.model.docstatus import DocStatus
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing
from briefbote.invoice import completeness, document, sepa
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_sales as sales_documents
from briefbote.tests import sepa_mandates as mandates

DEBIT = "SEPA-Lastschrift"
TRANSFER = "Überweisung Muster"
INVOICE = "RE-2026-0101"
FINAL_INVOICE = "RE-2026-0401"
# An invoice of the company to a customer of type Individual.
CONSUMER_INVOICE = "RE-2026-0112"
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


class DirectDebitCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		sales_documents.run()
		make_payment_terms()

	def collect(self, mode: str = DEBIT) -> None:
		"""Forderungsbote marks the mode of payment as collected by SEPA direct debit, for this test."""
		mandates.set_direct_debit(mode, True)
		self.addCleanup(mandates.set_direct_debit, mode, False)

	def identify(self, identifier: str | None, company: str = documents.COMPANY) -> None:
		"""The creditor identifier of the company in Forderungsbote, for this test."""
		before = frappe.db.get_value("Company", company, mandates.CREDITOR_FIELD)
		mandates.set_creditor_identifier(company, identifier)
		self.addCleanup(mandates.set_creditor_identifier, company, before)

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

	def in_state(self, doc, docstatus: int):
		"""The invoice printed as a draft (0) or as cancelled (2)."""
		doc.docstatus = DocStatus(docstatus)
		return doc


class DirectDebitPrintingTest(DirectDebitCase):
	def test_erpnext_copies_the_mode_of_payment_of_each_term_into_the_payment_schedule(self):
		doc = self.invoice("Muster gemischt")
		self.assertEqual([row.mode_of_payment for row in doc.payment_schedule], [TRANSFER, DEBIT])

	def test_a_debited_invoice_announces_the_debit_instead_of_asking_for_a_transfer(self):
		self.collect()
		doc = self.invoice("Muster Lastschrift")
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Den Rechnungsbetrag von {doc.get_formatted('grand_total')} ziehen wir zum Fälligkeitstag "
				f"{printing._date(doc.due_date)} per SEPA-Lastschrift von Ihrem Konto ein. "
				"Bitte überweisen Sie den Betrag nicht."
			],
		)

	def test_debited_instalments_announce_each_debit_and_ask_for_no_transfer(self):
		self.collect()
		doc = self.invoice("Muster Lastschrift in Raten")
		first, second = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				"Den Rechnungsbetrag ziehen wir in Raten per SEPA-Lastschrift von Ihrem Konto ein:",
				f"{first.get_formatted('payment_amount', doc)} zum Fälligkeitstag {printing._date(first.due_date)}",
				f"{second.get_formatted('payment_amount', doc)} zum Fälligkeitstag {printing._date(second.due_date)}",
				"Bitte überweisen Sie den Betrag nicht.",
			],
		)

	def test_a_mixed_schedule_asks_to_transfer_only_the_instalment_that_is_not_debited(self):
		self.collect()
		doc = self.invoice("Muster gemischt")
		transfer, debit = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Bitte überweisen Sie {transfer.get_formatted('payment_amount', doc)} bis zum "
				f"{printing._date(transfer.due_date)} auf das unten genannte Konto unter Angabe der "
				"Rechnungsnummer.",
				f"Den Betrag von {debit.get_formatted('payment_amount', doc)} ziehen wir zum Fälligkeitstag "
				f"{printing._date(debit.due_date)} per SEPA-Lastschrift von Ihrem Konto ein. "
				"Bitte überweisen Sie diesen Betrag nicht.",
			],
		)

	def test_a_mode_of_payment_not_marked_as_direct_debit_asks_for_a_transfer(self):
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
		self.collect()
		doc = self.invoice(None)
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				f"Bitte überweisen Sie {doc.get_formatted('grand_total')} bis zum {printing._date(doc.due_date)} "
				"auf das unten genannte Konto unter Angabe der Rechnungsnummer."
			],
		)

	def test_the_debit_prints_without_a_bank_account_and_without_the_finding_of_a_missing_one(self):
		self.collect()
		doc = self.invoice("Muster Lastschrift", "HB-2026-0001")
		printed = self.printed(doc)
		self.assertEqual(len(printed["payment"]), 1)
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein", printed["payment"][0])
		with print_language("de"):
			self.assertNotIn(printing.t(completeness.NO_BANK), printed["findings"])

	def test_without_a_bank_account_a_mixed_schedule_announces_the_debit_and_names_the_missing_account(self):
		self.collect()
		printed = self.printed(self.invoice("Muster gemischt", "HB-2026-0001"))
		self.assertEqual(len(printed["payment"]), 1)
		self.assertTrue(printed["payment"][0].startswith("Den Betrag von"))
		with print_language("de"):
			self.assertIn(printing.t(completeness.NO_BANK), printed["findings"])

	def test_without_a_bank_account_a_draft_names_the_missing_account_and_a_cancelled_invoice_not(self):
		self.collect()
		submitted = self.printed(self.invoice("Muster gemischt", "HB-2026-0001"))
		draft = self.printed(self.in_state(self.invoice("Muster gemischt", "HB-2026-0001"), 0))
		cancelled = self.printed(self.in_state(self.invoice("Muster gemischt", "HB-2026-0001"), 2))
		self.assertEqual(draft["payment"], submitted["payment"])
		self.assertEqual(cancelled["payment"], [])
		with print_language("de"):
			self.assertIn(printing.t(completeness.NO_BANK), draft["findings"])
			self.assertNotIn(printing.t(completeness.NO_BANK), cancelled["findings"])

	def tells_default(self, template: str | None) -> bool:
		"""Whether the consumer invoice with the payment schedule of the template points out the default of
		§ 286 Abs. 3 BGB, decided as for a draft; a submitted invoice prints what it stored on submitting."""
		printed = self.printed(self.in_state(self.invoice(template, CONSUMER_INVOICE), 0))
		with print_language("de"):
			return printing.t(document.CONSUMER_DEFAULT) in printed["notices"]

	def test_a_consumer_invoice_collected_entirely_by_direct_debit_points_out_no_default(self):
		self.collect()
		for template in ("Muster Lastschrift", "Muster Lastschrift in Raten"):
			with self.subTest(template=template):
				self.assertFalse(self.tells_default(template))

	def test_a_consumer_invoice_to_be_paid_by_transfer_points_out_the_default(self):
		self.collect()
		self.assertTrue(self.tells_default(None))

	def test_a_consumer_invoice_with_one_instalment_transferred_and_one_debited_points_out_the_default(self):
		self.collect()
		self.assertTrue(self.tells_default("Muster gemischt"))

	def told(self, doc) -> bool:
		with print_language("de"):
			return printing.t(document.CONSUMER_DEFAULT) in self.printed(doc)["notices"]

	def test_a_submitted_invoice_prints_the_notice_it_stored_even_once_its_mode_is_marked_for_debit(self):
		"""Submitted while its mode of payment was not yet marked, it stored the notice; Forderungsbote counts the 30
		days by that answer, so the paper sent later carries the notice too."""
		doc = self.invoice("Muster Lastschrift", CONSUMER_INVOICE)
		doc.set(printing.CONSUMER_NOTICE_FIELD, 1)
		self.collect()
		self.assertTrue(self.told(doc))

	def test_a_submitted_invoice_that_stored_no_notice_prints_none_whatever_the_rule_says_today(self):
		doc = self.invoice(None, CONSUMER_INVOICE)
		doc.set(printing.CONSUMER_NOTICE_FIELD, 0)
		self.assertFalse(self.told(doc))

	def test_a_draft_decides_the_notice_by_the_rule_as_it_reads_today(self):
		doc = self.in_state(self.invoice("Muster Lastschrift", CONSUMER_INVOICE), 0)
		doc.set(printing.CONSUMER_NOTICE_FIELD, 1)
		self.collect()
		self.assertFalse(self.told(doc))
		doc = self.in_state(self.invoice(None, CONSUMER_INVOICE), 0)
		doc.set(printing.CONSUMER_NOTICE_FIELD, 0)
		self.assertTrue(self.told(doc))

	def test_a_debited_final_invoice_announces_the_remainder_after_the_advances(self):
		"""The customer owes 11.804,80 €, as the final invoice asks for it by transfer
		(briefbote/tests/test_advance_printing.py)."""
		self.collect()
		doc = self.invoice("Muster Lastschrift", FINAL_INVOICE)
		payment = self.printed(doc)["payment"]
		self.assertTrue(
			payment[0].startswith("Den Rechnungsbetrag von 11.804,80 € ziehen wir zum Fälligkeitstag")
		)


class MandatePrintingTest(DirectDebitCase):
	"""The announcement under the mandate of the customer, with the creditor identifier of the company."""

	def setUp(self):
		mandates.remove_mandates()
		self.addCleanup(mandates.remove_mandates)
		self.collect()
		self.identify(mandates.CREDITOR_IDENTIFIER)

	def naming(self, template: str | None, mandate):
		"""The invoice with the payment schedule of the template, naming the mandate."""
		doc = self.invoice(template)
		doc.sepa_mandate = mandate.name
		return doc

	def findings(self, printed: dict) -> list[str]:
		with print_language("de"):
			return [
				text
				for text in (completeness.NO_CREDITOR_IDENTIFIER, completeness.NO_MANDATE)
				if printing.t(text) in printed["findings"]
			]

	def test_one_debited_instalment_names_scheme_mandate_identifier_masked_iban_and_due_date(self):
		mandate = mandates.mandate().insert()
		doc = self.naming("Muster Lastschrift", mandate)
		printed = self.printed(doc)
		self.assertEqual(
			printed["payment"],
			[
				f"Den Betrag von {doc.get_formatted('grand_total')} ziehen wir mittels SEPA-Basislastschrift "
				"zum Mandat MDT-2026-0001, Gläubiger-Identifikationsnummer DE98ZZZ09999999999, von Ihrem Konto "
				f"IBAN DE65 XXXX XXXX XXXX XX30 00 zum Fälligkeitstag {printing._date(doc.due_date)} ein. "
				"Bitte überweisen Sie den Betrag nicht."
			],
		)
		self.assertEqual(self.findings(printed), [])

	def test_a_b2b_mandate_prints_the_firmenlastschrift(self):
		mandate = mandates.mandate(scheme=sepa.B2B).insert()
		(line,) = self.printed(self.naming("Muster Lastschrift", mandate))["payment"]
		self.assertIn("ziehen wir mittels SEPA-Firmenlastschrift zum Mandat MDT-2026-0001,", line)

	def test_debited_instalments_name_the_mandate_before_them(self):
		doc = self.naming("Muster Lastschrift in Raten", mandates.mandate().insert())
		first, second = doc.payment_schedule
		self.assertEqual(
			self.printed(doc)["payment"],
			[
				"Den Rechnungsbetrag ziehen wir in Raten mittels SEPA-Basislastschrift zum Mandat MDT-2026-0001, "
				"Gläubiger-Identifikationsnummer DE98ZZZ09999999999, von Ihrem Konto IBAN "
				"DE65 XXXX XXXX XXXX XX30 00 ein:",
				f"{first.get_formatted('payment_amount', doc)} zum Fälligkeitstag {printing._date(first.due_date)}",
				f"{second.get_formatted('payment_amount', doc)} zum Fälligkeitstag {printing._date(second.due_date)}",
				"Bitte überweisen Sie den Betrag nicht.",
			],
		)

	def test_a_mixed_schedule_names_the_mandate_of_the_debited_instalment(self):
		doc = self.naming("Muster gemischt", mandates.mandate().insert())
		transfer, debit = doc.payment_schedule
		payment = self.printed(doc)["payment"]
		self.assertTrue(
			payment[0].startswith(f"Bitte überweisen Sie {transfer.get_formatted('payment_amount', doc)}")
		)
		self.assertEqual(
			payment[1],
			f"Den Betrag von {debit.get_formatted('payment_amount', doc)} ziehen wir mittels "
			"SEPA-Basislastschrift zum Mandat MDT-2026-0001, Gläubiger-Identifikationsnummer "
			"DE98ZZZ09999999999, von Ihrem Konto IBAN DE65 XXXX XXXX XXXX XX30 00 zum Fälligkeitstag "
			f"{printing._date(debit.due_date)} ein. Bitte überweisen Sie diesen Betrag nicht.",
		)

	def test_without_the_identifier_the_debit_prints_as_before_and_names_what_is_missing(self):
		mandate = mandates.mandate().insert()
		self.identify(None)
		doc = self.naming("Muster Lastschrift", mandate)
		printed = self.printed(doc)
		self.assertTrue(printed["payment"][0].startswith("Den Rechnungsbetrag von"))
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein.", printed["payment"][0])
		self.assertEqual(self.findings(printed), [completeness.NO_CREDITOR_IDENTIFIER])

	def test_an_invoice_that_names_no_mandate_prints_the_debit_as_before_and_names_what_is_missing(self):
		"""The customer may have mandates; the invoice prints the one it names, and names none here."""
		mandates.mandate().insert()
		mandates.mandate("MDT-2026-0002").insert()
		printed = self.printed(self.invoice("Muster Lastschrift"))
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein.", printed["payment"][0])
		self.assertEqual(self.findings(printed), [completeness.NO_MANDATE])

	def test_a_draft_announces_the_debit_under_its_mandate_as_the_invoice_will(self):
		mandate = mandates.mandate().insert()
		submitted = self.printed(self.naming("Muster Lastschrift", mandate))
		draft = self.printed(self.in_state(self.naming("Muster Lastschrift", mandate), 0))
		self.assertEqual(draft["payment"], submitted["payment"])
		self.assertIn("mittels SEPA-Basislastschrift zum Mandat MDT-2026-0001,", draft["payment"][0])
		self.assertEqual(self.findings(draft), [])

	def test_a_draft_that_names_no_mandate_announces_the_debit_and_names_what_is_missing(self):
		"""A cancelled invoice announces no debit and so needs no mandate."""
		mandates.mandate().insert()
		mandates.mandate("MDT-2026-0002").insert()
		draft = self.printed(self.in_state(self.invoice("Muster Lastschrift"), 0))
		cancelled = self.printed(self.in_state(self.invoice("Muster Lastschrift"), 2))
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein.", draft["payment"][0])
		self.assertEqual(self.findings(draft), [completeness.NO_MANDATE])
		self.assertEqual((cancelled["payment"], self.findings(cancelled)), ([], []))

	def test_a_draft_without_the_identifier_announces_the_debit_and_names_what_is_missing(self):
		"""A cancelled invoice announces no debit and so needs no identifier."""
		mandate = mandates.mandate().insert()
		self.identify(None)
		draft = self.printed(self.in_state(self.naming("Muster Lastschrift", mandate), 0))
		cancelled = self.printed(self.in_state(self.naming("Muster Lastschrift", mandate), 2))
		self.assertIn("per SEPA-Lastschrift von Ihrem Konto ein.", draft["payment"][0])
		self.assertEqual(self.findings(draft), [completeness.NO_CREDITOR_IDENTIFIER])
		self.assertEqual((cancelled["payment"], self.findings(cancelled)), ([], []))

	def test_an_invoice_that_debits_nothing_needs_neither(self):
		self.identify(None)
		self.assertEqual(self.findings(self.printed(self.invoice(None))), [])

	def test_the_invoice_prints_the_mandate_it_names_among_several(self):
		mandates.mandate(is_default=1).insert()
		chosen = mandates.mandate("MDT-2026-0002", scheme=sepa.B2B).insert()
		(line,) = self.printed(self.naming("Muster Lastschrift", chosen))["payment"]
		self.assertIn("mittels SEPA-Firmenlastschrift zum Mandat MDT-2026-0002,", line)
		self.assertIn(f"von Ihrem Konto IBAN {mandates.MASKED_IBAN} zum Fälligkeitstag", line)

	def test_a_submitted_invoice_prints_its_mandate_after_it_was_disabled(self):
		"""The printout of a submitted invoice stays the document that was sent."""
		mandate = mandates.mandate().insert()
		doc = self.naming("Muster Lastschrift", mandate)
		frappe.db.set_value(mandates.DOCTYPE, mandate.name, "disabled", 1)
		printed = self.printed(doc)
		self.assertIn("zum Mandat MDT-2026-0001,", printed["payment"][0])
		self.assertEqual(self.findings(printed), [])


class WithoutForderungsboteTest(DirectDebitCase):
	"""A site with the print app alone: no mode of payment is collected by direct debit, so every invoice asks for a
	transfer and names nothing of a mandate. CI checks the same on a site without Forderungsbote
	(briefbote/tests/without_forderungsbote.py)."""

	def setUp(self):
		self.collect()
		self.identify(mandates.CREDITOR_IDENTIFIER)
		absent = patch("briefbote.briefbote.receivables.installed", return_value=False)
		absent.start()
		self.addCleanup(absent.stop)

	def test_a_schedule_of_a_mode_marked_as_direct_debit_asks_for_a_transfer(self):
		doc = self.invoice("Muster Lastschrift")
		printed = self.printed(doc)
		self.assertEqual(
			printed["payment"],
			[
				f"Bitte überweisen Sie {doc.get_formatted('grand_total')} bis zum {printing._date(doc.due_date)} "
				"auf das unten genannte Konto unter Angabe der Rechnungsnummer."
			],
		)
		with print_language("de"):
			for text in (completeness.NO_CREDITOR_IDENTIFIER, completeness.NO_MANDATE):
				self.assertNotIn(printing.t(text), printed["findings"])

	def test_a_consumer_invoice_points_out_the_default_as_one_to_be_transferred(self):
		printed = self.printed(self.in_state(self.invoice("Muster Lastschrift", CONSUMER_INVOICE), 0))
		with print_language("de"):
			self.assertIn(printing.t(document.CONSUMER_DEFAULT), printed["notices"])
