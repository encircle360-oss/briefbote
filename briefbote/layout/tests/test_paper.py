"""The letter paper of a company as an image: which files the printouts use, and the parts of the sheet each way of
printing paints from them."""

import base64
import re
from decimal import Decimal
from unittest import TestCase

from briefbote.layout import paper
from briefbote.tests import paper_files

A4_SVG = (
	b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 297"><rect width="210" height="12"/></svg>'
)


class JudgeTest(TestCase):
	def test_a_png_a_jpeg_and_an_svg_of_the_sheet_are_used_as_what_they_are(self):
		for kind, content in (
			("image/png", paper_files.png(210, 297)),
			("image/jpeg", paper_files.jpeg(2480, 3508)),
			("image/svg+xml", A4_SVG),
		):
			with self.subTest(kind=kind):
				judged = paper.judge(content)
				self.assertTrue(judged.usable)
				self.assertEqual((judged.kind, judged.problem, judged.fits), (kind, "", True))

	def test_the_kind_is_read_from_the_file_and_never_from_its_name(self):
		self.assertEqual(paper.judge(paper_files.png(210, 297)).kind, "image/png")

	def test_no_file_is_said_as_such(self):
		judged = paper.judge(b"")
		self.assertFalse(judged.usable)
		self.assertEqual(judged.problem, paper.NO_FILE)

	def test_a_file_that_is_no_image_is_not_used(self):
		for content in (
			b"<html><body>not found</body></html>",
			b"%PDF-1.7\n",
			b"\x89PNG\r\n\x1a\n",
			b"GIF89a" + bytes(40),
		):
			with self.subTest(content=content[:8]):
				judged = paper.judge(content)
				self.assertFalse(judged.usable)
				self.assertEqual(judged.problem, paper.NO_IMAGE)

	def test_a_file_too_large_for_every_page_of_a_printout_is_not_used(self):
		content = paper_files.png(210, 297) + bytes(paper.MAX_BYTES)
		self.assertEqual(paper.judge(content).problem, paper.TOO_LARGE)
		self.assertTrue(paper.judge(paper_files.png(210, 297)).usable)

	def test_an_svg_that_would_load_a_file_is_not_used(self):
		for inner in (
			b'<image href="https://example.invalid/logo.png" width="10" height="10"/>',
			b'<image xlink:href="/files/logo.png" width="10" height="10"/>',
			b"<image xlink:href='file:///etc/passwd' width='10' height='10'/>",
			b'<rect width="10" height="10" style="fill: url( https://example.invalid/p.svg#a )"/>',
			b'<style>@import "https://example.invalid/a.css";</style>',
			b'<style>@font-face { font-family: a; src: url("//example.invalid/a.woff"); }</style>',
			b'<use href="other.svg#mark"/>',
			b'<script>fetch("https://example.invalid")</script>',
			b'<foreignObject><iframe src="https://example.invalid"></iframe></foreignObject>',
			b'<?xml-stylesheet href="a.css"?>',
		):
			with self.subTest(inner=inner):
				content = A4_SVG.replace(b"<rect", inner + b"<rect", 1)
				judged = paper.judge(content)
				self.assertFalse(judged.usable)
				self.assertEqual(judged.problem, paper.LOADS)

	def test_an_svg_may_refer_to_its_own_parts_and_carry_images_as_data(self):
		inner = (
			b'<defs><linearGradient id="g"/></defs><rect fill="url(#g)" width="5" height="5"/>'
			b'<use xlink:href="#g"/><image href="data:image/png;base64,AAAA" width="5" height="5"/>'
			b'<rect style="fill:url(\'#g\')" width="5" height="5"/>'
		)
		self.assertTrue(paper.judge(A4_SVG.replace(b"<rect", inner + b"<rect", 1)).usable)

	def test_an_svg_prints_from_its_root_element_on_with_a_size_of_its_own(self):
		"""Without width and height an SVG has no size, and wkhtmltopdf prints it narrow (briefbote/layout/logo.py)."""
		judged = paper.judge(
			b'<?xml version="1.0"?><!DOCTYPE svg SYSTEM "a.dtd"><!-- made by a tool -->' + A4_SVG
		)
		self.assertTrue(judged.content.startswith(b'<svg width="210" height="297"'))

	def test_an_image_of_other_proportions_is_used_and_said_not_to_fit(self):
		for content in (
			paper_files.png(297, 210),
			paper_files.png(216, 279),
			b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"/>',
		):
			with self.subTest(content=content[:20]):
				judged = paper.judge(content)
				self.assertTrue(judged.usable)
				self.assertFalse(judged.fits)

	def test_the_proportions_of_a_scan_may_be_off_by_a_pixel(self):
		self.assertTrue(paper.judge(paper_files.png(1240, 1754)).fits)
		self.assertTrue(paper.judge(paper_files.png(2481, 3507)).fits)
		self.assertTrue(paper.judge(paper_files.png(595, 842)).fits)


class SheetTest(TestCase):
	FIRST = paper.judge(paper_files.png(210, 297))
	FOLLOWING = paper.judge(A4_SVG)
	NONE = paper.judge(b"")

	def sheet(self, first=None, following=None) -> dict:
		return paper.sheet(first or self.FIRST, following or self.NONE, top=12, foot=36)

	def test_no_usable_image_of_the_first_page_is_no_letter_paper(self):
		for first in (self.NONE, paper.judge(b"<html/>")):
			with self.subTest(problem=first.problem):
				self.assertEqual(paper.sheet(first, self.FOLLOWING, top=12, foot=36), {})

	def test_one_image_prints_on_every_page(self):
		sheet = self.sheet()
		self.assertFalse(sheet["distinct"])
		self.assertEqual(sheet["following"], sheet["first"])
		self.assertTrue(sheet["first"].startswith("data:image/png;base64,"))
		self.assertEqual(base64.b64decode(sheet["first"].split(",", 1)[1]), self.FIRST.content)

	def test_a_second_image_prints_from_the_second_page_on(self):
		sheet = self.sheet(following=self.FOLLOWING)
		self.assertTrue(sheet["distinct"])
		self.assertTrue(sheet["following"].startswith("data:image/svg+xml;base64,"))
		self.assertNotEqual(sheet["following"], sheet["first"])

	def test_a_second_image_that_cannot_be_used_leaves_the_first_on_every_page(self):
		sheet = self.sheet(following=paper.judge(b"<html/>"))
		self.assertFalse(sheet["distinct"])
		self.assertEqual(sheet["following"], sheet["first"])

	def test_the_sheet_is_cut_where_the_margins_of_the_page_end(self):
		"""The text of a page is as high as the sheet less the top margin and the zone of the foot."""
		sheet = self.sheet()
		self.assertEqual((sheet["width"], sheet["height"]), (210, 297))
		self.assertEqual((sheet["top"], sheet["body"], sheet["foot"]), (12, 249, 36))
		self.assertEqual(sheet["foot_top"], 261)

	def test_the_tile_of_the_text_area_shows_the_image_between_the_margins(self):
		"""wkhtmltopdf repeats a background down the document; the tile is as high as the text of a page and shows the
		part of the image of the following pages that lies there."""
		sheet = self.sheet(following=self.FOLLOWING)
		self.assertTrue(sheet["tile"].startswith("data:image/svg+xml;base64,"))
		tile = base64.b64decode(sheet["tile"].split(",", 1)[1]).decode()
		self.assertIn('width="210mm" height="249mm" viewBox="0 12 210 249"', tile)
		self.assertIn('<image xlink:href="data:image/svg+xml;base64,', tile)
		self.assertIn('x="0" y="0" width="210" height="297" preserveAspectRatio="none"', tile)
		inner = re.search(r'xlink:href="data:image/svg\+xml;base64,([^"]+)"', tile).group(1)
		self.assertEqual(base64.b64decode(inner), self.FOLLOWING.content)

	def test_the_tile_of_one_image_is_cut_from_that_image(self):
		tile = base64.b64decode(self.sheet()["tile"].split(",", 1)[1]).decode()
		self.assertIn('xlink:href="data:image/png;base64,', tile)

	def test_margins_in_fractions_of_a_millimetre_stay_exact(self):
		sheet = paper.sheet(self.FIRST, self.NONE, top=Decimal("12.5"), foot=Decimal("35.25"))
		self.assertEqual((sheet["body"], sheet["foot_top"]), (Decimal("249.25"), Decimal("261.75")))

	def test_nothing_of_a_file_but_its_data_reaches_the_stylesheet(self):
		"""A data URL of base64 holds no character that ends a CSS url() or an attribute."""
		sheet = self.sheet(following=self.FOLLOWING)
		for key in ("first", "following", "tile"):
			with self.subTest(key=key):
				self.assertRegex(sheet[key], r"^data:image/(png|jpeg|svg\+xml);base64,[A-Za-z0-9+/=]+$")


class StationeryTest(TestCase):
	def test_the_image_counts_only_where_the_settings_choose_it(self):
		self.assertTrue(paper.chosen(paper.IMAGE))
		for stationery in ("Blank paper", "Pre-printed letter paper", None, ""):
			with self.subTest(stationery=stationery):
				self.assertFalse(paper.chosen(stationery))
