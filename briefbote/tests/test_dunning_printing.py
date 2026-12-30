"""The print format Mahnung on a site with Forderungsbote, for the Dunnings of print_documents_dunning.py: the title of
the Dunning Type, the payment deadline, the letter text and the charges and interest periods each Dunning carries, a
finding instead of a claim where the letter cannot claim, and the answer to Forderungsbote whether an invoice told its
consumer of the 30 days of § 286 Abs. 3 BGB."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import dunning, setup
from briefbote.dunning import letter
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_dunning as dunning_documents
from briefbote.tests import sepa_mandates as mandates
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT
from briefbote.tests.test_direct_debit_printing import DEBIT, TRANSFER, make_payment_terms

SAVEPOINT = "briefbote_dunning_test"


def within_test(case: IntegrationTestCase) -> None:
	"""What the test writes is rolled back when it ends; the documents of its class stay until the class ends."""
	frappe.db.savepoint(SAVEPOINT)
	case.addCleanup(frappe.db.rollback, save_point=SAVEPOINT)


def german(text: str, *values) -> str:
	with print_language("de"):
		return frappe._(text, context="Briefbote").format(*values)


class DunningPrintingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		dunning_documents.run()

	def setUp(self):
		within_test(self)

	def letter(self, name: str, **changes) -> dict:
		doc = frappe.get_doc("Dunning", name)
		doc.update(changes)
		with print_language("de"):
			return dunning.briefbote_dunning(doc)

	def labels(self, letter_: dict) -> list[str]:
		return [label for label, _amount, _style in letter_["totals"]]

	def test_a_payment_reminder_prints_the_title_deadline_and_text_of_its_level(self):
		found = self.letter("MZ-2026-0001")
		self.assertEqual(found["title"], "Zahlungserinnerung")
		self.assertEqual(found["findings"], [])
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])
		self.assertIn(("Zahlungsfrist", "24.11.2026"), found["info"])
		self.assertIn("Sehr geehrte Damen und Herren,", found["text"])
		self.assertIn("bis zum 24.11.2026", found["text"])
		self.assertIn("Mit freundlichen Grüßen", found["closing_text"])
		self.assertEqual(found["periods"], [])

	def test_a_dunning_letter_prints_the_interest_fee_and_periods_its_dunning_carries(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0002")
		found = self.letter("MZ-2026-0002")
		self.assertEqual(found["title"], "1. Mahnung")
		self.assertEqual(
			found["totals"],
			[
				("Offene Rechnungen", frappe.format(doc.total_outstanding, dunning.CURRENCY, doc), "sum"),
				(
					"Verzugszinsen (§ 288 BGB) bis 25.11.2026",
					frappe.format(doc.total_interest, dunning.CURRENCY, doc),
					"",
				),
				("Pauschale (§ 288 Abs. 5 BGB)", "40,00 €", ""),
				("Gesamtbetrag", frappe.format(doc.grand_total, dunning.CURRENCY, doc), "total"),
			],
		)
		self.assertEqual(
			[(row["invoice"], row["from"], row["to"], row["amount"]) for row in found["periods"]],
			[
				(
					row.sales_invoice,
					frappe.utils.formatdate(row.from_date),
					frappe.utils.formatdate(row.to_date),
					frappe.format(row.amount, dunning.CURRENCY, doc),
				)
				for row in doc.interest_periods
			],
		)
		self.assertEqual(
			[(row["from"], row["to"]) for row in found["periods"][:2]],
			[("18.06.2026", "30.06.2026"), ("01.07.2026", "25.11.2026")],
		)
		self.assertEqual(found["periods"][0]["rate"], "10,27 %")
		self.assertIn("Basiszinssatz § 247 BGB zuzüglich 9 Prozentpunkte", found["basis"])
		self.assertIn(("Zahlungsfrist", "09.12.2026"), found["info"])
		rows = {row["invoice"]: row for row in found["rows"]}
		self.assertEqual(rows["RE-2026-0202"]["open"], "1.880,00 €")
		self.assertEqual(rows["RE-2026-0202"]["paid"], "500,00 €")
		self.assertEqual(rows["RE-2026-0201"]["days"], "191")

	def test_a_dunning_letter_to_a_consumer_prints_interest_and_no_flat_sum(self):
		found = self.letter("MZ-2026-0003")
		self.assertEqual(found["title"], "1. Mahnung (Verbraucher)")
		self.assertNotIn("Pauschale (§ 288 Abs. 5 BGB)", self.labels(found))
		self.assertIn("Verzugszinsen (§ 288 BGB) bis 25.11.2026", self.labels(found))
		self.assertIn("zuzüglich 5 Prozentpunkte", found["basis"])

	def test_a_carried_period_names_the_earlier_dunning_instead_of_its_days(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0002")
		doc.append(
			"interest_periods",
			{
				"sales_invoice": "RE-2026-0203",
				"from_date": date(2026, 11, 10),
				"to_date": date(2026, 11, 10),
				"days": 0,
				"amount": 3.5,
				"carried_from": "MZ-2026-0001",
			},
		)
		with print_language("de"):
			found = dunning.briefbote_dunning(doc)
		self.assertEqual(
			found["periods"][-1]["carried"],
			"Offene Zinsen und Gebühr der Mahnung MZ-2026-0001 vom\u00a010.11.2026",
		)
		self.assertEqual(found["periods"][-1]["amount"], "3,50 €")

	def test_a_dunning_type_that_is_no_level_claims_nothing(self):
		found = self.letter("MZ-2026-0005")
		self.assertEqual(found["title"], "Mahnung mit Zinssatz")
		self.assertEqual(found["findings"], [german(letter.NOT_A_LEVEL, "Mahnung mit Zinssatz - BSP")])
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])
		self.assertEqual((found["text"], found["bank"], found["periods"]), ("", "", []))
		self.assertNotIn("Zahlungsfrist", dict(found["info"]))

	def test_interest_forderungsbote_cannot_compute_is_a_finding_with_its_reason(self):
		found = self.letter("MZ-2026-0002", docstatus=0, interest_problem="Kein Satz für den 01.07.2027.")
		self.assertEqual(
			found["findings"], [german(letter.INTEREST_UNKNOWN, "Kein Satz für den 01.07.2027.")]
		)
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])

	def test_a_dunning_without_letter_text_names_its_dunning_type(self):
		found = self.letter("MZ-2026-0002", body_text="<p></p>")
		self.assertEqual(found["findings"], [german(letter.NO_TEXT, "1. Mahnung - BSP")])
		self.assertEqual((found["text"], found["bank"]), ("", ""))

	def test_without_forderungsbote_a_dunning_claims_nothing(self):
		with patch("briefbote.briefbote.receivables.installed", return_value=False):
			found = self.letter("MZ-2026-0002")
		self.assertEqual(found["findings"], [german(letter.NO_RECEIVABLES)])
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])
		self.assertEqual((found["text"], found["bank"], found["periods"]), ("", "", []))

	def test_a_draft_or_cancelled_dunning_asks_for_nothing(self):
		for docstatus in (0, 2):
			with self.subTest(docstatus=docstatus):
				found = self.letter("MZ-2026-0002", docstatus=docstatus)
				self.assertEqual((found["text"], found["bank"], found["closing_text"]), ("", "", ""))

	def test_the_findings_say_that_the_letter_claims_nothing(self):
		self.assertEqual(
			self.letter("MZ-2026-0005")["findings_title"],
			"Dieses Schreiben fordert nichts, bis Folgendes geklärt ist:",
		)

	def test_a_letter_without_an_account_to_pay_to_claims_nothing(self):
		found = self.letter("MZ-2026-0008")
		self.assertEqual(found["findings"], [german(letter.NO_BANK)])
		self.assertEqual((found["text"], found["bank"]), ("", ""))

	def test_waived_charges_print_no_interest_and_no_fee(self):
		found = self.letter("MZ-2026-0006")
		self.assertEqual(found["title"], "2. Mahnung")
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])

	def test_an_english_letter_prints_the_english_text_of_its_level(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0007")
		with print_language("en"):
			found = dunning.briefbote_dunning(doc)
		self.assertIn("Dear Sir or Madam,", found["text"])
		self.assertIn(("Payment Deadline", "09.12.2026"), found["info"])

	def test_the_check_names_a_level_without_text_and_a_dunning_type_without_level(self):
		frappe.db.delete("Dunning Letter Text", {"parent": "2. Mahnung - BSP"})
		messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertTrue(any("2. Mahnung - BSP" in message for message in messages), messages)
		self.assertTrue(any("Mahnung mit Zinssatz - BSP" in message for message in messages), messages)

	def test_the_print_format_renders_in_german_and_loads_nothing(self):
		with print_language("de"):
			html = frappe.get_print("Dunning", "MZ-2026-0002", "Mahnung", no_letterhead=0)
		self.assertIn("1. Mahnung MZ-2026-0002", html)
		self.assertIn("Berechnung der Verzugszinsen", html)
		self.assertNotIn("Rechnungsnummer", html)
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])


class ConsumerDefaultNoticeTest(IntegrationTestCase):
	"""Forderungsbote asks through its hook forderungsbote_consumer_default_notice whether an invoice pointed a consumer
	to default 30 days after due date and receipt; Briefbote answers by the rule the print format Rechnung prints the
	notice by: a consumer with an instalment to transfer himself, never on an invoice collected entirely by SEPA direct
	debit, and only where Rechnung is the default print format of the Sales Invoice."""

	CONSUMER_INVOICE = "RE-2026-0204"
	BUSINESS_INVOICE = "RE-2026-0201"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		dunning_documents.run()
		make_payment_terms()

	def setUp(self):
		within_test(self)
		mandates.set_direct_debit(DEBIT, True)

	def pay_by(self, invoice: str, mode: str) -> None:
		"""Give the invoice a payment schedule of one instalment in the mode of payment."""
		doc = frappe.get_doc("Sales Invoice", invoice)
		frappe.get_doc(
			{
				"doctype": "Payment Schedule",
				"name": f"{invoice}-schedule-test",
				"parent": invoice,
				"parenttype": "Sales Invoice",
				"parentfield": "payment_schedule",
				"idx": 1,
				"docstatus": 1,
				"due_date": doc.due_date,
				"invoice_portion": 100,
				"payment_amount": doc.grand_total,
				"outstanding": doc.outstanding_amount,
				"mode_of_payment": mode,
			}
		).db_insert()

	def test_briefbote_answers_the_hook_of_forderungsbote(self):
		self.assertIn(
			"briefbote.briefbote.dunning.consumer_default_notice",
			frappe.get_hooks("forderungsbote_consumer_default_notice"),
		)

	def test_an_invoice_to_be_transferred_told_its_consumer(self):
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		self.assertTrue(dunning.consumer_default_notice(self.CONSUMER_INVOICE))

	def test_an_invoice_collected_entirely_by_direct_debit_told_its_consumer_nothing(self):
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		self.assertFalse(dunning.consumer_default_notice(self.CONSUMER_INVOICE))

	def test_an_invoice_to_a_business_told_no_consumer(self):
		self.pay_by(self.BUSINESS_INVOICE, TRANSFER)
		self.assertFalse(dunning.consumer_default_notice(self.BUSINESS_INVOICE))

	def test_a_customer_forderungsbote_marks_as_consumer_is_one_whatever_its_type(self):
		self.pay_by(self.BUSINESS_INVOICE, TRANSFER)
		customer = frappe.db.get_value("Sales Invoice", self.BUSINESS_INVOICE, "customer")
		frappe.db.set_value("Customer", customer, "consumer", 1)
		frappe.clear_document_cache("Customer", customer)
		self.addCleanup(frappe.clear_document_cache, "Customer", customer)
		self.assertTrue(dunning.consumer_default_notice(self.BUSINESS_INVOICE))

	def test_without_rechnung_as_the_default_print_format_no_invoice_told_anything(self):
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		self.assertTrue(dunning.printed_by_rechnung())
		with patch.object(dunning, "printed_by_rechnung", return_value=False):
			self.assertFalse(dunning.consumer_default_notice(self.CONSUMER_INVOICE))

	def test_an_invoice_that_does_not_exist_told_nothing(self):
		self.assertFalse(dunning.consumer_default_notice("RE-GIBT-ES-NICHT"))
