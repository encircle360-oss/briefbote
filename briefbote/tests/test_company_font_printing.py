"""The font of a company on a site: the files of the settings reach every printout as data, the lines are measured
with their widths, and a file that cannot be used leaves the printouts in Inter and the check with a finding."""

import base64
import re

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing, setup
from briefbote.layout import font, metrics, theme
from briefbote.setup import check as checks
from briefbote.tests import font_files
from briefbote.tests import print_documents as documents
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT, settings_of

INVOICE = "RE-2026-0101"
FACE = re.compile(
	r'@font-face \{ font-family: "([^"]+)"; font-style: normal; font-weight: (\d+); '
	r'src:  url\(data:font/(ttf|otf);base64,([A-Za-z0-9+/=]+)\) format\("(truetype|opentype)"\); \}'
)
NO_FONT = "/private/files/briefbote-proof-no-font.ttf"
LACKING = "/private/files/briefbote-proof-font-lacking.ttf"
WIDE = "/private/files/briefbote-proof-font-wide.ttf"


class CompanyFontTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		documents.make_file(NO_FONT, b"<html><body>not found</body></html>")
		documents.make_file(LACKING, font_files.small("ABCabc0123456789"))
		documents.make_file(WIDE, font_files.small(font.REQUIRED, dict.fromkeys(font.REQUIRED, 900)))

	def setUp(self):
		self.addCleanup(metrics.use, None)

	def invoice(self):
		return frappe.get_doc("Sales Invoice", INVOICE)

	def letter(self, values: dict) -> dict:
		with print_language("de"), settings_of(documents.COMPANY, values):
			return printing.briefbote_letter(self.invoice())

	def test_the_letter_embeds_both_weights_of_the_company_font_before_inter(self):
		letter = self.letter(documents.COMPANY_FONT)
		faces = FACE.findall(letter["fonts"])
		self.assertEqual(
			[(family, weight, kind, form) for family, weight, kind, _data, form in faces],
			[
				(theme.COMPANY_FAMILY, "400", "ttf", "truetype"),
				(theme.COMPANY_FAMILY, "600", "ttf", "truetype"),
				("Inter Tabular", "400", "ttf", "truetype"),
				("Inter Tabular", "600", "ttf", "truetype"),
			],
		)
		self.assertEqual(base64.b64decode(faces[0][3]), font_files.company("Regular"))
		self.assertEqual(base64.b64decode(faces[1][3]), font_files.company("Bold"))
		self.assertEqual(len(FACE.sub("", letter["fonts"]).strip()), 0)
		self.assertTrue(letter["font_stack"].startswith(f'"{theme.COMPANY_FAMILY}", "Inter Tabular", '))
		self.assertIn('"liga" 0', letter["font_features"])

	def test_inter_and_the_system_font_print_as_before(self):
		inter = self.letter({"font": "Inter (embedded)"})
		system = self.letter({"font": "System sans-serif"})
		self.assertEqual([face[0] for face in FACE.findall(inter["fonts"])], ["Inter Tabular"] * 2)
		self.assertEqual((inter["font_features"], system["font_features"], system["fonts"]), ("", "", ""))

	def test_the_columns_are_as_wide_as_the_company_font_sets_their_figures(self):
		"""The company font of the proof is smaller than Inter by font_files.SMALLER."""
		with print_language("de"):
			inter = printing.briefbote_invoice(self.invoice())["columns"]
			with settings_of(documents.COMPANY, documents.COMPANY_FONT):
				narrow = printing.briefbote_invoice(self.invoice())["columns"]
			again = printing.briefbote_invoice(self.invoice())["columns"]
		self.assertLess(narrow["amount"], inter["amount"])
		self.assertGreater(narrow["description"], inter["description"])
		self.assertEqual(again, inter)

	def test_the_printout_carries_the_font_and_loads_nothing(self):
		with print_language("de"), settings_of(documents.COMPANY, documents.COMPANY_FONT):
			html = frappe.get_print("Sales Invoice", INVOICE, "Rechnung", no_letterhead=0)
		self.assertEqual(len(FACE.findall(html)), 4)
		self.assertIn(f'font-family: "{theme.COMPANY_FAMILY}", "Inter Tabular"', html)
		self.assertIn("font-variant-ligatures: none;", html)
		self.assertEqual(FETCHED.findall(LINK.sub("", SCRIPT.sub("", html))), [])
		self.assertNotIn("briefbote-proof-font", html)

	def test_files_that_cannot_be_used_leave_the_printouts_in_inter(self):
		for name, values in {
			"no files": {"font": "Company font", "font_regular": "", "font_bold": ""},
			"no bold weight": documents.COMPANY_FONT | {"font_bold": ""},
			"no font": documents.COMPANY_FONT | {"font_regular": NO_FONT},
			"lacks characters": documents.COMPANY_FONT | {"font_bold": LACKING},
			"a file that is not there": documents.COMPANY_FONT | {"font_bold": "/private/files/nowhere.ttf"},
			"an address elsewhere": documents.COMPANY_FONT | {"font_bold": "https://fonts.invalid/a.ttf"},
		}.items():
			with self.subTest(files=name):
				letter = self.letter(values)
				self.assertEqual([face[0] for face in FACE.findall(letter["fonts"])], ["Inter Tabular"] * 2)
				self.assertTrue(letter["font_stack"].startswith('"Inter Tabular", '))
				self.assertEqual(letter["font_features"], "")

	def check(self, values: dict) -> dict[str, str]:
		"""The findings of the check but the one on the English foot, which the proof has in every font."""
		foot = checks.FOOT_TOO_LONG.format("Register and Management", "5", "English")
		with settings_of(documents.COMPANY, values):
			found = setup.check(documents.COMPANY)
		return {finding["message"]: finding["level"] for finding in found if finding["message"] != foot}

	def test_the_check_has_nothing_to_say_about_the_company_font_of_the_proof(self):
		self.assertEqual(self.check(documents.COMPANY_FONT), {})

	def test_the_check_names_the_file_that_cannot_be_used_and_why(self):
		self.assertEqual(
			self.check(documents.COMPANY_FONT | {"font_regular": NO_FONT, "font_bold": ""}),
			{
				checks.FONT_NO_FONT.format("Font File Regular"): "warning",
				checks.FONT_NO_FILE.format("Font File Bold"): "warning",
			},
		)
		self.assertEqual(
			self.check(documents.COMPANY_FONT | {"font_bold": LACKING}),
			{
				checks.FONT_LACKS.format(
					"Font File Bold", " ".join(sorted(set(font.REQUIRED) - set("ABCabc0123456789")))
				): "warning"
			},
		)

	def test_the_check_measures_the_foot_with_the_company_font(self):
		"""Wide letters wrap a line of the foot earlier: the German foot of the proof fits four lines in Inter and
		needs more in a font whose every letter is 0.9 em wide."""
		wide = self.check({"font": "Company font", "font_regular": WIDE, "font_bold": WIDE})
		self.assertEqual([message for message in self.check({}) if "German" in message], [])
		self.assertTrue([message for message in wide if "German" in message and "footer" in message], wide)
