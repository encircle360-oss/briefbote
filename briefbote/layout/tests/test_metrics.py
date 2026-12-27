from decimal import Decimal
from unittest import TestCase

from briefbote.layout import metrics


class WidthTest(TestCase):
	def test_a_line_grows_with_its_text_and_its_size(self):
		short = metrics.width("Beispiel GmbH", Decimal(7))
		self.assertGreater(short, Decimal(15))
		self.assertLess(short, Decimal(25))
		self.assertAlmostEqual(metrics.width("Beispiel GmbH", Decimal(14)), short * 2, places=9)
		self.assertGreater(metrics.width("Beispiel GmbH · Musterweg 1", Decimal(7)), short)

	def test_a_character_the_font_lacks_counts_as_an_m(self):
		self.assertEqual(metrics.width("一", Decimal(7)), metrics.width("M", Decimal(7)))

	def test_nothing_has_no_width(self):
		self.assertEqual(metrics.width("", Decimal(7)), 0)


class CompanyFontTest(TestCase):
	"""A line set in a font of the company is measured by the advance widths of that font."""

	def setUp(self):
		self.addCleanup(metrics.use, None)
		self.regular = metrics.Face(1000, {"A": 700, "1": 500, " ": 250})
		self.bold = metrics.Face(2000, {"A": 1600, "1": 1100})

	def measure(self, units: int, per_em: int, size: int = 10) -> Decimal:
		return Decimal(units) / per_em * size * metrics.POINT_MM * metrics.RESERVE

	def test_measures_with_the_advances_of_the_font_in_its_own_units(self):
		inter = metrics.width("A1", Decimal(10))
		metrics.use(self.regular, self.bold)
		self.assertEqual(metrics.width("A1", Decimal(10)), self.measure(1200, 1000))
		self.assertNotEqual(metrics.width("A1", Decimal(10)), inter)

	def test_bold_text_is_measured_with_the_bold_weight(self):
		metrics.use(self.regular, self.bold)
		self.assertEqual(metrics.width("A1", Decimal(10), bold=True), self.measure(2700, 2000))

	def test_without_a_bold_weight_bold_text_takes_the_reserve_of_inter(self):
		plain = metrics.width("Betrag", Decimal(8))
		self.assertEqual(metrics.width("Betrag", Decimal(8), bold=True), plain * metrics.SEMIBOLD)
		metrics.use(self.regular)
		self.assertEqual(
			metrics.width("A", Decimal(10), bold=True), self.measure(700, 1000) * metrics.SEMIBOLD
		)

	def test_a_character_the_font_lacks_is_measured_in_inter_which_prints_it(self):
		"""The stylesheet names Inter after the font of the company (briefbote/layout/theme.py)."""
		inter = metrics.width("é", Decimal(10))
		metrics.use(self.regular, self.bold)
		self.assertEqual(metrics.width("é", Decimal(10)), inter)
		self.assertEqual(metrics.width("Aé", Decimal(10)), self.measure(700, 1000) + inter)
		self.assertEqual(metrics.width("é", Decimal(10), bold=True), inter * metrics.SEMIBOLD)

	def test_a_no_break_space_the_font_lacks_is_as_wide_as_its_space(self):
		metrics.use(self.regular, self.bold)
		self.assertEqual(
			metrics.width("A\N{NO-BREAK SPACE}A", Decimal(10)), metrics.width("A A", Decimal(10))
		)

	def test_the_measure_returns_to_inter(self):
		inter = metrics.width("A1", Decimal(10))
		metrics.use(self.regular, self.bold)
		metrics.use(None)
		self.assertEqual(metrics.width("A1", Decimal(10)), inter)

	def test_inter_holds_as_many_characters_as_ever_and_a_wider_font_fewer(self):
		self.assertEqual(metrics.characters(36), 36)
		inter_units, advances = metrics._table()
		metrics.use(metrics.Face(inter_units, {char: advance * 2 for char, advance in advances.items()}))
		self.assertEqual(metrics.characters(36), 18)
		metrics.use(metrics.Face(inter_units, {char: advance * 3 // 4 for char, advance in advances.items()}))
		self.assertGreater(metrics.characters(36), 36)
