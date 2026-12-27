from decimal import Decimal
from unittest import TestCase

from briefbote.layout import letter, metrics
from briefbote.layout.letter import Bank, Company, Party

GERMAN = {
	"Managing Directors:": "Geschäftsführer:",
	"Managing Director:": "Geschäftsführer:",
	"Registered Office: {0}": "Sitz: {0}",
	"Chair of the Supervisory Board: {0}": "Vorsitz des Aufsichtsrats: {0}",
	"Executive Board:": "Vorstand:",
	"VAT ID: {0}": "USt-IdNr.: {0}",
	"Tax Number: {0}": "Steuernummer: {0}",
	"Phone {0}": "Telefon {0}",
	"Germany": "Deutschland",
	"Austria": "Österreich",
}


def german(text: str) -> str:
	return GERMAN.get(text, text)


COMPANY = Company(
	name="Beispiel GmbH",
	street="Musterweg 1",
	pincode="12345",
	city="Musterstadt",
	country="Germany",
	phone="+49 30 1234567",
	email="info@beispiel.example",
	website="www.beispiel.example",
	registered_office="Musterstadt",
	register_court="Amtsgericht Musterstadt",
	register_number="HRB 99999",
	managing_directors=("Erika Mustermann", "Max Mustermann"),
	vat_id="DE000000000",
	tax_number="12/345/67890",
	banks=(Bank(name="Musterbank", iban="DE02120300000000202051", bic="BYLADEM1001"),),
)


class SenderLineTest(TestCase):
	def test_names_the_company_and_its_address_in_one_line(self):
		self.assertEqual(letter.sender_line(COMPANY), "Beispiel GmbH · Musterweg 1 · 12345 Musterstadt")

	def test_leaves_out_what_the_company_lacks(self):
		bare = Company(name="Beispiel GmbH")
		self.assertEqual(letter.sender_line(bare), "Beispiel GmbH")
		self.assertEqual(
			letter.sender_line(Company(name="Beispiel GmbH", city="Musterstadt")),
			"Beispiel GmbH · Musterstadt",
		)


class AddressTest(TestCase):
	def test_a_domestic_address_ends_with_postcode_and_town(self):
		party = Party(
			name="Kunde AG", street="Hauptstraße 5", pincode="54321", city="Beispielstadt", country="Germany"
		)
		self.assertEqual(
			letter.address_lines(party, "Germany", german),
			["Kunde AG", "Hauptstraße 5", "54321 Beispielstadt"],
		)

	def test_a_foreign_address_ends_with_the_country_in_capitals(self):
		party = Party(
			name="Kunde GmbH", street="Ringstraße 1", pincode="1010", city="Wien", country="Austria"
		)
		self.assertEqual(
			letter.address_lines(party, "Germany", german),
			["Kunde GmbH", "Ringstraße 1", "1010 Wien", "ÖSTERREICH"],
		)

	def test_names_the_contact_and_the_second_line_and_skips_what_is_empty(self):
		party = Party(
			name="Kunde AG",
			contact="Frau Dr. Erika Beispiel",
			street="Hauptstraße 5",
			street2="Gebäude B",
			pincode="",
			city="Beispielstadt",
		)
		self.assertEqual(
			letter.address_lines(party, "Germany", german),
			["Kunde AG", "Frau Dr. Erika Beispiel", "Hauptstraße 5", "Gebäude B", "Beispielstadt"],
		)

	def test_keeps_to_six_lines_by_joining_the_second_street_line_to_the_first(self):
		party = Party(
			name="Kunde AG",
			name2="Abteilung Einkauf",
			contact="Frau Erika Beispiel",
			street="Hauptstraße 5",
			street2="Gebäude B",
			pincode="1010",
			city="Wien",
			country="Austria",
		)
		lines = letter.address_lines(party, "Germany", german)
		self.assertEqual(len(lines), 6)
		self.assertEqual(lines[3], "Hauptstraße 5, Gebäude B")


class FootTest(TestCase):
	"""The foot: at most four blocks in the order address, contact, register and management, tax and bank, each at
	most four lines, in equal columns of the type area."""

	def test_gives_the_particulars_of_a_gmbh_in_four_blocks(self):
		self.assertEqual(
			letter.foot_blocks(COMPANY, german),
			[
				# The registered office stands under the address where register and management fill four lines.
				["Beispiel GmbH", "Musterweg 1", "12345 Musterstadt", "Sitz: Musterstadt"],
				["Telefon +49 30 1234567", "info@beispiel.example", "www.beispiel.example"],
				# Court and number do not fit one line of a quarter of the type area and take a line each; the managing
				# directors share a line that wraps like running text.
				[
					"Amtsgericht\u00a0Musterstadt",
					"HRB\u00a099999",
					"Geschäftsführer: Erika\u00a0Mustermann, Max\u00a0Mustermann",
				],
				[
					"USt-IdNr.: DE000000000",
					"Musterbank\u00a0·\u00a0BIC\u00a0BYLADEM1001",
					"IBAN\u00a0DE02\u00a01203\u00a00000\u00a00000\u00a02020\u00a051",
				],
			],
		)
		self.assertEqual(letter.foot_overflows(COMPANY, german), [])

	def test_the_foot_of_a_gmbh_holds_its_seat_court_number_and_every_managing_director(self):
		"""§ 35a Abs. 1 GmbHG: the legal minimum, whatever the foot has to fit."""
		for directors in (
			("Erika Mustermann",),
			COMPANY.managing_directors,
			("Erika Mustermann", "Max Mustermann", "Dr. Anna Beispiel"),
		):
			company = Company(
				**{field: getattr(COMPANY, field) for field in COMPANY.__slots__}
				| {"managing_directors": directors}
			)
			with self.subTest(directors=directors):
				text = " ".join(
					line for block in letter.foot_blocks(company, german) for line in block
				).replace("\u00a0", " ")
				for particular in ("Sitz: Musterstadt", "Amtsgericht Musterstadt", "HRB 99999", *directors):
					self.assertIn(particular, text)

	def test_no_separator_between_two_particulars_ends_or_starts_a_line(self):
		court, number = "Amtsgericht\u00a0Musterstadt", "HRB\u00a099999"
		register = letter.foot_blocks(COMPANY, german)[2]
		self.assertEqual(register[:2], [court, number])
		self.assertIn(f"{court},\u00a0HRB\u00a088888", letter.foot_blocks(AG, german)[1])
		taxes = letter.foot_blocks(COMPANY, german)[3]
		self.assertIn("Musterbank\u00a0·\u00a0BIC\u00a0BYLADEM1001", taxes)

	def test_a_company_with_a_supervisory_board_keeps_its_seat_and_four_lines(self):
		address, register, _taxes = letter.foot_blocks(AG, german)
		self.assertEqual(address[-1], "Sitz: Musterstadt")
		self.assertIn("Vorsitz des Aufsichtsrats: Dr. Hans Beispiel", register)
		self.assertLessEqual(len(register), letter.FOOT_LINES)

	def test_the_seat_stays_in_register_and_management_where_it_fits(self):
		elsewhere = Company(
			name="Beispiel GmbH", city="Berlin", registered_office="Musterstadt", register_number="HRB 1"
		)
		self.assertEqual(letter.foot_blocks(elsewhere, german)[1], ["Sitz: Musterstadt", "HRB\u00a01"])
		one = Company(
			**{field: getattr(COMPANY, field) for field in COMPANY.__slots__}
			| {"managing_directors": ("Erika Mustermann",), "register_court": "AG Musterstadt"}
		)
		self.assertEqual(letter.foot_blocks(one, german)[2][0], "Sitz: Musterstadt")

	def test_a_name_of_the_management_never_breaks(self):
		register = letter.foot_blocks(COMPANY, str)[2]
		self.assertIn("Managing Directors: Erika\u00a0Mustermann, Max\u00a0Mustermann", register)

	def test_a_foot_that_needs_more_than_four_lines_names_the_block_and_its_lines(self):
		"""In English the label of the managing directors takes a line of its own, and the names one each."""
		self.assertEqual(letter.foot_overflows(COMPANY, str), [("Register and Management", 5)])

	def test_the_tax_number_stands_only_without_a_vat_id(self):
		self.assertEqual(
			letter.foot_blocks(Company(name="Beispiel GmbH", tax_number="12/345/67890"), german)[1],
			["Steuernummer: 12/345/67890"],
		)

	def test_the_vat_id_keeps_a_block_of_its_own_without_a_bank(self):
		company = Company(name="Beispiel GmbH", register_number="HRB 99999", vat_id="DE000000000")
		self.assertEqual(
			letter.foot_blocks(company, german),
			[["Beispiel GmbH"], ["HRB\u00a099999"], ["USt-IdNr.: DE000000000"]],
		)

	def test_the_foot_shows_the_first_bank_account(self):
		second = Bank(name="Zweite Bank", iban="DE89370400440532013000")
		company = Company(name="Beispiel GmbH", banks=(*COMPANY.banks, second))
		self.assertEqual(
			letter.foot_blocks(company, german)[1],
			[
				"Musterbank\u00a0·\u00a0BIC\u00a0BYLADEM1001",
				"IBAN\u00a0DE02\u00a01203\u00a00000\u00a00000\u00a02020\u00a051",
			],
		)

	def test_a_long_bank_gives_its_vat_id_to_the_register_or_leaves_out_its_name(self):
		long = Bank(
			name="Volks- und Raiffeisenbank Musterstadt-Beispielhausen eG",
			iban="FR7630006000011234567890189",
			bic="GENODEF1XYZ",
		)
		small = Company(name="Beispiel GmbH", register_number="HRB 1", vat_id="DE000000000", banks=(long,))
		register, taxes = letter.foot_blocks(small, german)[1:]
		self.assertEqual(register, ["HRB\u00a01", "USt-IdNr.: DE000000000"])
		self.assertEqual(taxes[:2], [long.name, "BIC\u00a0GENODEF1XYZ"])
		full = Company(**{field: getattr(COMPANY, field) for field in COMPANY.__slots__} | {"banks": (long,)})
		taxes = letter.foot_blocks(full, german)[3]
		self.assertEqual(taxes[:2], ["USt-IdNr.: DE000000000", "BIC\u00a0GENODEF1XYZ"])
		self.assertNotIn(long.name, taxes)
		self.assertTrue(taxes[2].startswith("IBAN\u00a0FR76 3000"))

	def test_a_long_bank_without_a_bic_keeps_its_name(self):
		long = Bank(
			name="Volks- und Raiffeisenbank Musterstadt-Beispielhausen eG", iban="FR7630006000011234567890189"
		)
		full = Company(
			**{field: getattr(COMPANY, field) for field in COMPANY.__slots__}
			| {"banks": (long,), "executive_board": ("Dr. Hans Beispiel",)}
		)
		self.assertIn(long.name, letter.foot_blocks(full, german)[-1])

	def test_a_bank_without_name_or_bic_prints_what_it_has(self):
		company = Company(name="Beispiel GmbH", banks=(Bank(iban="DE02 1203 0000 0000 2020 51"),))
		self.assertEqual(
			letter.foot_blocks(company, german)[1],
			["IBAN\u00a0DE02\u00a01203\u00a00000\u00a00000\u00a02020\u00a051"],
		)

	def test_leaves_out_empty_blocks(self):
		self.assertEqual(letter.foot_blocks(Company(name="Beispiel e.K."), german), [["Beispiel e.K."]])

	def test_a_line_wraps_at_its_spaces_and_counts_its_lines(self):
		self.assertEqual(letter.wrapped_lines(["kurz", "x" * 200], Decimal(40)), 2)
		words = " ".join(["Wort"] * 30)
		self.assertGreater(letter.wrapped_lines([words], Decimal(40)), 2)
		self.assertEqual(letter.wrapped_lines(["Erika\u00a0Mustermann"], Decimal(40)), 1)


AG = Company(
	name="Beispiel AG",
	street="Musterweg 1",
	pincode="12345",
	city="Musterstadt",
	registered_office="Musterstadt",
	register_court="Amtsgericht Musterstadt",
	register_number="HRB 88888",
	executive_board=("Erika Mustermann (Vorsitzende)", "Max Mustermann"),
	supervisory_chair="Dr. Hans Beispiel",
	vat_id="DE000000000",
)


class IbanTest(TestCase):
	def test_groups_an_iban_by_four(self):
		self.assertEqual(letter.iban("de02120300000000202051"), "DE02 1203 0000 0000 2020 51")
		self.assertEqual(letter.iban(" DE02 1203 0000 0000 2020 51 "), "DE02 1203 0000 0000 2020 51")
		self.assertEqual(letter.iban(""), "")


class DensityTest(TestCase):
	def test_an_address_that_fits_six_lines_at_ten_points_keeps_them(self):
		self.assertFalse(letter.dense(["Kunde AG", "Hauptstraße 5", "54321 Beispielstadt"]))
		self.assertFalse(letter.dense(["x" * letter.CHARACTERS_PER_LINE] * 6))

	def test_an_address_whose_lines_wrap_beyond_six_gets_smaller_type(self):
		lines = [
			"Holzbau und Innenausbau Rheinisch-Bergisches Land Beteiligungsgesellschaft mbH & Co. KG"
		] + ["z"] * 4
		self.assertTrue(letter.dense(lines))
		self.assertTrue(letter.dense(["x" * (letter.CHARACTERS_PER_LINE + 1)] + ["y"] * 5))

	def test_a_wider_font_of_the_company_holds_fewer_characters_in_a_line(self):
		self.addCleanup(metrics.use, None)
		lines = ["x" * letter.CHARACTERS_PER_LINE] * 6
		self.assertFalse(letter.dense(lines))
		units, advances = metrics._table()
		metrics.use(metrics.Face(units, {char: advance * 5 // 4 for char, advance in advances.items()}))
		self.assertTrue(letter.dense(lines))


class CompanyFontTest(TestCase):
	"""Return address and foot fit by the widths of the font the company prints in."""

	COMPANY = Company(name="Beispiel GmbH", street="Musterweg 1", pincode="12345", city="Musterstadt")

	def test_a_wide_font_sets_the_return_address_smaller(self):
		self.addCleanup(metrics.use, None)
		self.assertEqual(letter.return_address(self.COMPANY).size, letter.RETURN_SIZE)
		units, advances = metrics._table()
		metrics.use(metrics.Face(units, {char: advance * 2 for char, advance in advances.items()}))
		found = letter.return_address(self.COMPANY)
		self.assertEqual(len(found.lines), 2)
		self.assertTrue(found.fits)

	def test_a_wide_font_wraps_a_line_of_the_foot_earlier(self):
		self.addCleanup(metrics.use, None)
		line = ["Geschäftsführer: Erika Mustermann, Max Mustermann"]
		self.assertEqual(letter.wrapped_lines(line, Decimal(90)), 1)
		units, advances = metrics._table()
		metrics.use(metrics.Face(units, {char: advance * 2 for char, advance in advances.items()}))
		self.assertEqual(letter.wrapped_lines(line, Decimal(90)), 2)


class ReturnAddressTest(TestCase):
	LONG = Company(
		name="Holzbau und Innenausbau Rheinisch-Bergisches Land GmbH & Co. KG",
		street="Industriestraße 123, Gebäude C",
		pincode="12355",
		city="Musterstadt-Nord",
	)

	def test_a_short_return_address_stands_in_one_line_at_7_pt(self):
		found = letter.return_address(COMPANY)
		self.assertEqual(
			found,
			letter.ReturnAddress(("Beispiel GmbH · Musterweg 1 · 12345 Musterstadt",), Decimal(7), True),
		)

	def test_a_longer_one_is_set_smaller_but_not_below_6_pt(self):
		company = Company(
			name="Beispiel Sandbox A (TEST)",
			street="Am Musterberg 72",
			pincode="12355",
			city="Musterstadt",
		)
		found = letter.return_address(company)
		self.assertEqual(len(found.lines), 1)
		self.assertLess(found.size, Decimal(7))
		self.assertGreaterEqual(found.size, Decimal(6))
		self.assertTrue(found.fits)
		self.assertLessEqual(metrics.width(found.lines[0], found.size), letter.RETURN_WIDTH)

	def test_a_long_name_takes_a_line_of_its_own_and_keeps_postcode_and_town(self):
		found = letter.return_address(self.LONG)
		self.assertEqual(
			found.lines, (self.LONG.name, "Industriestraße 123, Gebäude C · 12355 Musterstadt-Nord")
		)
		self.assertTrue(found.fits)
		for line in found.lines:
			self.assertLessEqual(metrics.width(line, found.size), letter.RETURN_WIDTH)

	def test_what_does_not_fit_even_in_two_lines_says_so(self):
		found = letter.return_address(Company(name="Sehr " * 30 + "GmbH", city="Musterstadt"))
		self.assertEqual((found.size, found.fits), (Decimal(6), False))
		self.assertEqual(len(found.lines), 2)
		self.assertFalse(letter.return_address(Company(name="X" * 200)).fits)

	def test_a_company_without_particulars_has_no_return_address(self):
		self.assertEqual(letter.return_address(Company(name="")).lines, ())


class DatesTogetherTest(TestCase):
	"""„vom“ or „of“ never ends a line before the date it introduces (DIN 5008 keeps a date in one piece)."""

	def test_vom_and_of_before_a_placeholder_are_joined_to_it_by_a_no_break_space(self):
		self.assertEqual(
			letter.dates_together("{0} {1} zum Lieferschein {2} vom {3}"),
			"{0} {1} zum Lieferschein {2} vom\u00a0{3}",
		)
		self.assertEqual(letter.dates_together("{0} to Invoice {1} of {2}"), "{0} to Invoice {1} of\u00a0{2}")

	def test_other_texts_stay_as_they_are(self):
		for text in ("Die Steuernummer vom Finanzamt", "{0} vom\u00a0{1}", "Chair of the Board"):
			with self.subTest(text=text):
				self.assertEqual(letter.dates_together(text), text)
