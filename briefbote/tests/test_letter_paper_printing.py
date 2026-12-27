"""The letter paper of a company as an image on a site: the images of the settings lie behind every page of a
printout, in the way of its generator, the content stands as on pre-printed paper, and an image that cannot be used
leaves the printouts those of blank paper."""

import re
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import print_language

from briefbote.briefbote import printing, setup
from briefbote.layout import medium, paper
from briefbote.setup import check as checks
from briefbote.tests import paper_files
from briefbote.tests import print_documents as documents
from briefbote.tests.print_proof import FETCHED, LINK, SCRIPT, settings_of

INVOICE = "RE-2026-0101"
ONE_IMAGE = documents.LETTER_PAPER | {"paper_following": ""}
NO_IMAGE = "/files/briefbote-proof-no-paper.png"
LOADING = "/files/briefbote-proof-paper-loading.svg"
WIDE = "/files/briefbote-proof-paper-wide.png"
HEAD = re.compile(r'<div id="header-html"[^>]*>(.*?)\n</div>\n', re.DOTALL)
FOOT = re.compile(r'<div id="footer-html"[^>]*>(.*?)\n</div>\n', re.DOTALL)
DATA = re.compile(r"data:image/[a-z+]+;base64,[A-Za-z0-9+/=]+")


def part(html: str, pattern: re.Pattern) -> str:
	found = pattern.search(html)
	return found.group(1) if found else ""


class LetterPaperTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		documents.make_file(NO_IMAGE, b"<html><body>not found</body></html>")
		documents.make_file(
			LOADING,
			paper_files.svg().replace(b"</svg>", b'<image href="https://example.invalid/a.png"/></svg>'),
		)
		documents.make_file(WIDE, paper_files.png(297, 210))

	def invoice(self):
		return frappe.get_doc("Sales Invoice", INVOICE)

	def letter(self, values: dict, no_letterhead: int = 0, generator: str = "") -> dict:
		with (
			print_language("de"),
			settings_of(documents.COMPANY, values),
			patch.dict(frappe.form_dict, {"pdf_generator": generator}),
		):
			return printing.briefbote_letter(self.invoice(), no_letterhead)

	def html(self, values: dict, generator: str, way: str = medium.PDF) -> str:
		"""The printout of the invoice on the way of a PDF generator, of the preview or of the print of a browser,
		which the app tells apart by the path of the request (briefbote/layout/medium.py)."""
		with (
			print_language("de"),
			settings_of(documents.COMPANY, values),
			patch.object(printing.medium, "medium", return_value=way),
		):
			html = frappe.get_print("Sales Invoice", INVOICE, "Rechnung", pdf_generator=generator)
		return LINK.sub("", SCRIPT.sub("", html))

	def test_the_content_stands_as_on_pre_printed_paper_and_the_images_lie_behind_it(self):
		letter = self.letter(documents.LETTER_PAPER)
		self.assertFalse(letter["own_paper"])
		self.assertEqual(letter["logo"], {})
		sheet = letter["paper"]
		self.assertTrue(sheet["distinct"])
		self.assertTrue(sheet["first"].startswith("data:image/png;base64,"))
		self.assertTrue(sheet["following"].startswith("data:image/svg+xml;base64,"))
		self.assertEqual((sheet["top"], sheet["body"], sheet["foot"]), (12, 249, 36))

	def test_the_footer_of_the_app_prints_on_the_image_unless_switched_off(self):
		self.assertTrue(self.letter(documents.LETTER_PAPER)["footer"])
		self.assertEqual(self.letter(documents.LETTER_PAPER | {"paper_footer": 0})["footer"], [])

	def test_one_image_lies_behind_every_page(self):
		sheet = self.letter(ONE_IMAGE)["paper"]
		self.assertFalse(sheet["distinct"])
		self.assertEqual(sheet["following"], sheet["first"])

	def test_other_paper_has_no_image(self):
		for stationery in ("Blank paper", "Pre-printed letter paper"):
			with self.subTest(stationery=stationery):
				letter = self.letter(documents.LETTER_PAPER | {"stationery": stationery})
				self.assertEqual(letter["paper"], {})
				self.assertEqual(letter["own_paper"], stationery == "Blank paper")

	def test_a_printout_for_pre_printed_paper_leaves_the_image_out(self):
		"""„No Letterhead“ in the print view: the sheet in the printer carries what the image shows."""
		letter = self.letter(documents.LETTER_PAPER, no_letterhead=1)
		self.assertEqual(letter["paper"], {})
		self.assertFalse(letter["own_paper"])
		self.assertEqual(letter["footer"], [])

	def test_without_a_usable_image_of_the_first_page_the_printouts_are_those_of_blank_paper(self):
		for name, values in {
			"no file": documents.LETTER_PAPER | {"paper_first": ""},
			"no image": documents.LETTER_PAPER | {"paper_first": NO_IMAGE},
			"an svg that loads": documents.LETTER_PAPER | {"paper_first": LOADING},
			"a file that is not there": documents.LETTER_PAPER | {"paper_first": "/files/nowhere.png"},
			"an address elsewhere": documents.LETTER_PAPER | {"paper_first": "https://example.invalid/a.png"},
		}.items():
			with self.subTest(image=name):
				letter = self.letter(values | {"paper_footer": 0})
				self.assertEqual(letter["paper"], {})
				self.assertTrue(letter["own_paper"])
				self.assertTrue(letter["logo"])
				self.assertTrue(letter["footer"])

	def test_the_chromium_based_generator_gets_the_image_fixed_to_the_page_and_in_its_foot(self):
		html = self.html(documents.LETTER_PAPER, "chrome")
		sheet = self.letter(documents.LETTER_PAPER)["paper"]
		body = HEAD.sub("", FOOT.sub("", html))
		self.assertIn(f'<div class="bb-paper-fixed"><img src="{sheet["following"]}" alt=""></div>', body)
		self.assertIn(f'<div class="bb-paper-page"><img src="{sheet["first"]}" alt=""></div>', body)
		self.assertNotIn('id="header-html"', html.replace(part(html, FOOT), ""))
		foot = part(html, FOOT)
		self.assertIn(
			f'<div class="bb-paper-foot bb-paper-first"><img src="{sheet["first"]}" alt=""></div>', foot
		)
		self.assertIn(
			f'<div class="bb-paper-foot bb-paper-following"><img src="{sheet["following"]}" alt=""></div>',
			foot,
		)
		self.assertNotIn("<script", foot)
		self.assertNotIn(sheet["tile"], html)
		self.assertNotIn('class="bb-brand', html)

	def test_wkhtmltopdf_gets_the_sheet_in_three_parts(self):
		"""The top margin in its running head, the zone of the foot in its running foot, the area of the text as the
		background of the root of the document, which repeats at the height of a page in whole pixels and which a
		block at the end fills up to the end of the last page. Head and foot carry the same stylesheet and say by a
		script that they are parts."""
		html = self.html(documents.LETTER_PAPER | {"print_fold_marks": 0}, "wkhtmltopdf")
		sheet = self.letter(documents.LETTER_PAPER)["paper"]
		head, foot = part(html, HEAD), part(html, FOOT)
		for name, running in (("top", head), ("foot", foot)):
			with self.subTest(part=name):
				self.assertIn(
					f'<div class="bb-paper-{name} bb-paper-first"><img src="{sheet["first"]}" alt=""></div>',
					running,
				)
				self.assertIn(
					f'<div class="bb-paper-{name} bb-paper-following"><img src="{sheet["following"]}" alt=""></div>',
					running,
				)
				self.assertEqual(running.count("<script>"), 1)
				self.assertIn('document.documentElement.className += " bb-paper-part"', running)
				self.assertIn("bb-paper-later", running)
		body = HEAD.sub("", FOOT.sub("", html))
		style = re.sub(r"\s+", " ", body.rpartition("</style>")[0])
		self.assertIn(f"html {{ background-image: url({sheet['tile']}) !important;", style)
		self.assertIn("background-size: 210mm 942px;", style)
		self.assertIn("html.bb-paper-part { background-image: none !important; }", style)
		self.assertIn(f'<div class="bb-paper-page"><img src="{sheet["first"]}" alt=""></div>', body)
		self.assertNotIn('class="bb-paper-fixed"', html)
		self.assertTrue(body.rstrip().endswith("</html>"))
		self.assertEqual(html.count('<div class="bb-paper-end"></div>'), 1)
		self.assertLess(html.index('id="footer-html"'), html.index('<div class="bb-paper-end"></div>'))

	def test_one_image_needs_no_choice_between_pages(self):
		for generator in ("chrome", "wkhtmltopdf"):
			with self.subTest(generator=generator):
				html = self.html(ONE_IMAGE, generator)
				self.assertNotIn("bb-paper-following", html.split("</style>")[-1])
				self.assertNotIn("bb-paper-later", part(html, FOOT))
				self.assertEqual(part(html, FOOT).count("<script>"), int(generator == "wkhtmltopdf"))
				self.assertNotIn('class="bb-paper-page"', html)

	def test_both_generators_leave_the_text_the_same_height_of_the_page(self):
		"""The foot of a page with an image is as high as the zone of the foot, so that the image reaches the edge of
		the sheet; the Chromium-based generator sets its bottom margin below the foot."""
		chrome = self.letter(documents.LETTER_PAPER, generator="chrome")
		wkhtmltopdf = self.letter(documents.LETTER_PAPER, generator="wkhtmltopdf")
		self.assertEqual(wkhtmltopdf["bottom"], 36)
		self.assertEqual(chrome["paper"]["foot_pixels"], 136)
		self.assertAlmostEqual(chrome["bottom"] + 136 * 25.4 / 96, 36, places=3)
		self.assertGreaterEqual(chrome["bottom"], 0)
		self.assertEqual(self.letter({}, generator="chrome")["bottom"], printing.BOTTOM_MARGIN["chrome"])

	def test_a_printout_carries_the_images_as_data_and_loads_nothing(self):
		for generator in ("chrome", "wkhtmltopdf"):
			with self.subTest(generator=generator):
				html = self.html(documents.LETTER_PAPER, generator)
				self.assertEqual(FETCHED.findall(html), [])
				self.assertNotIn("briefbote-proof-paper", html)

	def test_the_preview_shows_the_first_page_and_the_browser_prints_the_image_on_every_page(self):
		screen = self.html(documents.LETTER_PAPER, "", medium.SCREEN)
		browser = self.html(documents.LETTER_PAPER, "", medium.BROWSER)
		self.assertIn('class="bb-paper-page"', screen)
		self.assertNotIn('class="bb-paper-fixed"', screen)
		self.assertIn('class="bb-paper-fixed"', browser)
		self.assertIn('class="bb-paper-page"', browser)
		for html in (screen, browser):
			self.assertNotIn("bb-paper-foot", html.split("</style>")[-1])

	def test_the_browser_shows_the_page_before_it_prints_it(self):
		"""The page a browser prints stands on the screen first: there an image fixed to the page would stick to the
		window, so the image of the first page shows, also where one image serves every page; the print carries
		the top margin and the zone of the foot in the margin boxes of the page."""
		for values in (documents.LETTER_PAPER, documents.LETTER_PAPER | {"paper_following": ""}):
			with self.subTest(following=values["paper_following"]):
				browser = self.html(values, "", medium.BROWSER)
				self.assertIn('class="bb-paper-page"', browser)
				style = re.sub(r"\s+", " ", browser.rpartition("</style>")[0])
				self.assertIn("@media screen { .bb-paper-fixed { display: none; } }", style)
				self.assertRegex(style, r"@page \{ @top-center \{ background-image: url\(data:image/")
				self.assertRegex(style, r"@page \{ @bottom-right \{ background-image: url\(data:image/")
		one = re.sub(r"\s+", " ", browser.rpartition("</style>")[0])
		self.assertIn("@media print { .bb-paper-page { display: none; } }", one)
		self.assertNotIn("@page :first", one)

	def check(self, values: dict) -> dict[str, str]:
		foot = checks.FOOT_TOO_LONG.format("Register and Management", "5", "English")
		with settings_of(documents.COMPANY, values):
			found = setup.check(documents.COMPANY)
		return {finding["message"]: finding["level"] for finding in found if finding["message"] != foot}

	def test_the_check_says_what_it_cannot_see_in_the_image(self):
		label = "Print Footer on Letter Paper Image"
		self.assertEqual(self.check(documents.LETTER_PAPER), {checks.PAPER_FOOTER_ON.format(label): "info"})
		self.assertEqual(
			self.check(documents.LETTER_PAPER | {"paper_footer": 0}),
			{checks.PAPER_FOOTER_OFF.format(label): "warning"},
		)

	def test_the_check_names_the_image_that_cannot_be_used(self):
		self.assertEqual(
			self.check(documents.LETTER_PAPER | {"paper_first": LOADING}),
			{
				checks.PAPER_LOADS.format("Letter Paper First Page"): "warning",
				checks.PAPER_BLANK: "warning",
			},
		)
		found = self.check(documents.LETTER_PAPER | {"paper_first": WIDE, "paper_following": NO_IMAGE})
		self.assertEqual(found.get(checks.PAPER_PROPORTIONS.format("Letter Paper First Page")), "warning")
		self.assertEqual(found.get(checks.PAPER_NO_IMAGE.format("Letter Paper Following Pages")), "warning")

	def test_the_core_and_the_settings_name_the_paper_alike(self):
		options = frappe.get_meta("Business Document Settings").get_field("stationery").options.split("\n")
		self.assertIn(paper.IMAGE, options)
