from dataclasses import replace
from unittest import TestCase

from briefbote.layout import font, paper
from briefbote.setup import check
from briefbote.setup.check import Company, Finding

COMPLETE = Company(
	name="Beispiel GmbH",
	has_settings=True,
	blank_paper=True,
	logo=True,
	address=True,
	registered_office=True,
	register=True,
	management=True,
	vat_id=True,
	tax_number=True,
	bank_accounts=1,
	unmapped_sales=(),
	unmapped_purchase=(),
)


class CheckTest(TestCase):
	def test_a_complete_company_lacks_nothing(self):
		self.assertEqual(check.findings(COMPLETE), [])

	def test_advance_invoices_switched_on_point_to_the_warnings_of_their_page(self):
		"""docs/anzahlungsrechnung.md: the VAT of an advance twice in the books of ERPNext, no e-invoice."""
		self.assertEqual(
			check.findings(replace(COMPLETE, advance_invoices=True)),
			[Finding(check.INFO, check.ADVANCE_INVOICES, ())],
		)

	def test_without_settings_the_company_prints_with_the_defaults(self):
		company = Company(name="Beispiel GmbH", has_settings=False)
		self.assertIn(Finding(check.ERROR, check.NO_SETTINGS, ("Beispiel GmbH",)), check.findings(company))

	def test_names_each_missing_particular_of_the_company(self):
		company = Company(
			name="Beispiel GmbH",
			has_settings=True,
			blank_paper=True,
			logo=False,
			address=False,
			registered_office=False,
			register=False,
			management=False,
			vat_id=False,
			tax_number=False,
			bank_accounts=0,
			unmapped_sales=("Nullsteuersatz nach § 12 Abs. 3 UStG - BSP",),
			unmapped_purchase=("Lieferung aus der EU - BSP",),
		)
		self.assertEqual(
			check.findings(company),
			[
				Finding(check.ERROR, check.NO_ADDRESS, ()),
				Finding(check.ERROR, check.NO_TAX_ID, ()),
				Finding(check.WARNING, check.NO_REGISTERED_OFFICE, ()),
				Finding(check.WARNING, check.NO_REGISTER, ()),
				Finding(check.WARNING, check.NO_MANAGEMENT, ()),
				Finding(check.WARNING, check.NO_BANK, ()),
				Finding(check.INFO, check.NO_LOGO, ()),
				Finding(check.WARNING, check.UNMAPPED_SALES, ("Nullsteuersatz nach § 12 Abs. 3 UStG - BSP",)),
				Finding(check.INFO, check.UNMAPPED_PURCHASE, ("Lieferung aus der EU - BSP",)),
			],
		)

	def test_on_pre_printed_paper_the_paper_carries_logo_and_particulars(self):
		company = Company(
			name="Beispiel GmbH",
			has_settings=True,
			blank_paper=False,
			address=True,
			vat_id=True,
		)
		self.assertEqual(check.findings(company), [Finding(check.WARNING, check.NO_BANK, ())])

	def test_one_of_steuernummer_and_vat_id_is_enough(self):
		self.assertEqual(check.findings(replace(COMPLETE, vat_id=False)), [])


class LetterheadCheckTest(TestCase):
	def test_a_logo_that_cannot_be_read_or_has_no_size_is_a_warning(self):
		found = check.findings(replace(COMPLETE, logo_readable=False))
		self.assertEqual(found, [Finding(check.WARNING, check.LOGO_UNREADABLE, ())])

	def test_a_logo_on_pre_printed_paper_does_not_print(self):
		self.assertEqual(check.findings(replace(COMPLETE, blank_paper=False, logo_readable=False)), [])

	def test_particulars_that_need_more_than_four_lines_in_a_block_of_the_foot_are_a_warning(self):
		found = check.findings(
			replace(COMPLETE, foot_overflows=(("Register and Management", "5", "English"),))
		)
		self.assertEqual(
			found, [Finding(check.WARNING, check.FOOT_TOO_LONG, ("Register and Management", "5", "English"))]
		)

	def test_pre_printed_paper_has_no_foot_to_fit(self):
		found = check.findings(
			replace(
				COMPLETE, blank_paper=False, foot_overflows=(("Register and Management", "5", "English"),)
			)
		)
		self.assertNotIn(check.FOOT_TOO_LONG, [finding.text for finding in found])

	def test_a_return_address_that_does_not_fit_the_remarks_zone_is_a_warning(self):
		found = check.findings(replace(COMPLETE, return_address_fits=False))
		self.assertEqual(found, [Finding(check.WARNING, check.RETURN_ADDRESS_TOO_LONG, ())])


class CompanyFontCheckTest(TestCase):
	"""The font of the company: what keeps the printouts from using it, and what its files say about it."""

	GOOD = font.Judged(font.Font(1000, dict.fromkeys(font.REQUIRED, 600)))
	REGULAR, BOLD = "Schriftdatei normal", "Schriftdatei fett"

	def found(self, regular: font.Judged, bold: font.Judged) -> list[Finding]:
		files = ((self.REGULAR, regular), (self.BOLD, bold))
		return check.findings(replace(COMPLETE, font_files=files))

	def test_two_good_files_are_no_finding(self):
		self.assertEqual(self.found(self.GOOD, self.GOOD), [])

	def test_a_missing_file_is_a_warning_and_the_printouts_use_inter(self):
		self.assertEqual(
			self.found(self.GOOD, font.Judged(None, font.NO_FILE)),
			[Finding(check.WARNING, check.FONT_NO_FILE, (self.BOLD,))],
		)

	def test_each_file_that_cannot_be_used_is_named_with_its_reason(self):
		lacking = font.Judged(
			font.Font(1000, {char: 600 for char in font.REQUIRED if char not in "ß€"}), font.LACKS
		)
		self.assertEqual(
			self.found(font.Judged(None, font.TOO_LARGE), font.Judged(None, font.NO_FONT)),
			[
				Finding(check.WARNING, check.FONT_TOO_LARGE, (self.REGULAR,)),
				Finding(check.WARNING, check.FONT_NO_FONT, (self.BOLD,)),
			],
		)
		self.assertEqual(
			self.found(lacking, self.GOOD), [Finding(check.WARNING, check.FONT_LACKS, (self.REGULAR, "ß €"))]
		)

	def test_digits_of_different_widths_are_a_warning(self):
		proportional = font.Judged(font.Font(1000, dict.fromkeys(font.REQUIRED, 600) | {"1": 380}))
		self.assertEqual(
			self.found(proportional, self.GOOD), [Finding(check.WARNING, check.FONT_DIGITS, (self.REGULAR,))]
		)

	def test_a_font_that_forbids_embedding_is_a_warning(self):
		restricted = font.Judged(font.Font(1000, dict.fromkeys(font.REQUIRED, 600), restricted=True))
		self.assertEqual(
			self.found(self.GOOD, restricted), [Finding(check.WARNING, check.FONT_RESTRICTED, (self.BOLD,))]
		)

	def test_a_font_the_printouts_do_not_use_is_not_judged_further(self):
		proportional = font.Judged(font.Font(1000, dict.fromkeys(font.REQUIRED, 600) | {"1": 380}))
		self.assertEqual(
			self.found(proportional, font.Judged(None, font.NO_FILE)),
			[Finding(check.WARNING, check.FONT_NO_FILE, (self.BOLD,))],
		)

	def test_another_font_has_no_files_to_judge(self):
		self.assertEqual(check.findings(replace(COMPLETE, font_files=())), [])


class LetterPaperCheckTest(TestCase):
	"""The letter paper as an image: which file the printouts cannot use, and what the app cannot see in an image."""

	GOOD = paper.Judged(b"image", "image/png")
	FIRST, FOLLOWING, FOOTER = "Briefpapier erste Seite", "Briefpapier Folgeseiten", "Fuß der App drucken"
	IMAGE = replace(COMPLETE, blank_paper=False, logo=False, paper_footer_label="Fuß der App drucken")

	def found(self, first: paper.Judged, following: paper.Judged, **values) -> list[Finding]:
		images = ((self.FIRST, first), (self.FOLLOWING, following))
		return check.findings(replace(self.IMAGE, paper_images=images, **values))

	def test_with_the_footer_of_the_app_the_check_says_what_it_cannot_see(self):
		self.assertEqual(
			self.found(self.GOOD, self.GOOD), [Finding(check.INFO, check.PAPER_FOOTER_ON, (self.FOOTER,))]
		)

	def test_one_image_for_every_page_is_no_finding(self):
		self.assertEqual(
			self.found(self.GOOD, paper.Judged(problem=paper.NO_FILE)),
			[Finding(check.INFO, check.PAPER_FOOTER_ON, (self.FOOTER,))],
		)

	def test_without_the_footer_of_the_app_the_image_has_to_carry_the_particulars(self):
		"""The app prints no footer then and judges none: the particulars it does not print are not its findings."""
		bare = replace(self.IMAGE, registered_office=False, register=False, management=False)
		images = ((self.FIRST, self.GOOD), (self.FOLLOWING, self.GOOD))
		self.assertEqual(
			check.findings(
				replace(bare, paper_images=images, paper_footer=False, foot_overflows=(("A", "5", "B"),))
			),
			[Finding(check.WARNING, check.PAPER_FOOTER_OFF, (self.FOOTER,))],
		)

	def test_with_the_footer_of_the_app_its_particulars_are_judged_as_on_blank_paper(self):
		bare = replace(self.IMAGE, register=False, foot_overflows=(("A", "5", "B"),))
		images = ((self.FIRST, self.GOOD), (self.FOLLOWING, self.GOOD))
		self.assertEqual(
			check.findings(replace(bare, paper_images=images)),
			[
				Finding(check.WARNING, check.NO_REGISTER, ()),
				Finding(check.WARNING, check.FOOT_TOO_LONG, ("A", "5", "B")),
				Finding(check.INFO, check.PAPER_FOOTER_ON, (self.FOOTER,)),
			],
		)

	def test_the_image_needs_no_logo(self):
		self.assertNotIn(
			Finding(check.INFO, check.NO_LOGO, ()),
			self.found(self.GOOD, self.GOOD, logo=False, logo_readable=False),
		)

	def test_without_an_image_of_the_first_page_the_printouts_are_those_of_blank_paper(self):
		for problem, text in (
			(paper.NO_FILE, check.PAPER_NO_FILE),
			(paper.TOO_LARGE, check.PAPER_TOO_LARGE),
			(paper.NO_IMAGE, check.PAPER_NO_IMAGE),
			(paper.LOADS, check.PAPER_LOADS),
		):
			with self.subTest(problem=problem):
				self.assertEqual(
					self.found(paper.Judged(problem=problem), self.GOOD, register=False, paper_footer=False),
					[
						Finding(check.WARNING, check.NO_REGISTER, ()),
						Finding(check.INFO, check.NO_LOGO, ()),
						Finding(check.WARNING, text, (self.FIRST,)),
						Finding(check.WARNING, check.PAPER_BLANK, ()),
					],
				)

	def test_an_image_of_the_following_pages_that_cannot_be_used_is_named(self):
		self.assertEqual(
			self.found(self.GOOD, paper.Judged(problem=paper.NO_IMAGE)),
			[
				Finding(check.WARNING, check.PAPER_NO_IMAGE, (self.FOLLOWING,)),
				Finding(check.INFO, check.PAPER_FOOTER_ON, (self.FOOTER,)),
			],
		)

	def test_an_image_of_other_proportions_is_named(self):
		wide = paper.Judged(b"image", "image/png", fits=False)
		self.assertEqual(
			self.found(wide, self.GOOD),
			[
				Finding(check.WARNING, check.PAPER_PROPORTIONS, (self.FIRST,)),
				Finding(check.INFO, check.PAPER_FOOTER_ON, (self.FOOTER,)),
			],
		)

	def test_other_paper_has_no_images_to_judge(self):
		self.assertEqual(check.findings(replace(COMPLETE, paper_images=())), [])
		self.assertEqual(check.findings(replace(COMPLETE, blank_paper=False, logo=False, register=False)), [])
