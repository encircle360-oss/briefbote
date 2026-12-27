"""The print format Geschäftsbrief on a site with erpnext_germany, for the letters of print_documents_letters.py. CI
runs the module after installing erpnext_germany; on a site without it the module skips."""

import base64
import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import correspondence
from briefbote.tests import print_documents as documents
from briefbote.tests import print_documents_letters as letters
from briefbote.tests import users
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT


class BusinessLetterPrintingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("DocType", letters.DOCTYPE):
			raise unittest.SkipTest(
				"erpnext_germany is not installed; CI runs this module again after installing it"
			)
		letters.run()

	def letter(self, name: str, language: str = "de") -> dict:
		with print_language(language):
			return correspondence.briefbote_business_letter(frappe.get_doc(letters.DOCTYPE, name))

	def frame(self, name: str) -> dict:
		with print_language("de"):
			return correspondence.briefbote_business_letter_frame(frappe.get_doc(letters.DOCTYPE, name), 0)

	def test_a_person_in_a_company_stands_below_the_company(self):
		self.assertEqual(
			self.frame("GB-2026-0001")["recipient"],
			["Kunde Muster AG", "Erika Muster", "Hauptstraße 5", "54321 Beispielstadt"],
		)

	def test_a_private_person_is_the_first_line(self):
		self.assertEqual(
			self.frame("GB-2026-0003")["recipient"], ["Erika Beispiel", "Lindenweg 7", "23456 Musterdorf"]
		)

	def test_an_address_abroad_ends_with_the_country_in_capitals(self):
		self.assertEqual(
			self.frame("GB-2026-0004")["recipient"],
			[
				"Musterhandel Gesellschaft m.b.H.",
				"Max Beispielmann",
				"Ringstraße 1",
				"1010 Wien",
				"ÖSTERREICH",
			],
		)

	def test_a_letter_without_address_prints_no_window_but_a_finding(self):
		self.assertEqual(self.frame("GB-2026-0009")["recipient"], [])
		self.assertIn(
			"Der Brief hat keine Postanschrift des Empfängers: Wählen Sie eine Adresse mit Straße, Postleitzahl und Ort.",
			self.letter("GB-2026-0009")["findings"],
		)

	def test_the_information_block_names_the_reference_the_person_and_the_date_last(self):
		self.assertEqual(
			self.letter("GB-2026-0005")["info"],
			[
				("Unser Zeichen", "Ausgangsrechnung"),
				("", "RE-2026-0101"),
				("Abteilung", "Vertrieb"),
				("Name", "Max Mustermann"),
				("Telefon", "+49 30 1234567"),
				("E-Mail", "max.mustermann"),
				("", "@beispiel.example"),
				("Datum", "26.11.2026"),
			],
		)

	def test_a_letter_without_a_person_names_only_the_date(self):
		self.assertEqual(self.letter("GB-2026-0008")["info"], [("Datum", "26.11.2026")])

	def test_subject_and_text_are_those_the_owning_app_rendered_and_are_not_rendered_again(self):
		found = self.letter("GB-2026-0005")
		self.assertEqual(found["subject"], "Ihre Rechnung RE-2026-0101")
		self.assertIn("Sehr geehrte Frau Muster,", found["body"])
		self.assertIn("{{ name }}", found["body"])

	def test_pasted_fonts_and_colours_do_not_print(self):
		body = self.letter("GB-2026-0007")["body"]
		for trace in ("font", "color", 'style="font', "Times", "Comic", "MsoNormal", "mso-", "<span"):
			with self.subTest(trace=trace):
				self.assertNotIn(trace, body)
		self.assertIn('<img class="bb-image" src="data:image/png;base64,', body)

	def test_an_empty_letter_is_a_finding_and_has_no_subject(self):
		found = self.letter("GB-2026-0008")
		self.assertEqual(found["subject"], "")
		self.assertEqual(found["findings"], ["Der Brief hat keinen Text."])

	def test_a_complete_letter_has_no_finding(self):
		self.assertEqual(self.letter("GB-2026-0001")["findings"], [])

	def test_the_page_line_names_the_recipient_and_the_date(self):
		self.assertEqual(
			self.letter("GB-2026-0001")["running_title"], "Brief an Kunde Muster AG vom\u00a026.11.2026"
		)
		self.assertEqual(
			self.letter("GB-2026-0006", "en")["running_title"],
			"Letter to Example Trading Inc. dated 26.11.2026",
		)

	def test_saving_a_letter_without_a_subject_warns(self):
		doc = frappe.get_doc(letters.DOCTYPE, "GB-2026-0008")
		frappe.clear_messages()
		with print_language("de"):
			correspondence.warn_without_subject(doc, "validate")
		self.assertTrue(any("keinen Betreff" in str(message) for message in frappe.get_message_log()))

	def test_the_print_format_renders_in_german_and_loads_nothing(self):
		with print_language("de"):
			html = frappe.get_print(letters.DOCTYPE, "GB-2026-0001", "Geschäftsbrief", no_letterhead=0)
		self.assertIn("Ihre Anfrage zur Wartung", html)
		self.assertIn("Unser Zeichen", self.render("GB-2026-0005"))
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])

	def render(self, name: str) -> str:
		with print_language("de"):
			return frappe.get_print(letters.DOCTYPE, name, "Geschäftsbrief", no_letterhead=0)


class DefaultCompanyTest(IntegrationTestCase):
	"""A letter without a company prints with the default company of the site only for a user who may read that
	company."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("DocType", letters.DOCTYPE):
			raise unittest.SkipTest(
				"erpnext_germany is not installed; CI runs this module again after installing it"
			)
		letters.run()

	def setUp(self):
		default = frappe.db.get_single_value("Global Defaults", "default_company")
		frappe.db.set_single_value("Global Defaults", "default_company", documents.COMPANY)
		self.addCleanup(frappe.db.set_single_value, "Global Defaults", "default_company", default)

	def without_company(self, name: str = "GB-2026-0005"):
		doc = frappe.get_doc(letters.DOCTYPE, name)
		doc.company = None
		return doc

	def printed(self) -> tuple[dict, dict]:
		with print_language("de"):
			frame = correspondence.briefbote_business_letter_frame(self.without_company(), 0)
			found = correspondence.briefbote_business_letter(self.without_company())
		return frame, found

	def test_a_user_who_may_read_the_default_company_prints_its_particulars(self):
		frame, found = self.printed()
		self.assertEqual(frame["company"].name, documents.COMPANY)
		self.assertTrue(frame["logo"])
		self.assertTrue(frame["footer"])
		self.assertIn(("Telefon", "+49 30 1234567"), found["info"])

	def test_a_user_who_may_not_read_the_default_company_prints_no_particulars(self):
		with self.set_user(users.restricted_to(documents.SMALL_COMPANY)):
			frame, found = self.printed()
		self.assertEqual(
			(frame["company"].name, frame["logo"], frame["footer"], frame["return_address"]), ("", {}, [], ())
		)
		self.assertNotIn("Telefon", [label for label, _value in found["info"]])
		self.assertNotIn("+49 30 1234567", [value for _label, value in found["info"]])

	def test_a_letter_with_its_own_company_prints_it_for_a_user_limited_to_another(self):
		with self.set_user(users.restricted_to(documents.SMALL_COMPANY)), print_language("de"):
			frame = correspondence.briefbote_business_letter_frame(
				frappe.get_doc(letters.DOCTYPE, "GB-2026-0001"), 0
			)
		self.assertEqual(frame["company"].name, documents.COMPANY)


class LetterImageTest(IntegrationTestCase):
	"""An image of the text prints from a public file or from a file attached to the letter that is printed; whoever
	prints does not change that."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("DocType", letters.DOCTYPE):
			raise unittest.SkipTest(
				"erpnext_germany is not installed; CI runs this module again after installing it"
			)
		letters.run()

	def doc(self, name: str):
		return frappe.get_doc(letters.DOCTYPE, name)

	def image_file(self, private: int, letter: str | None = None, url: str | None = None) -> str:
		"""A File of a picture in a colour of its own, or a further File of the file at url."""
		fields = {"doctype": "File", "is_private": private}
		if url:
			fields["file_url"] = url
		else:
			colour = bytes.fromhex(frappe.generate_hash(length=6))
			fields |= {"file_name": "briefbote-bild.png", "content": documents.png(60, 20, colour)}
		if letter:
			fields |= {"attached_to_doctype": letters.DOCTYPE, "attached_to_name": letter}
		return frappe.get_doc(fields).insert(ignore_permissions=True).file_url

	def assertPrints(self, source: str, letter: str):
		found = correspondence.image(source, self.doc(letter))
		self.assertTrue(found and found.startswith("data:image/png;base64,"), found)

	def test_a_public_image_prints(self):
		self.assertPrints(letters.IMAGE, "GB-2026-0001")
		self.assertPrints(self.image_file(private=0), "GB-2026-0001")

	def test_a_private_image_attached_to_the_letter_prints(self):
		url = self.image_file(private=1, letter="GB-2026-0001")
		self.assertTrue(url.startswith("/private/files/"))
		self.assertPrints(url, "GB-2026-0001")
		self.assertPrints(f"{url}?fid=briefbote", "GB-2026-0001")

	def test_a_private_image_of_another_document_does_not_print(self):
		url = self.image_file(private=1, letter="GB-2026-0003")
		self.assertIsNone(correspondence.image(url, self.doc("GB-2026-0001")))
		self.assertPrints(url, "GB-2026-0003")
		loose = self.image_file(private=1)
		self.assertIsNone(correspondence.image(loose, self.doc("GB-2026-0001")))

	def test_any_file_of_the_url_may_be_the_one_attached_to_the_letter(self):
		url = self.image_file(private=1, letter="GB-2026-0003")
		self.image_file(private=1, letter="GB-2026-0001", url=url)
		self.assertPrints(url, "GB-2026-0001")

	def test_who_prints_does_not_decide_whether_the_image_prints(self):
		own = self.image_file(private=1, letter="GB-2026-0001")
		foreign = self.image_file(private=1, letter="GB-2026-0003")
		with self.set_user(users.restricted_to(documents.SMALL_COMPANY)):
			self.assertPrints(own, "GB-2026-0001")
		self.assertIsNone(correspondence.image(foreign, self.doc("GB-2026-0001")))

	def test_a_private_image_of_another_document_is_left_out_of_the_text(self):
		url = self.image_file(private=1, letter="GB-2026-0003")
		doc = self.doc("GB-2026-0001")
		doc.content_preview = f'<p>Sehr geehrte Frau Muster,</p><p><img src="{url}"></p>'
		with print_language("de"):
			body = correspondence.briefbote_business_letter(doc)["body"]
		self.assertIn("Sehr geehrte Frau Muster,", body)
		self.assertNotIn("<img", body)

	def test_an_image_pasted_into_the_text_prints(self):
		"""The editor puts a pasted image into the text as a data URL; saving the letter stores it as a private File
		attached to the letter and puts its address into the text."""
		pasted = base64.b64encode(documents.png(60, 20, b"\x33\x66\x99")).decode("ascii")
		doc = frappe.get_doc(
			{
				"doctype": letters.DOCTYPE,
				"company": documents.COMPANY,
				"date": letters.WRITTEN,
				"address": "Kunde Muster AG-Billing",
				"contact": "Erika Muster",
				"subject": "Ein Bild im Text",
				"content": f'<p>Sehr geehrte Frau Muster,</p><p><img src="data:image/png;base64,{pasted}"></p>',
			}
		).insert(ignore_permissions=True)
		self.assertIn('src="/private/files/', doc.content_preview)
		with print_language("de"):
			body = correspondence.briefbote_business_letter(doc)["body"]
		self.assertIn('<img class="bb-image" src="data:image/png;base64,', body)
