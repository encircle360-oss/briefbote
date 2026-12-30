"""The print format Mahnung on a site with Forderungsbote, for the Dunnings of print_documents_dunning.py: the printed
title Forderungsbote stores on the Dunning, else the title of its Dunning Type, the payment deadline, the letter text and the charges and interest periods each Dunning carries, a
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
		self.assertIn("Basiszinssatz nach § 247 BGB zuzüglich 9 Prozentpunkte", found["basis"])
		self.assertIn(("Zahlungsfrist", "09.12.2026"), found["info"])
		rows = {row["invoice"]: row for row in found["rows"]}
		self.assertEqual(rows["RE-2026-0202"]["open"], "1.880,00 €")
		self.assertEqual(rows["RE-2026-0202"]["paid"], "500,00 €")
		self.assertEqual(rows["RE-2026-0201"]["days"], "191")

	def test_a_dunning_letter_to_a_consumer_prints_interest_and_no_flat_sum(self):
		found = self.letter("MZ-2026-0003")
		self.assertEqual(found["title"], "1. Mahnung")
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
		self.assertEqual(found["findings"], [german(letter.NOT_A_LEVEL, "Mahnung mit Zinssatz")])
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
		self.assertEqual(found["findings"], [german(letter.NO_TEXT, "Stufe 2 Unternehmen")])
		self.assertEqual((found["text"], found["bank"]), ("", ""))

	def test_without_forderungsbote_a_dunning_claims_nothing(self):
		with patch("briefbote.briefbote.receivables.installed", return_value=False):
			found = self.letter("MZ-2026-0002")
		self.assertEqual(found["findings"], [german(letter.NO_RECEIVABLES)])
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])
		self.assertEqual((found["text"], found["bank"], found["periods"]), ("", "", []))

	def test_a_plain_reminder_of_a_dunning_type_without_level_asks_for_payment(self):
		"""It carries neither interest nor a fee, so no rule needs to have computed anything."""
		found = self.letter("MZ-2026-0009")
		self.assertEqual(found["title"], "Erinnerung")
		self.assertEqual(found["findings"], [])
		self.assertEqual(self.labels(found), ["Offene Rechnungen"])
		self.assertIn("bis zum 24.11.2026", found["text"])
		self.assertTrue(found["bank"])
		self.assertNotIn("Zahlungsfrist", dict(found["info"]))

	def test_without_forderungsbote_a_reminder_without_charges_asks_for_payment(self):
		with patch("briefbote.briefbote.receivables.installed", return_value=False):
			found = self.letter("MZ-2026-0001")
		self.assertEqual(found["findings"], [])
		self.assertIn("bis zum 24.11.2026", found["text"])
		self.assertTrue(found["bank"])
		self.assertNotIn("Zahlungsfrist", dict(found["info"]))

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
		"""Also a reminder without charges asks for payment, which needs the account to pay to."""
		found = self.letter("MZ-2026-0008")
		self.assertEqual(found["findings"], [german(letter.NO_BANK)])
		self.assertEqual((found["text"], found["bank"]), ("", ""))

	def test_the_finding_names_the_settings_in_the_language_of_the_letter(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0008")
		for language, words in (
			("de", "In den Einstellungen Geschäftspost"),
			("en", "Business Document Settings"),
		):
			with self.subTest(language=language):
				doc.language = language
				self.assertIn(words, dunning.briefbote_dunning(doc)["findings"][0])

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
		self.assertEqual(found["title"], "Reminder")

	def test_the_letter_prints_the_title_forderungsbote_stores_never_the_name_of_the_dunning_type(self):
		self.assertEqual(self.letter("MZ-2026-0002")["subject"], "1. Mahnung MZ-2026-0002")
		found = self.letter("MZ-2026-0002", letter_title="")
		self.assertEqual(found["title"], "Stufe 2 Unternehmen")
		self.assertNotIn(" - BSP", found["subject"])

	def test_without_a_printed_title_the_letter_prints_the_title_of_its_dunning_type(self):
		for name, title in (
			("MZ-2026-0005", "Mahnung mit Zinssatz"),
			("MZ-2026-0008", "Freundliche Zahlungserinnerung"),
		):
			with self.subTest(dunning=name):
				self.assertEqual(self.letter(name)["title"], title)

	def test_the_basis_names_the_reference_rate_by_its_title_in_the_language_of_the_letter(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0012")
		with print_language("en"):
			found = dunning.briefbote_dunning(doc)
		self.assertIn(
			"base rate under section 247 of the German Civil Code plus 9 percentage points", found["basis"]
		)

	def test_without_a_stored_title_of_the_reference_rate_forderungsbote_gives_it(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0002")
		for row in doc.interest_periods:
			row.series_title = None
		with print_language("de"):
			found = dunning.briefbote_dunning(doc)
		self.assertIn("Basiszinssatz nach § 247 BGB zuzüglich 9", found["basis"])

	def test_dunnings_of_the_german_preset_print_its_titles_and_salutations_as_they_come(self):
		cases = (
			("MZ-2026-0010", "de", "Mahnung", "Sehr geehrte Damen und Herren,"),
			("MZ-2026-0011", "de", "Zahlungserinnerung", "Guten Tag Erika Beispiel,"),
			("MZ-2026-0012", "en", "Second Reminder", "Dear Sir or Madam,"),
			("MZ-2026-0013", "en", "Reminder", "Dear Erika Beispiel,"),
		)
		for name, language, title, salutation in cases:
			with self.subTest(dunning=name):
				doc = frappe.get_doc("Dunning", name)
				with print_language(language):
					found = dunning.briefbote_dunning(doc)
				self.assertEqual(found["title"], title)
				self.assertEqual(found["findings"], [])
				self.assertEqual(found["text"].count(salutation), 1)
				self.assertIn(frappe.utils.formatdate(doc.payment_deadline), found["text"])
				self.assertNotIn("(BSP)", found["subject"])

	def test_with_mahnung_as_the_default_print_format_forderungsbote_finds_no_internal_name_printed(self):
		"""Forderungsbote's setup check names a company whose letters print the name of a level, as ERPNext's own print
		formats do; set up with Mahnung as the default print format of Dunning, Briefbote prints the printed title."""
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		setup_findings = frappe.get_attr("forderungsbote.api.setup_findings")

		def printing_internal_names() -> list:
			frappe.clear_cache(doctype="Dunning")
			return [row for row in setup_findings() if row["code"] == "internal_level_name_printed"]

		frappe.db.delete("Property Setter", {"doc_type": "Dunning", "property": "default_print_format"})
		self.assertTrue(printing_internal_names())
		make_property_setter("Dunning", None, "default_print_format", "Mahnung", "Data", for_doctype=True)
		self.addCleanup(frappe.clear_cache, doctype="Dunning")
		self.assertEqual(printing_internal_names(), [])

	def test_the_check_names_a_level_without_text_and_a_dunning_type_without_level(self):
		second = dunning_documents.LEVELS["second"].name
		frappe.db.delete("Dunning Letter Text", {"parent": second})
		messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertTrue(any(second in message for message in messages), messages)
		self.assertTrue(any("Mahnung mit Zinssatz - BSP" in message for message in messages), messages)

	def test_the_column_of_the_invoices_makes_room_for_a_long_number(self):
		self.assertEqual(self.letter("MZ-2026-0001")["invoice_width"], 29.0)
		self.assertGreater(self.letter("MZ-2026-0016")["invoice_width"], 29.0)
		self.assertLessEqual(self.letter("MZ-2026-0016")["invoice_width"], 45.0)

	def test_a_long_invoice_number_may_wrap_in_its_column(self):
		with print_language("de"):
			html = frappe.get_print("Dunning", "MZ-2026-0014", "Mahnung", no_letterhead=0)
		self.assertIn(dunning_documents.LONG_NUMBER, html)
		style = html[html.index(".bb-positions .bb-dunning-invoice") :]
		self.assertNotIn("nowrap", style[: style.index("}")])

	def test_two_dunnings_of_different_languages_in_one_request_each_print_in_their_own(self):
		"""An English user prints a German Dunning, then an English one, and the request keeps its language."""
		with print_language("en"):
			german_letter = frappe.get_print("Dunning", "MZ-2026-0002", "Mahnung", no_letterhead=0)
			english_letter = frappe.get_print("Dunning", "MZ-2026-0007", "Mahnung", no_letterhead=0)
			self.assertEqual(frappe.local.lang, "en")
		self.assertIn("Offene Rechnungen", german_letter)
		self.assertIn("Seite", german_letter)
		self.assertNotIn("Open invoices", german_letter)
		self.assertIn("Open invoices", english_letter)
		self.assertNotIn("Offene Rechnungen", english_letter)

	def test_a_document_printed_after_a_dunning_prints_in_its_own_language(self):
		with print_language("en"):
			frappe.get_print("Dunning", "MZ-2026-0002", "Mahnung", no_letterhead=0)
			invoice = frappe.get_print("Sales Invoice", "RE-2026-0101", "Rechnung", no_letterhead=0)
		self.assertIn("Total Amount", invoice)
		self.assertNotIn("Gesamtbetrag", invoice)

	def test_a_dunning_prints_in_its_own_language_whatever_language_the_print_asks_for(self):
		doc = frappe.get_doc("Dunning", "MZ-2026-0002")
		self.assertEqual(dunning.briefbote_dunning_language(doc), "de")
		with print_language("en"):
			found = dunning.briefbote_dunning(doc)
		self.assertEqual(found["totals"][0][0], "Offene Rechnungen")

	def test_the_print_format_renders_in_german_and_loads_nothing(self):
		with print_language("de"):
			html = frappe.get_print("Dunning", "MZ-2026-0002", "Mahnung", no_letterhead=0)
		self.assertIn("1. Mahnung MZ-2026-0002", html)
		self.assertIn("Berechnung der Verzugszinsen", html)
		self.assertNotIn("Rechnungsnummer", html)
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])


class ConsumerDefaultNoticeTest(IntegrationTestCase):
	"""Forderungsbote asks through its hook forderungsbote_consumer_default_notice whether an invoice pointed a consumer
	to default 30 days after due date and receipt; Briefbote answers what the invoice stored on submitting, by the rule
	the print format Rechnung prints the notice by: a consumer with an instalment to transfer himself, never on an
	invoice collected entirely by SEPA direct debit, and only where Rechnung is the default print format."""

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

	def told(self, invoice: str) -> bool:
		"""What the invoice stores on submitting, as Briefbote stores it."""
		doc = frappe.get_doc("Sales Invoice", invoice)
		dunning.store_consumer_notice(doc)
		return bool(doc.get(dunning.NOTICE_FIELD))

	def test_briefbote_answers_the_hook_of_forderungsbote(self):
		self.assertIn(
			"briefbote.briefbote.dunning.consumer_default_notice",
			frappe.get_hooks("forderungsbote_consumer_default_notice"),
		)

	def test_an_invoice_to_be_transferred_tells_its_consumer(self):
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		self.assertTrue(self.told(self.CONSUMER_INVOICE))

	def test_an_invoice_collected_entirely_by_direct_debit_tells_its_consumer_nothing(self):
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		self.assertFalse(self.told(self.CONSUMER_INVOICE))

	def test_an_invoice_to_a_business_tells_no_consumer(self):
		self.pay_by(self.BUSINESS_INVOICE, TRANSFER)
		self.assertFalse(self.told(self.BUSINESS_INVOICE))

	def test_a_customer_forderungsbote_marks_as_consumer_is_one_whatever_its_type(self):
		self.pay_by(self.BUSINESS_INVOICE, TRANSFER)
		customer = frappe.db.get_value("Sales Invoice", self.BUSINESS_INVOICE, "customer")
		frappe.db.set_value("Customer", customer, "consumer", 1)
		frappe.clear_document_cache("Customer", customer)
		self.addCleanup(frappe.clear_document_cache, "Customer", customer)
		self.assertTrue(self.told(self.BUSINESS_INVOICE))

	def test_a_return_tells_nothing_whatever_its_customer(self):
		"""The invoice's own kind counts: a correction or cancellation carries no notice."""
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		doc = frappe.get_doc("Sales Invoice", self.CONSUMER_INVOICE)
		doc.is_return = 1
		doc.return_against = None
		dunning.store_consumer_notice(doc)
		self.assertFalse(doc.get(dunning.NOTICE_FIELD))

	def test_without_rechnung_as_the_default_print_format_no_invoice_tells_anything(self):
		self.pay_by(self.CONSUMER_INVOICE, TRANSFER)
		self.assertTrue(dunning.printed_by_rechnung())
		with patch.object(dunning, "printed_by_rechnung", return_value=False):
			self.assertFalse(self.told(self.CONSUMER_INVOICE))

	def test_the_hook_answers_what_the_invoice_stored_not_what_it_would_tell_today(self):
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		frappe.db.set_value("Sales Invoice", self.CONSUMER_INVOICE, dunning.NOTICE_FIELD, 1)
		self.assertTrue(dunning.consumer_default_notice(self.CONSUMER_INVOICE))
		frappe.db.set_value("Sales Invoice", self.CONSUMER_INVOICE, dunning.NOTICE_FIELD, 0)
		self.pay_by(self.BUSINESS_INVOICE, TRANSFER)
		self.assertFalse(dunning.consumer_default_notice(self.CONSUMER_INVOICE))

	def test_an_invoice_without_a_stored_answer_or_that_does_not_exist_told_nothing(self):
		self.assertFalse(dunning.consumer_default_notice("RE-GIBT-ES-NICHT"))
		self.assertFalse(dunning.consumer_default_notice(""))

	def test_invoices_submitted_before_get_the_answer_of_the_rule_they_were_printed_by(self):
		"""The patch reads the mode of payment the earlier settings named for direct debit."""
		from briefbote.patches import store_consumer_notice_of_submitted_invoices as backfill

		frappe.db.set_value("Sales Invoice", self.CONSUMER_INVOICE, dunning.NOTICE_FIELD, 0)
		self.pay_by(self.CONSUMER_INVOICE, DEBIT)
		with patch.object(backfill, "_debit_modes", return_value={documents.COMPANY: DEBIT}):
			backfill.execute()
		self.assertFalse(frappe.db.get_value("Sales Invoice", self.CONSUMER_INVOICE, dunning.NOTICE_FIELD))
		with patch.object(backfill, "_debit_modes", return_value={}):
			backfill.execute()
		self.assertTrue(frappe.db.get_value("Sales Invoice", self.CONSUMER_INVOICE, dunning.NOTICE_FIELD))
		self.assertFalse(frappe.db.get_value("Sales Invoice", self.BUSINESS_INVOICE, dunning.NOTICE_FIELD))

	def test_the_rule_of_the_earlier_briefbote_for_the_instalments(self):
		from briefbote.patches.store_consumer_notice_of_submitted_invoices import told

		self.assertTrue(told([], DEBIT))
		self.assertTrue(told([DEBIT, TRANSFER], DEBIT))
		self.assertFalse(told([DEBIT, DEBIT], DEBIT))
		self.assertTrue(told([DEBIT], None))
