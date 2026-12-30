"""The print format Rechnung on a site: the frame of the letter, the kind of each document of the proof, its notices
and the HTML it renders, in German; the settings that refuse what does not belong to the company; the block
Über Briefbote."""

import json
from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.desk.desktop import get_desktop_page
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import about, about_block, identity, printing, setup
from briefbote.setup import check as checks
from briefbote.setup import identity_source
from briefbote.tests import print_documents as documents
from briefbote.tests import users
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT

KINDS = {
	"RE-2026-0101": "invoice",
	"RE-2026-0109": "correction",
	"RE-2026-0110": "cancellation",
	"RE-2026-0111": "credit",
}


class PrintingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def invoice(self, name: str):
		return frappe.get_doc("Sales Invoice", name)

	def test_each_return_prints_as_the_kind_of_document_it_is(self):
		for name, kind in KINDS.items():
			with self.subTest(invoice=name), print_language("de"):
				self.assertEqual(printing.briefbote_invoice(self.invoice(name))["kind"], kind)

	def test_the_letter_takes_form_paper_and_particulars_from_the_settings(self):
		with print_language("de"):
			letter = printing.briefbote_letter(self.invoice("RE-2026-0101"))
			plain = printing.briefbote_letter(self.invoice("RE-2026-0101"), no_letterhead=1)
			small = printing.briefbote_letter(self.invoice("KB-2026-0001"))
		self.assertEqual(letter["form"].name, "B")
		self.assertEqual(small["form"].name, "A")
		self.assertTrue(letter["own_paper"])
		self.assertTrue(letter["logo"]["src"].startswith("data:image/svg+xml;base64,"))
		self.assertEqual((letter["logo"]["width"], letter["logo"]["height"]), (67.5, 18.0))
		self.assertEqual(letter["return_address"], ("Beispiel GmbH · Musterweg 1 · 12345 Musterstadt",))
		self.assertEqual(letter["recipient"], ["Kunde Muster AG", "Hauptstraße 5", "54321 Beispielstadt"])
		self.assertEqual(len(letter["footer"]), 4)
		self.assertIn("IBAN\u00a0DE04\u00a01234\u00a05678\u00a00000\u00a00000\u00a041", letter["footer"][3])
		self.assertIn("Amtsgericht\u00a0Musterstadt", letter["footer"][2])
		self.assertIn("USt-IdNr.: DE123456789", letter["footer"][3])
		# § 35a Abs. 1 GmbHG: seat, court, number and every managing director the settings name.
		foot = " ".join(line for block in letter["footer"] for line in block).replace("\u00a0", " ")
		for particular in (
			"Sitz: Musterstadt",
			"Amtsgericht Musterstadt",
			"HRB 99999",
			"Erika Mustermann",
			"Max Mustermann",
		):
			self.assertIn(particular, foot)
		self.assertEqual(
			(letter["accent"], letter["logo_side"], small["logo_side"]), ("#0B6E99", "right", "left")
		)
		self.assertEqual(small["fonts"], "")
		self.assertEqual((plain["footer"], plain["logo"], plain["own_paper"]), ([], {}, False))

	def test_an_eu_service_names_both_vat_ids_and_the_reverse_charge(self):
		with print_language("de"):
			invoice = printing.briefbote_invoice(self.invoice("RE-2026-0103"))
		info = dict(invoice["info"])
		self.assertEqual((info["Ihre USt-IdNr."], info["Unsere USt-IdNr."]), ("ATU87654321", "DE123456789"))
		self.assertTrue(invoice["notices"][0].startswith("Steuerschuldnerschaft des Leistungsempfängers"))

	def test_a_small_business_charges_no_vat_and_says_so(self):
		with print_language("de"):
			invoice = printing.briefbote_invoice(self.invoice("KB-2026-0001"))
		self.assertIn("Gemäß § 19 UStG wird keine Umsatzsteuer berechnet", invoice["notices"][0])
		self.assertEqual(
			[label for label, _amount, _style in invoice["totals"] if "Umsatzsteuer" in label], []
		)

	def test_the_print_format_renders_in_german_and_loads_nothing(self):
		with print_language("de"):
			html = frappe.get_print("Sales Invoice", "RE-2026-0101", "Rechnung", no_letterhead=0)
		for text in (
			"Rechnung RE-2026-0101",
			"Umsatzsteuer 19 % auf",
			"Leistungszeitraum",
			"Kunde Muster AG",
		):
			with self.subTest(text=text):
				self.assertIn(text, html)
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])

	def test_each_generator_gets_the_marks_in_the_element_it_repeats_on_every_page(self):
		# The Chromium-based generator repeats a fixed element; wkhtmltopdf repeats only its running head and foot.
		# The head goes to wkhtmltopdf alone: Frappe 16.60.2 fails on a running head with the Chromium-based one.
		with print_language("de"):
			chrome = frappe.get_print("Sales Invoice", "RE-2026-0102", "Rechnung", pdf_generator="chrome")
			wkhtmltopdf = frappe.get_print(
				"Sales Invoice", "RE-2026-0102", "Rechnung", pdf_generator="wkhtmltopdf"
			)
		self.assertNotIn('id="header-html"', chrome)
		self.assertEqual(chrome.count('class="bb-mark'), 3)
		self.assertIn('class="bb-page-marks"', chrome)
		self.assertIn('id="header-html"', wkhtmltopdf)
		self.assertEqual(wkhtmltopdf.count('class="bb-mark'), 3)
		self.assertNotIn('class="bb-page-marks"', wkhtmltopdf)

	def test_positions_with_two_rates_show_each_rate_and_the_untaxed_ones_their_line(self):
		with print_language("de"):
			mixed = printing.briefbote_invoice(self.invoice("RE-2026-0102"))
			untaxed = printing.briefbote_invoice(self.invoice("RE-2026-0113"))
			single = printing.briefbote_invoice(self.invoice("RE-2026-0101"))
		self.assertTrue(mixed["show_rates"])
		self.assertEqual({row["tax_rate"] for row in mixed["positions"]}, {"7 %", "19 %"})
		self.assertFalse(single["show_rates"])
		self.assertIn("Entgelt ohne Umsatzsteuer", [label for label, _amount, _style in untaxed["totals"]])

	def german_invoice(self, discount: float = 0, inclusive: bool = False, sign: int = 1):
		"""An invoice as ERPNext computes it with its German tax templates: tax lines at rate 0 and the rate of each
		position from its item tax template (erpnext/controllers/taxes_and_totals.py), with the tax details ERPNext
		writes from that computation on saving."""
		from erpnext.controllers.taxes_and_totals import calculate_taxes_and_totals

		doc = frappe.new_doc("Sales Invoice")
		doc.update(
			{
				"company": documents.COMPANY,
				"customer": documents.CUSTOMERS["inland"].name,
				"customer_name": documents.CUSTOMERS["inland"].name,
				"customer_address": f"{documents.CUSTOMERS['inland'].name}-Billing",
				"posting_date": documents.POSTING,
				"due_date": documents.POSTING,
				"currency": "EUR",
				"conversion_rate": 1,
				"is_return": int(sign < 0),
				"taxes_and_charges": f"Lieferung oder sonstige Leistung im Inland - {documents.ABBR}",
				"additional_discount_percentage": discount,
				"apply_discount_on": "Net Total",
				"disable_rounded_total": 1,
			}
		)
		for index, (qty, rate, tax) in enumerate(((3, 119.0, 19), (2, 53.5, 7), (1, 10.0, 19)), start=1):
			doc.append(
				"items",
				{
					"name": f"german-item-{index}",
					"item_name": f"Position {index}",
					"qty": qty * sign,
					"rate": rate,
					"uom": "Stück",
					"conversion_factor": 1,
					"item_tax_template": f"Umsatzsteuer {tax} % - {documents.ABBR}",
				},
			)
		for index, (rate, account) in enumerate(documents.GERMAN_ACCOUNTS.items(), start=1):
			doc.append(
				"taxes",
				{
					"name": f"german-tax-{index}",
					"charge_type": "On Net Total",
					"account_head": f"{account} - {documents.ABBR}",
					"description": f"Umsatzsteuer {rate} %",
					"rate": 0,
					"included_in_print_rate": int(inclusive),
				},
			)
		calculate_taxes_and_totals(doc)
		for row in doc.get("_item_wise_tax_details"):
			doc.append(
				"item_wise_tax_details",
				{
					"item_row": row.item.name,
					"tax_row": row.tax.name,
					"rate": row.rate,
					"amount": row.amount,
					"taxable_amount": row.taxable_amount,
				},
			)
		return doc

	def test_the_tax_lines_of_the_german_templates_name_their_rate_and_base(self):
		"""§ 14 Abs. 4 Satz 1 Nr. 8 UStG. The tax lines of the German templates have rate 0 and the net amount of
		every position; the base of each rate is the net amount of its positions."""
		for discount, inclusive, sign in ((0, False, 1), (10, False, 1), (0, True, 1), (0, False, -1)):
			doc = self.german_invoice(discount, inclusive, sign)
			bases = {19: 0.0, 7: 0.0}
			for item in doc.items:
				bases[19 if "19" in item.item_tax_template else 7] += item.net_amount
			with self.subTest(discount=discount, inclusive=inclusive, sign=sign), print_language("de"):
				labels = [label for label, _amount, _style in printing.briefbote_invoice(doc)["totals"]]
				for rate, base in bases.items():
					amount = frappe.format(base, {"fieldtype": "Currency", "options": "currency"}, doc)
					self.assertIn(f"Umsatzsteuer {rate} % auf {amount}", labels)

	def test_a_draft_invoice_carries_its_mark_and_the_payment_notice_and_a_cancelled_invoice_no_payment(self):
		"""A draft prints the payment notice the submitted invoice will carry, so that it can be checked before
		submitting; its mark keeps it from passing for the invoice."""
		from frappe.model.docstatus import DocStatus

		with print_language("de"):
			submitted = printing.briefbote_invoice(self.invoice("RE-2026-0101"))["payment"]
		self.assertTrue(submitted[0].startswith("Bitte überweisen Sie"))
		for docstatus, mark, label, payment in (
			(0, "ENTWURF", "Entwurf", submitted),
			(2, "STORNIERT", "Storniert", []),
		):
			doc = self.invoice("RE-2026-0101")
			doc.docstatus = DocStatus(docstatus)
			with self.subTest(docstatus=docstatus), print_language("de"):
				letter = printing.briefbote_letter(doc)
				self.assertEqual((letter["mark"], letter["status_label"]), (mark, label))
				self.assertEqual(printing.briefbote_invoice(doc)["payment"], payment)
		with print_language("de"):
			letter = printing.briefbote_letter(self.invoice("RE-2026-0101"))
		self.assertEqual((letter["mark"], letter["status_label"]), ("", ""))

	def test_without_a_letter_head_to_choose_the_print_view_prints_on_blank_paper(self):
		"""The print view sends no_letterhead=1 when its letter head is empty, which it is on a site without one; that
		must not turn blank paper into pre-printed paper."""
		heads = frappe.get_all("Letter Head", filters={"disabled": 0}, pluck="name")
		for name in heads:
			frappe.db.set_value("Letter Head", name, "disabled", 1)
		try:
			with print_language("de"):
				letter = printing.briefbote_letter(self.invoice("RE-2026-0101"), no_letterhead=1)
		finally:
			for name in heads:
				frappe.db.set_value("Letter Head", name, "disabled", 0)
		self.assertTrue(letter["own_paper"])
		self.assertTrue(letter["logo"])
		self.assertTrue(letter["footer"])

	def test_only_an_invoice_asks_for_payment_and_prints_the_terms(self):
		with print_language("de"):
			for name in ("RE-2026-0109", "RE-2026-0110", "RE-2026-0111"):
				with self.subTest(document=name):
					printed = printing.briefbote_invoice(self.invoice(name))
					self.assertEqual((printed["payment"], printed["terms"]), ([], ""))

	def test_a_self_billing_invoice_carries_the_word_gutschrift_and_the_number_of_the_supplier(self):
		with print_language("de"):
			printed = printing.briefbote_self_billing(frappe.get_doc("Purchase Invoice", "GS-2026-0001"))
			reverse = printing.briefbote_self_billing(frappe.get_doc("Purchase Invoice", "GS-2026-0002"))
		self.assertEqual(printed["title"], "Gutschrift")
		self.assertIn(("Ihre Steuernummer", "21/815/08150"), printed["info"])
		self.assertTrue(any(label.startswith("Umsatzsteuer 19 % auf") for label, _a, _s in printed["totals"]))
		self.assertFalse(any("Umsatzsteuer" in label for label, _a, _s in reverse["totals"]))

	def test_the_settings_refuse_a_bank_account_of_another_company(self):
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"name": "Fremdes Konto - Beispielbank",
				"account_name": "Fremdes Konto",
				"bank": "Beispielbank",
				"company": documents.SMALL_COMPANY,
				"is_company_account": 1,
				"iban": "DE04123456780000000041",
			}
		).db_insert()
		settings = frappe.get_doc("Business Document Settings", documents.COMPANY)
		settings.append("bank_accounts", {"bank_account": "Fremdes Konto - Beispielbank"})
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)


class IdentityPrintingTest(IntegrationTestCase):
	"""The legal particulars of the footer from ERP-Germany, as valid on the day of the document, and the finding that
	stands where ERP-Germany does not keep them."""

	SAVEPOINT = "briefbote_identity_printing_test"

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def setUp(self):
		frappe.db.savepoint(self.SAVEPOINT)
		self.addCleanup(frappe.db.rollback, save_point=self.SAVEPOINT)
		self.addCleanup(frappe.clear_document_cache, "Company", documents.COMPANY)
		self.addCleanup(setattr, frappe.flags, "briefbote_identity", None)

	def foot(self, doc) -> tuple[str, dict]:
		with print_language("de"):
			frame = printing.briefbote_letter(doc)
		return " ".join(line for block in frame["footer"] for line in block).replace("\u00a0", " "), frame

	def test_an_invoice_prints_the_management_in_office_on_its_day(self):
		if not identity.installed():
			self.skipTest("ERP-Germany does not keep the identity on this site")
		frappe.db.set_value(
			"Company Officer", documents.officer_row(documents.COMPANY, 2), "to_date", "2026-10-31"
		)
		frappe.clear_document_cache("Company", documents.COMPANY)
		doc = frappe.get_doc("Sales Invoice", "RE-2026-0101")
		foot, frame = self.foot(doc)
		self.assertIn("Erika Mustermann", foot)
		self.assertNotIn("Max Mustermann", foot)
		self.assertEqual(frame["identity_findings"], [])
		doc.posting_date = "2026-10-01"
		earlier, _frame = self.foot(doc)
		self.assertIn("Max Mustermann", earlier)

	def test_a_document_before_every_term_of_office_names_the_missing_management(self):
		"""The company has managing directors in ERP-Germany, but none was in office on the day of the document."""
		if not identity.installed():
			self.skipTest("ERP-Germany does not keep the identity on this site")
		doc = frappe.get_doc("Sales Invoice", "RE-2026-0101")
		doc.posting_date = "2019-06-01"
		foot, frame = self.foot(doc)
		self.assertNotIn("Geschäftsführer", foot)
		self.assertEqual(len(frame["identity_findings"]), 1)
		self.assertIn("01.06.2019", frame["identity_findings"][0])

	def test_a_document_on_a_day_without_a_valid_number_names_it_once(self):
		"""Neither VAT ID nor Steuernummer valid then: the first page names it, the invoice does not name it again."""
		if not identity.installed():
			self.skipTest("ERP-Germany does not keep the identity on this site")
		frappe.db.set_value("Company", documents.COMPANY, "tax_id", "")
		frappe.db.set_value(
			"Company Tax Registration",
			documents.tax_number_row(documents.COMPANY),
			"valid_from",
			"2027-01-01",
		)
		frappe.clear_document_cache("Company", documents.COMPANY)
		doc = frappe.get_doc("Sales Invoice", "RE-2026-0101")
		_foot, frame = self.foot(doc)
		self.assertTrue(any("Steuernummer" in finding for finding in frame["identity_findings"]))
		with print_language("de"):
			invoice = printing.briefbote_invoice(doc)
		self.assertFalse(any("Steuernummer oder USt-IdNr." in finding for finding in invoice["findings"]))

	def test_without_erp_germany_the_footer_prints_what_erpnext_keeps_and_a_finding(self):
		for state, words in (
			(identity_source.ABSENT, "ist nicht installiert"),
			(
				identity_source.TOO_OLD,
				"führt die rechtliche und steuerliche Identität des Unternehmens noch nicht",
			),
		):
			with self.subTest(state=state), patch.object(identity, "state", return_value=state):
				foot, frame = self.foot(frappe.get_doc("Sales Invoice", "RE-2026-0101"))
				self.assertIn(words, frame["identity_findings"][0])
				self.assertIn("USt-IdNr.: DE123456789", foot)
				self.assertNotIn("Sitz:", foot)
				self.assertNotIn("Geschäftsführer", foot)

	def test_a_company_whose_legal_form_needs_a_registered_office_names_a_missing_one(self):
		if not identity.installed():
			self.skipTest("ERP-Germany does not keep the identity on this site")
		frappe.db.set_value("Company", documents.COMPANY, "registered_office", "")
		frappe.clear_document_cache("Company", documents.COMPANY)
		_foot, frame = self.foot(frappe.get_doc("Sales Invoice", "RE-2026-0101"))
		self.assertTrue(any("Sitz" in finding for finding in frame["identity_findings"]))
		_foot, small = self.foot(frappe.get_doc("Sales Invoice", "KB-2026-0001"))
		self.assertEqual(small["identity_findings"], [])

	def test_the_finding_takes_the_language_the_document_prints_in(self):
		"""A Dunning prints in its own language, the finding on its first page too."""
		with patch.object(identity, "state", return_value=identity_source.ABSENT), print_language("en"):
			frame = printing.briefbote_letter(frappe.get_doc("Sales Invoice", "RE-2026-0101"), lang="de")
		self.assertIn("ist nicht installiert", frame["identity_findings"][0])

	def test_on_pre_printed_paper_the_letterhead_carries_the_particulars_and_no_finding_stands(self):
		with patch.object(identity, "state", return_value=identity_source.ABSENT), print_language("de"):
			frame = printing.briefbote_letter(
				frappe.get_doc("Sales Invoice", "RE-2026-0101"), no_letterhead=1
			)
		self.assertEqual(frame["identity_findings"], [])


class SetupTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def test_the_company_of_the_proof_lacks_nothing(self):
		"""Nothing but the fifth line of its footer in English, which the test below names, and, on a site without
		ERP-Germany, the missing source of its identity."""
		foot = checks.FOOT_TOO_LONG.format("Register and Management", "5", "English")
		expected = (foot, checks.IDENTITY_ABSENT, checks.IDENTITY_TOO_OLD, checks.IDENTITY_NOT_SET_UP)
		self.assertEqual(
			[finding for finding in setup.check(documents.COMPANY) if finding["message"] not in expected], []
		)

	def test_the_site_of_the_proof_has_no_default_that_refuses_documents_of_its_doctype(self):
		"""As docs/einrichtung.md sets a site up: Rechnung is the default of the Sales Invoice. Gutschrift prints only
		a purchase invoice marked as self-billing, Zahlungsbestätigung only a submitted payment received from a
		customer; each is chosen in the print dialog and is no default. The DocTypes keep whatever default ERPNext
		gave them."""
		self.assertEqual(frappe.get_meta("Sales Invoice").default_print_format, "Rechnung")
		self.assertNotEqual(frappe.get_meta("Purchase Invoice").default_print_format, "Gutschrift")
		self.assertNotIn(
			frappe.get_meta("Payment Entry").default_print_format,
			("Zahlungsbestätigung", "Quittung", "Zahlungsavis"),
		)

	def test_the_check_names_what_a_company_lacks(self):
		frappe.local.lang = "de"
		try:
			messages = [finding["message"] for finding in setup.check(documents.SMALL_COMPANY)]
		finally:
			frappe.local.lang = "en"
		self.assertIn(
			"Registergericht und Registernummer fehlen am Reiter „Recht und Steuern“ des Unternehmens.",
			messages,
		)
		self.assertIn(
			"Kein Bankkonto gewählt; Rechnungen und Mahnungen können nicht sagen, wohin zu zahlen ist, und zeigen statt der Bitte um Zahlung einen Befund.",
			messages,
		)

	def test_the_check_names_the_block_of_the_footer_that_needs_a_fifth_line_in_english(self):
		"""Two managing directors take a line each below „Managing Directors:“: five lines in English, four in German."""
		findings = {finding["message"]: finding["level"] for finding in setup.check(documents.COMPANY)}
		foot = checks.FOOT_TOO_LONG.format("Register and Management", "5", "English")
		self.assertEqual(findings.get(foot), checks.WARNING)
		self.assertEqual([message for message in findings if "footer" in message], [foot])

	def test_the_check_warns_of_a_logo_without_a_size(self):
		"""A file that is no image, such as the page a broken upload left, has no size; the letterhead would show
		nothing."""
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "briefbote-proof-no-logo.svg",
				"content": "<html><body>not found</body></html>",
				"is_private": 0,
			}
		).insert(ignore_permissions=True)
		settings = frappe.get_doc("Business Document Settings", documents.COMPANY)
		logo = settings.logo
		settings.logo = "/files/briefbote-proof-no-logo.svg"
		settings.save(ignore_permissions=True)
		try:
			foot = checks.FOOT_TOO_LONG.format("Register and Management", "5", "English")
			levels = {
				finding["message"]: finding["level"]
				for finding in setup.check(documents.COMPANY)
				if finding["message"] not in (foot, *checks.IDENTITY_FINDINGS.values())
			}
			with print_language("de"):
				letter = printing.briefbote_letter(self.invoice_of(documents.COMPANY))
		finally:
			settings.reload()
			settings.logo = logo
			settings.save(ignore_permissions=True)
		self.assertEqual(levels, {checks.LOGO_UNREADABLE: "warning"})
		self.assertEqual(letter["logo"], {})

	def invoice_of(self, company: str):
		return frappe.get_doc("Sales Invoice", {"company": company, "docstatus": 1})

	def test_the_long_name_of_a_company_takes_a_line_of_its_own_in_the_return_address(self):
		with print_language("de"):
			letter = printing.briefbote_letter(frappe.get_doc("Sales Invoice", "HB-2026-0001"))
		self.assertEqual(
			letter["return_address"],
			(documents.LONG_COMPANY, "Industriestraße 123, Gebäude C · 12355 Musterstadt-Nord"),
		)
		messages = [finding["message"] for finding in setup.check(documents.LONG_COMPANY)]
		self.assertNotIn(checks.RETURN_ADDRESS_TOO_LONG, messages)

	def test_the_check_refuses_a_company_the_user_may_not_read_before_reading_it(self):
		user = users.restricted_to(documents.SMALL_COMPANY)
		with (
			self.set_user(user),
			patch.object(setup, "_company") as read,
			self.assertRaises(frappe.PermissionError),
		):
			setup.check(documents.COMPANY)
		read.assert_not_called()

	def test_the_check_answers_for_the_company_the_user_may_read(self):
		expected = [finding["level"] for finding in setup.check(documents.SMALL_COMPANY)]
		with self.set_user(users.restricted_to(documents.SMALL_COMPANY)):
			found = [finding["level"] for finding in setup.check(documents.SMALL_COMPANY)]
		self.assertTrue(found)
		self.assertEqual(found, expected)


class LogoTest(IntegrationTestCase):
	"""The logo prints from a public file or from a file attached to the settings of the company whose settings are
	printed; whoever prints does not change that."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def logo_file(self, private: int, settings_of: str | None = None, url: str | None = None) -> str:
		"""A File of a logo of 300 by 60 pixels in a colour of its own, or a further File of the file at url."""
		fields = {"doctype": "File", "is_private": private}
		if url:
			fields["file_url"] = url
		else:
			colour = bytes.fromhex(frappe.generate_hash(length=6))
			fields |= {"file_name": "briefbote-logo.png", "content": documents.png(300, 60, colour)}
		if settings_of:
			fields |= {"attached_to_doctype": printing.SETTINGS, "attached_to_name": settings_of}
		return frappe.get_doc(fields).insert(ignore_permissions=True).file_url

	@contextmanager
	def logo_of(self, company: str, url: str):
		"""The settings of the company with this logo, written without the save that attaches it."""
		logo = frappe.db.get_value(printing.SETTINGS, company, "logo")
		frappe.db.set_value(printing.SETTINGS, company, "logo", url)
		frappe.clear_document_cache(printing.SETTINGS, company)
		try:
			yield
		finally:
			frappe.db.set_value(printing.SETTINGS, company, "logo", logo)
			frappe.clear_document_cache(printing.SETTINGS, company)

	def printed(self, company: str) -> dict:
		with print_language("de"):
			return printing.briefbote_letter(
				frappe.get_doc("Sales Invoice", {"company": company, "docstatus": 1})
			)

	def test_a_public_logo_prints(self):
		url = self.logo_file(private=0)
		self.assertEqual(printing.logo_proportions(url, documents.COMPANY), (300, 60))
		with self.logo_of(documents.COMPANY, url):
			self.assertTrue(
				self.printed(documents.COMPANY)["logo"]["src"].startswith("data:image/png;base64,")
			)

	def test_a_private_logo_attached_to_the_settings_of_the_company_prints(self):
		url = self.logo_file(private=1, settings_of=documents.COMPANY)
		self.assertTrue(url.startswith("/private/files/"))
		self.assertEqual(printing.logo_proportions(url, documents.COMPANY), (300, 60))
		with self.logo_of(documents.COMPANY, url):
			self.assertTrue(
				self.printed(documents.COMPANY)["logo"]["src"].startswith("data:image/png;base64,")
			)

	def test_a_private_logo_of_another_company_does_not_print(self):
		url = self.logo_file(private=1, settings_of=documents.SMALL_COMPANY)
		self.assertIsNone(printing.logo_proportions(url, documents.COMPANY))
		self.assertEqual(printing.logo_proportions(url, documents.SMALL_COMPANY), (300, 60))
		with self.logo_of(documents.COMPANY, url):
			letter = self.printed(documents.COMPANY)
			messages = [finding["message"] for finding in setup.check(documents.COMPANY)]
		self.assertEqual(letter["logo"], {})
		self.assertIn(checks.LOGO_UNREADABLE, messages)

	def test_a_private_logo_attached_to_nothing_does_not_print(self):
		url = self.logo_file(private=1)
		self.assertIsNone(printing.logo_proportions(url, documents.COMPANY))

	def test_any_file_of_the_url_may_be_the_one_attached_to_the_settings(self):
		url = self.logo_file(private=1, settings_of=documents.SMALL_COMPANY)
		self.logo_file(private=1, settings_of=documents.COMPANY, url=url)
		self.assertEqual(printing.logo_proportions(url, documents.COMPANY), (300, 60))

	def test_who_prints_does_not_decide_whether_the_logo_prints(self):
		own = self.logo_file(private=1, settings_of=documents.COMPANY)
		foreign = self.logo_file(private=1, settings_of=documents.SMALL_COMPANY)
		with self.set_user(users.restricted_to(documents.SMALL_COMPANY)):
			self.assertEqual(printing.logo_proportions(own, documents.COMPANY), (300, 60))
		self.assertIsNone(printing.logo_proportions(foreign, documents.COMPANY))

	def test_the_logo_of_the_proof_still_prints(self):
		"""A public file, as the logo of an installation is."""
		self.assertTrue(printing.logo_proportions(documents.LOGO, documents.COMPANY))
		self.assertTrue(self.printed(documents.COMPANY)["logo"])


class AboutBlockTest(IntegrationTestCase):
	def test_the_endpoint_speaks_the_language_of_the_user(self):
		frappe.local.lang = "de"
		try:
			markup = about_block.render()
		finally:
			frappe.local.lang = "en"
		self.assertIn("Briefbote ersetzt keine rechtliche oder steuerliche Beratung.", markup)

	def test_the_block_is_installed_and_the_workspace_shows_it(self):
		block = frappe.get_doc("Custom HTML Block", about.BLOCK)
		self.assertEqual((block.private, block.roles), (0, []))
		page = get_desktop_page(json.dumps({"name": "Geschäftspost", "title": "Geschäftspost", "public": 1}))
		self.assertIn(about.BLOCK, [item.label for item in page["custom_blocks"]["items"]])
