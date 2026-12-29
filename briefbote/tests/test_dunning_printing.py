"""The print format Mahnung on a site, for the Dunnings of print_documents_dunning.py: title and text by level, the
deadline, the open invoices, the interest and the lump sum only where they are lawful, a finding instead of a claim
where ERPNext booked more, the base rates of the settings and the check that warns without them."""

from datetime import date
from decimal import Decimal

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import dunning, setup
from briefbote.dunning import interest
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_dunning as dunning_documents
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT
from briefbote.tests.test_direct_debit_printing import DEBIT, SETTING, TRANSFER, make_payment_terms


class DunningPrintingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		dunning_documents.run()

	def letter(self, name: str) -> dict:
		with print_language("de"):
			return dunning.briefbote_dunning(frappe.get_doc("Dunning", name))

	def test_new_settings_hold_the_published_base_rates(self):
		config = frappe.new_doc("Business Document Settings", company=documents.SMALL_COMPANY)
		config.run_method("before_insert")
		self.assertEqual(
			[(row.valid_from, float(row.rate)) for row in config.base_rates],
			[(row.valid_from, float(row.rate)) for row in interest.PUBLISHED],
		)

	def test_a_payment_reminder_asks_for_payment_without_interest_or_fee(self):
		letter = self.letter("MZ-2026-0001")
		self.assertEqual(letter["title"], "Zahlungserinnerung")
		self.assertEqual(letter["findings"], [])
		self.assertEqual([label for label, _amount, _style in letter["totals"]], ["Offene Rechnungen"])
		self.assertIn("bis zum 20.11.2026", letter["text"])
		self.assertIn(
			"Zahlungen, die bis zum 10.11.2026 eingegangen sind, sind berücksichtigt.", letter["closing"]
		)

	def test_a_mahnung_to_a_business_claims_lawful_interest_and_the_lump_sum(self):
		letter = self.letter("MZ-2026-0002")
		self.assertEqual(letter["title"], "Mahnung")
		labels = [label for label, _amount, _style in letter["totals"]]
		self.assertEqual(
			labels,
			[
				"Offene Rechnungen",
				"Verzugszinsen (§ 288 BGB) bis 25.11.2026",
				"Pauschale (§ 288 Abs. 5 BGB)",
				"Gesamtbetrag",
			],
		)
		rows = {row["invoice"]: row for row in letter["rows"]}
		self.assertEqual(rows["RE-2026-0202"]["open"], "1.880,00 €")
		self.assertEqual(rows["RE-2026-0202"]["paid"], "500,00 €")
		self.assertEqual(rows["RE-2026-0201"]["days"], "191")

	def test_a_mahnung_to_a_consumer_claims_no_lump_sum(self):
		labels = [label for label, _amount, _style in self.letter("MZ-2026-0003")["totals"]]
		self.assertNotIn("Pauschale (§ 288 Abs. 5 BGB)", labels)
		self.assertIn("Verzugszinsen (§ 288 BGB) bis 25.11.2026", labels)

	def test_interest_above_the_lawful_maximum_prints_a_finding_and_no_claim(self):
		letter = self.letter("MZ-2026-0005")
		self.assertEqual(letter["title"], "2. Mahnung")
		self.assertEqual(len(letter["findings"]), 1)
		self.assertIn("übersteigen", letter["findings"][0])
		self.assertEqual([label for label, _amount, _style in letter["totals"]], ["Offene Rechnungen"])
		self.assertEqual((letter["text"], letter["bank"]), ("", ""))

	def test_a_draft_or_cancelled_dunning_asks_for_nothing(self):
		for docstatus in (0, 2):
			with self.subTest(docstatus=docstatus), print_language("de"):
				doc = frappe.get_doc("Dunning", "MZ-2026-0002")
				doc.docstatus = docstatus
				found = dunning.briefbote_dunning(doc)
				self.assertEqual((found["text"], found["bank"]), ("", ""))

	def test_the_findings_say_that_the_letter_claims_nothing(self):
		letter = self.letter("MZ-2026-0005")
		self.assertEqual(
			letter["findings_title"], "Dieses Schreiben fordert nichts, bis Folgendes geklärt ist:"
		)

	def test_a_letter_without_an_account_to_pay_to_claims_nothing(self):
		letter = self.letter("MZ-2026-0008")
		self.assertEqual(
			letter["findings"],
			[
				"In den Einstellungen Geschäftspost ist kein Bankkonto gewählt; die Bitte um Überweisung kann nicht sagen, wohin."
			],
		)
		self.assertEqual((letter["text"], letter["bank"]), ("", ""))

	def test_the_last_level_reads_as_the_final_reminder(self):
		self.assertEqual(self.letter("MZ-2026-0006")["title"], "Letzte Mahnung")

	def test_the_check_warns_where_no_base_rate_covers_today(self):
		frappe.db.delete("Business Document Base Rate", {"parent": documents.SMALL_COMPANY})
		messages = [finding["message"] for finding in setup.check(documents.SMALL_COMPANY)]
		self.assertTrue(any("base rate" in message for message in messages), messages)

	def test_the_print_format_renders_in_german_and_loads_nothing(self):
		with print_language("de"):
			html = frappe.get_print("Dunning", "MZ-2026-0002", "Mahnung", no_letterhead=0)
		self.assertIn("Mahnung MZ-2026-0002", html)
		self.assertNotIn("Rechnungsnummer", html)
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])


class ConsumerDefaultTest(IntegrationTestCase):
	"""Whether the 30 days of § 286 Abs. 3 BGB count against a consumer is decided per invoice, as the print format
	Rechnung decides whether the invoice points them out: not for an invoice collected entirely by SEPA direct debit.
	RE-2026-0204 of the consumer is due on 17.08.2026; the 30 days put it in default from 17.09.2026, the reminder
	MZ-2026-0004 of 01.10.2026 from 02.10.2026."""

	CONSUMER_INVOICE = "RE-2026-0204"
	CONSUMER_DUNNING = "MZ-2026-0003"
	DUE = date(2026, 8, 17)
	BY_DAYS = date(2026, 9, 17)
	BY_REMINDER = date(2026, 10, 2)

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		dunning_documents.run()
		make_payment_terms()

	def setUp(self):
		before = frappe.db.get_value("Business Document Settings", documents.COMPANY, SETTING)
		frappe.db.set_value("Business Document Settings", documents.COMPANY, SETTING, DEBIT)
		frappe.clear_document_cache("Business Document Settings", documents.COMPANY)

		def restore():
			frappe.db.set_value("Business Document Settings", documents.COMPANY, SETTING, before)
			frappe.clear_document_cache("Business Document Settings", documents.COMPANY)

		self.addCleanup(restore)

	def pay_by(self, invoice: str, mode: str) -> None:
		"""Give the invoice a payment schedule of one instalment in the mode of payment."""
		doc = frappe.get_doc("Sales Invoice", invoice)
		name = f"{invoice}-schedule-test"
		frappe.get_doc(
			{
				"doctype": "Payment Schedule",
				"name": name,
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
		self.addCleanup(frappe.db.delete, "Payment Schedule", {"name": name})

	def lawful(self, start: date, end: date) -> Decimal:
		amount = Decimal(
			str(frappe.db.get_value("Sales Invoice", self.CONSUMER_INVOICE, "outstanding_amount"))
		)
		return interest.lawful(amount, start, end, interest.PUBLISHED, True).quantize(Decimal("0.01"))

	def letter(
		self, name: str, posting_date: date | None = None, total_interest: Decimal | None = None
	) -> dict:
		"""The letter of the Dunning, dated and with the interest booked as given."""
		doc = frappe.get_doc("Dunning", name)
		if posting_date:
			doc.posting_date = posting_date
		if total_interest is not None:
			doc.total_interest = total_interest
		with print_language("de"):
			return dunning.briefbote_dunning(doc)

	def claims_interest(self, letter: dict) -> bool:
		return any(label.startswith("Verzugszinsen") for label, _amount, _style in letter["totals"])

	def test_a_debited_invoice_puts_a_consumer_in_no_default_by_the_30_days(self):
		"""Dated before the reminder, the Mahnung has no default to count interest from."""
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		letter = self.letter(self.CONSUMER_DUNNING, date(2026, 9, 30), Decimal("0.01"))
		self.assertFalse(self.claims_interest(letter))
		self.assertEqual(len(letter["findings"]), 1)
		self.assertIn("übersteigen", letter["findings"][0])

	def test_a_debited_invoice_puts_a_consumer_in_default_from_the_earlier_reminder(self):
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		posted = dunning_documents.TODAY
		from_reminder = self.letter(
			self.CONSUMER_DUNNING, total_interest=self.lawful(self.BY_REMINDER, posted)
		)
		from_days = self.letter(self.CONSUMER_DUNNING, total_interest=self.lawful(self.BY_DAYS, posted))
		self.assertTrue(self.claims_interest(from_reminder))
		self.assertFalse(self.claims_interest(from_days))
		self.assertIn("übersteigen", from_days["findings"][0])

	def test_an_invoice_to_be_transferred_puts_a_consumer_in_default_by_the_30_days_as_before(self):
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		before_reminder = self.letter(self.CONSUMER_DUNNING, date(2026, 9, 30), Decimal("0.01"))
		from_days = self.letter(
			self.CONSUMER_DUNNING, total_interest=self.lawful(self.BY_DAYS, dunning_documents.TODAY)
		)
		self.assertTrue(self.claims_interest(before_reminder))
		self.assertTrue(self.claims_interest(from_days))

	def test_a_debited_invoice_of_a_business_counts_the_30_days_as_before(self):
		"""The 30 days need no notice against a business."""
		before = self.letter("MZ-2026-0002")
		for invoice in ("RE-2026-0201", "RE-2026-0202", "RE-2026-0203"):
			self.pay_by(invoice, DEBIT)
		self.assertEqual(self.letter("MZ-2026-0002"), before)
		self.assertTrue(self.claims_interest(before))
