"""A font of the company's own, read from the file the Einstellungen Geschäftspost hold: the advance width of each
character, by which briefbote/layout/metrics.py measures a line in this font, and what decides whether a printout may
use it.

A printout sets its text in the font only where both files, the regular and the bold weight, are fonts the app can
read, of a size a printout can carry, with every character the printouts need; else it prints in Inter, and the
check of the settings says why. Digits of different widths and a file that forbids embedding do not stop the font;
the check names them. The file itself reaches a printout only as the base64 data of a @font-face rule
(briefbote/briefbote/printing.py), never as text of the stylesheet.

The reader knows the container of TrueType and OpenType fonts (sfnt) and the few tables it needs, as the OpenType
specification 1.9.1 lays them out: head (unitsPerEm), hhea and hmtx (advance widths), maxp (number of glyphs), cmap
(formats 4 and 12) and OS/2 (fsType). Web fonts (WOFF, WOFF2) and collections are compressed or hold several fonts
and are not read.
"""

import struct
from dataclasses import dataclass

# The most a file of a font may weigh: every printout carries both weights as data, a third larger in base64.
MAX_BYTES = 1024 * 1024
TRUETYPE = (b"\x00\x01\x00\x00", b"true")
POSTSCRIPT = b"OTTO"
HEAD_MAGIC = 0x5F0F3CF5
NEEDED = ("head", "hhea", "maxp", "hmtx", "cmap")
UNICODE = 0x110000
# What the printouts set in every document: the printable characters of ASCII, the German letters, the euro, the
# section sign of the notices, the dot between the parts of a line, the dash of a period and the German quotation
# marks. A test holds the texts of briefbote/translations/de.csv against it.
REQUIRED = "".join(chr(code) for code in range(0x20, 0x7F)) + "§·ÄÖÜßäöü\N{EN DASH}“„€"
DIGITS = "0123456789"
# OS/2 fsType: bit 1 forbids embedding unless bit 2 (preview and print) or bit 3 (editable) allows more; bit 9 allows
# the embedding of bitmaps alone, which a PDF does not do.
RESTRICTED = 0x0002
PERMITTED = 0x000C
BITMAPS_ONLY = 0x0200

NO_FILE = "no file"
TOO_LARGE = "too large"
NO_FONT = "no font"
LACKS = "lacks characters"


class Unreadable(ValueError):
	"""The file is no font the app can read."""


@dataclass(frozen=True, slots=True)
class Font:
	units_per_em: int
	advances: dict[str, int]
	# Outlines in PostScript (CFF), for which a @font-face rule names the format opentype.
	postscript: bool = False
	restricted: bool = False

	@property
	def missing(self) -> str:
		"""The characters the printouts need and the font lacks."""
		return "".join(sorted(character for character in REQUIRED if character not in self.advances))

	@property
	def tabular(self) -> bool:
		"""Whether the digits are of one width, so that amounts line up digit under digit."""
		return len({self.advances.get(digit) for digit in DIGITS}) == 1 and DIGITS[0] in self.advances


@dataclass(frozen=True, slots=True)
class Judged:
	"""The file of one weight as the app judges it: the font where it could be read, and what keeps a printout from
	using it."""

	font: Font | None
	problem: str = ""

	@property
	def usable(self) -> bool:
		return not self.problem


def judge(content: bytes | None) -> Judged:
	if not content:
		return Judged(None, NO_FILE)
	if len(content) > MAX_BYTES:
		return Judged(None, TOO_LARGE)
	try:
		found = read(content)
	except Unreadable:
		return Judged(None, NO_FONT)
	return Judged(found, LACKS if found.missing else "")


def read(content: bytes) -> Font:
	"""The font of a TrueType or OpenType file; Unreadable for anything else."""
	try:
		return _read(content)
	except (struct.error, IndexError, KeyError) as error:
		raise Unreadable(str(error)) from error


def _read(content: bytes) -> Font:
	version = content[:4]
	if version not in TRUETYPE and version != POSTSCRIPT:
		raise Unreadable("no TrueType or OpenType font")
	tables = _tables(content)
	head = tables["head"]
	magic, _flags, units_per_em = struct.unpack(">IHH", head[12:20])
	metrics = struct.unpack(">H", tables["hhea"][34:36])[0]
	glyphs = struct.unpack(">H", tables["maxp"][4:6])[0]
	if magic != HEAD_MAGIC or not units_per_em or not metrics:
		raise Unreadable("no font")
	widths = struct.unpack(f">{metrics * 2}H", tables["hmtx"][: metrics * 4])[::2]
	advances = {
		chr(code): widths[min(glyph, metrics - 1)]
		for code, glyph in _characters(tables["cmap"]).items()
		if 0 < glyph < glyphs
	}
	if not advances:
		raise Unreadable("no characters")
	return Font(units_per_em, advances, version == POSTSCRIPT, _restricted(tables.get("OS/2", b"")))


def _tables(content: bytes) -> dict[str, bytes]:
	count = struct.unpack(">H", content[4:6])[0]
	tables = {}
	for index in range(count):
		tag, _sum, offset, length = struct.unpack(">4sIII", content[12 + 16 * index : 28 + 16 * index])
		if offset + length > len(content):
			raise Unreadable("a table ends beyond the file")
		tables[tag.decode("latin-1")] = content[offset : offset + length]
	for tag in NEEDED:
		tables[tag]
	return tables


def _restricted(os2: bytes) -> bool:
	if len(os2) < 10:
		return False
	fs_type = struct.unpack(">H", os2[8:10])[0]
	return bool(fs_type & BITMAPS_ONLY) or bool(fs_type & RESTRICTED and not fs_type & PERMITTED)


# The subtables of a cmap that map Unicode, the full repertoire first: Windows and Unicode platform with UCS-4, then
# with the Basic Multilingual Plane.
PREFERRED = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3))


def _characters(cmap: bytes) -> dict[int, int]:
	"""The glyph of each code point, from the best subtable of a format the reader knows."""
	count = struct.unpack(">H", cmap[2:4])[0]
	offsets = {}
	for index in range(count):
		platform, encoding, offset = struct.unpack(">HHI", cmap[4 + 8 * index : 12 + 8 * index])
		offsets[(platform, encoding)] = offset
	for key in PREFERRED:
		if key in offsets:
			subtable = cmap[offsets[key] :]
			kind = struct.unpack(">H", subtable[:2])[0]
			if kind == 12:
				return _format_12(subtable)
			if kind == 4:
				return _format_4(subtable)
	raise Unreadable("no map of Unicode characters")


def _format_4(subtable: bytes) -> dict[int, int]:
	count = struct.unpack(">H", subtable[6:8])[0] // 2
	ends = struct.unpack(f">{count}H", subtable[14 : 14 + 2 * count])
	base = 16 + 2 * count
	starts = struct.unpack(f">{count}H", subtable[base : base + 2 * count])
	deltas = struct.unpack(f">{count}H", subtable[base + 2 * count : base + 4 * count])
	ranges = struct.unpack(f">{count}H", subtable[base + 4 * count : base + 6 * count])
	found: dict[int, int] = {}
	budget = UNICODE
	for index in range(count):
		budget -= max(ends[index] - starts[index] + 1, 0)
		if budget < 0:
			raise Unreadable("a map with more characters than Unicode has")
		for code in range(starts[index], ends[index] + 1):
			if ranges[index]:
				at = base + 4 * count + 2 * index + ranges[index] + 2 * (code - starts[index])
				glyph = struct.unpack(">H", subtable[at : at + 2])[0]
			else:
				glyph = (code + deltas[index]) & 0xFFFF
			if code != 0xFFFF:
				found[code] = glyph
	return found


def _format_12(subtable: bytes) -> dict[int, int]:
	count = struct.unpack(">I", subtable[12:16])[0]
	found: dict[int, int] = {}
	budget = UNICODE
	for index in range(count):
		first, last, glyph = struct.unpack(">III", subtable[16 + 12 * index : 28 + 12 * index])
		budget -= max(last - first + 1, 0)
		if budget < 0 or last >= UNICODE:
			raise Unreadable("a map with more characters than Unicode has")
		for code in range(first, last + 1):
			found[code] = glyph + code - first
	return found
