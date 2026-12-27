import struct
from unittest import TestCase

from briefbote.layout import font
from briefbote.tests import font_files


class ReadTest(TestCase):
	def test_reads_the_advance_of_each_character_in_the_units_of_the_font(self):
		found = font.read(font_files.small("AB€", {"A": 700, "€": 650}, units_per_em=2048))
		self.assertEqual(found.units_per_em, 2048)
		self.assertEqual(found.advances, {"A": 700, "B": 600, "€": 650})

	def test_reads_the_company_font_of_the_proof_as_it_reads_inter(self):
		inter = font.read((font_files.FONTS / "Inter-Regular.ttf").read_bytes())
		company = font.read(font_files.company("Regular"))
		self.assertEqual(inter.units_per_em, 2048)
		self.assertEqual((inter.advances["A"], inter.advances["0"]), (1413, 1328))
		self.assertEqual(company.advances, inter.advances)
		self.assertEqual(company.units_per_em, round(2048 / font_files.SMALLER))
		self.assertEqual(inter.missing, "")
		self.assertFalse(inter.postscript)

	def test_glyphs_beyond_the_metrics_take_the_last_advance(self):
		"""OpenType, hmtx: glyphs after numberOfHMetrics have the advance of the last record."""
		version, tables = font_files.tables(font_files.small("ABC"))
		tables["hhea"] = font_files.hhea(2)
		tables["hmtx"] = font_files.hmtx([500, 640], bearings=2)
		found = font.read(font_files.assemble(version, tables))
		self.assertEqual(found.advances, {"A": 640, "B": 640, "C": 640})

	def test_reads_characters_mapped_in_format_12(self):
		found = font.read(font_files.small("A😀", wide=True))
		self.assertEqual(sorted(found.advances), ["A", "😀"])

	def test_prefers_the_full_repertoire_and_skips_subtables_it_does_not_know(self):
		version, tables = font_files.tables(font_files.small("A"))
		tables["cmap"] = font_files.cmap(
			(1, 0, struct.pack(">HHH", 0, 262, 0) + bytes(256)),
			(3, 1, font_files.cmap4({65: 1})),
			(3, 10, font_files.cmap12({65: 1, 0x1F600: 1})),
		)
		found = font.read(font_files.assemble(version, tables))
		self.assertEqual(sorted(found.advances), ["A", "😀"])

	def test_reads_glyphs_a_segment_names_in_the_array_of_glyphs(self):
		version, tables = font_files.tables(font_files.small("ABx"))
		tables["cmap"] = font_files.cmap((0, 3, font_files.cmap4({65: 1, 66: 2, 120: 3}, by_offset=True)))
		found = font.read(font_files.assemble(version, tables))
		self.assertEqual(sorted(found.advances), ["A", "B", "x"])

	def test_a_code_without_a_glyph_is_no_character_of_the_font(self):
		version, tables = font_files.tables(font_files.small("AB"))
		tables["cmap"] = font_files.cmap((3, 1, font_files.cmap4({65: 1, 66: 0, 67: 9})))
		found = font.read(font_files.assemble(version, tables))
		self.assertEqual(sorted(found.advances), ["A"])

	def test_knows_outlines_in_postscript(self):
		self.assertTrue(font.read(font_files.small("A", version=font_files.OPENTYPE)).postscript)
		self.assertFalse(font.read(font_files.small("A", version=b"true")).postscript)


class UnreadableTest(TestCase):
	def test_what_is_no_font_file_cannot_be_read(self):
		good = font_files.small("AB")
		version, tables = font_files.tables(good)
		without = {tag: data for tag, data in tables.items() if tag != "hmtx"}
		no_map = tables | {"cmap": font_files.cmap((1, 0, struct.pack(">HHH", 0, 262, 0) + bytes(256)))}
		for name, content in {
			"empty": b"",
			"text": b"<svg xmlns='http://www.w3.org/2000/svg'/>",
			"web font": b"wOF2" + good[4:],
			"collection": b"ttcf" + good[4:],
			"cut off": good[:40],
			"cut in a table": good[: len(good) - 60],
			"without metrics": font_files.assemble(version, without),
			"another magic number": font_files.assemble(version, tables | {"head": font_files.head(magic=1)}),
			"no units": font_files.assemble(version, tables | {"head": font_files.head(units_per_em=0)}),
			"no metrics": font_files.assemble(version, tables | {"hhea": font_files.hhea(0)}),
			"no map of unicode": font_files.assemble(version, no_map),
			"no characters": font_files.assemble(
				version, tables | {"cmap": font_files.cmap((3, 1, font_files.cmap4({65: 0})))}
			),
		}.items():
			with self.subTest(file=name), self.assertRaises(font.Unreadable):
				font.read(content)

	def test_a_map_that_claims_more_characters_than_unicode_has_cannot_be_read(self):
		"""A file must not keep a print busy: overlapping groups could name each code again and again."""
		version, tables = font_files.tables(font_files.small("A"))
		groups = b"".join(struct.pack(">III", 0, 0x10FFFF, 1) for _ in range(3))
		wide = struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, 3) + groups
		count = 18
		whole = struct.pack(f">{count}H", *([0xFFFE] * count))
		segments = (
			struct.pack(">HHHHHHH", 4, 16 + 8 * count, 0, count * 2, 0, 0, 0)
			+ whole
			+ b"\0\0"
			+ bytes(2 * count)
			+ struct.pack(f">{count}H", *([1] * count))
			+ bytes(2 * count)
		)
		for name, subtable in (("format 12", (3, 10, wide)), ("format 4", (3, 1, segments))):
			with self.subTest(map=name), self.assertRaises(font.Unreadable):
				font.read(font_files.assemble(version, tables | {"cmap": font_files.cmap(subtable)}))

	def test_a_table_that_ends_beyond_the_file_cannot_be_read(self):
		good = font_files.small("AB")
		last = 12 + 16 * 6
		beyond = good[: last + 12] + struct.pack(">I", len(good)) + good[last + 16 :]
		with self.assertRaises(font.Unreadable):
			font.read(beyond)

	def test_a_preferred_subtable_of_an_unknown_format_gives_way_to_the_next(self):
		version, tables = font_files.tables(font_files.small("A"))
		tables["cmap"] = font_files.cmap(
			(3, 10, struct.pack(">HHIII", 13, 0, 16, 0, 0)), (3, 1, font_files.cmap4({65: 1}))
		)
		self.assertEqual(sorted(font.read(font_files.assemble(version, tables)).advances), ["A"])


class RepertoireTest(TestCase):
	def test_names_the_characters_the_printouts_need_and_the_font_lacks(self):
		"""German letters, the euro, the section sign, and the punctuation the texts of the printouts use."""
		for character in "ÄÖÜäöüß€§·\N{EN DASH}„“Aa09.,:%/()":
			with self.subTest(character=character):
				self.assertIn(character, font.REQUIRED)
		complete = font.read(font_files.small(font.REQUIRED))
		self.assertEqual(complete.missing, "")
		lacking = font.read(font_files.small(font.REQUIRED.replace("€", "").replace("ß", "")))
		self.assertEqual(lacking.missing, "ß€")

	def test_the_texts_of_the_printouts_need_no_character_beyond_the_required_ones(self):
		import csv

		with (font_files.FONTS.parents[1] / "translations" / "de.csv").open(
			encoding="utf-8", newline=""
		) as file:
			texts = [row for row in csv.reader(file) if len(row) == 3 and row[2] == "Briefbote"]
		used = {character for row in texts for character in row[0] + row[1]}
		self.assertEqual(sorted(used - set(font.REQUIRED) - {"\N{NO-BREAK SPACE}"}), [])

	def test_digits_of_one_width_are_tabular(self):
		self.assertTrue(font.read(font_files.small(font.REQUIRED)).tabular)
		self.assertFalse(font.read(font_files.small(font.REQUIRED, {"1": 380})).tabular)
		self.assertTrue(font.read(font_files.company("Bold")).tabular)

	def test_a_font_without_every_digit_is_not_tabular(self):
		self.assertFalse(font.read(font_files.small("0123")).tabular)


class EmbeddingTest(TestCase):
	def test_a_font_may_forbid_embedding(self):
		"""OpenType, OS/2 fsType: bit 1 alone forbids embedding, bit 9 allows bitmaps alone; where bit 2 or 3 is set
		too, the least restrictive of them applies."""
		for fs_type, restricted in ((0, False), (2, True), (4, False), (8, False), (6, False), (0x200, True)):
			with self.subTest(fs_type=fs_type):
				self.assertEqual(font.read(font_files.small("A", fs_type=fs_type)).restricted, restricted)

	def test_a_font_without_the_table_does_not_forbid_it(self):
		self.assertFalse(font.read(font_files.small("A", fs_type=None)).restricted)


class JudgeTest(TestCase):
	def test_a_complete_font_is_usable(self):
		judged = font.judge(font_files.small(font.REQUIRED))
		self.assertEqual((judged.problem, judged.usable), ("", True))
		self.assertEqual(judged.font.advances["A"], 600)

	def test_no_file_is_a_problem(self):
		for content in (None, b""):
			with self.subTest(content=content):
				self.assertEqual(font.judge(content), font.Judged(None, font.NO_FILE))

	def test_a_file_too_large_is_not_read(self):
		self.assertEqual(font.judge(bytes(font.MAX_BYTES + 1)), font.Judged(None, font.TOO_LARGE))

	def test_what_is_no_font_is_a_problem(self):
		self.assertEqual(font.judge(b"\x89PNG\r\n\x1a\n" + bytes(64)), font.Judged(None, font.NO_FONT))

	def test_a_font_that_lacks_characters_is_not_usable(self):
		judged = font.judge(font_files.small(font.REQUIRED.replace("€", "")))
		self.assertEqual((judged.problem, judged.usable, judged.font.missing), (font.LACKS, False, "€"))

	def test_the_company_font_of_the_proof_is_usable(self):
		for weight in font_files.SOURCES:
			with self.subTest(weight=weight):
				self.assertTrue(font.judge(font_files.company(weight)).usable)
