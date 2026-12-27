"""Font files for the tests and the proof of the printouts, built without a font library and without a font of a
third party: files that are no font, small fonts with just the tables the app reads, and a company font derived from
the Inter the app ships (SIL Open Font License 1.1, no Reserved Font Name), which the PDF generators render.

The company font is Inter under another name set smaller, so that a printout shows at a glance
and a measure proves which font set it and whose widths laid it out, and with a ligature of its own in a feature a
browser applies unasked: it replaces „Nr.“ by a single dot, as fonts replace it by the numero sign „№“, so that a
printout that applies it reads „USt-Id.:“ and is narrower by a measure no rounding explains. The printouts must
switch the feature off.
"""

import struct
from fractions import Fraction
from pathlib import Path

FONTS = Path(__file__).resolve().parents[1] / "public" / "fonts"
TRUETYPE = b"\x00\x01\x00\x00"
OPENTYPE = b"OTTO"
FAMILY = "Beispiel Sans"
# How much smaller than Inter the company font of the proof is, outlines and widths alike: enough to tell the two
# apart by a measure, and every line of the proof that fits in Inter still fits.
SMALLER = Fraction(92, 100)
SOURCES = {"Regular": "Inter-Regular.ttf", "Bold": "Inter-SemiBold.ttf"}


def tables(content: bytes) -> tuple[bytes, dict[str, bytes]]:
	"""The version and the tables of a font file by their tags."""
	count = struct.unpack(">H", content[4:6])[0]
	found = {}
	for index in range(count):
		tag, _sum, offset, length = struct.unpack(">4sIII", content[12 + 16 * index : 28 + 16 * index])
		found[tag.decode("latin-1")] = content[offset : offset + length]
	return content[:4], found


def _checksum(data: bytes) -> int:
	data += b"\0" * (-len(data) % 4)
	return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def assemble(version: bytes, found: dict[str, bytes]) -> bytes:
	"""A font file of the tables, with the checksums a strict reader verifies."""
	found = dict(found)
	if "head" in found:
		found["head"] = found["head"][:8] + b"\0\0\0\0" + found["head"][12:]
	tags = sorted(found)
	count = len(tags)
	power = 1
	while power * 2 <= count:
		power *= 2
	header = version + struct.pack(">HHHH", count, power * 16, power.bit_length() - 1, (count - power) * 16)
	offset = 12 + 16 * count
	records, body, head_at = b"", b"", 0
	for tag in tags:
		data = found[tag]
		if tag == "head":
			head_at = offset
		records += struct.pack(">4sIII", tag.encode("latin-1"), _checksum(data), offset, len(data))
		padded = data + b"\0" * (-len(data) % 4)
		body += padded
		offset += len(padded)
	file = header + records + body
	if head_at:
		adjustment = (0xB1B0AFBA - _checksum(file)) & 0xFFFFFFFF
		file = file[: head_at + 8] + struct.pack(">I", adjustment) + file[head_at + 12 :]
	return file


def name_table(family: str, style: str) -> bytes:
	postscript = f"{family.replace(' ', '')}-{style}"
	names = {1: family, 2: style, 4: f"{family} {style}", 5: "Version 1.000", 6: postscript}
	strings, records = b"", b""
	for number, text in sorted(names.items()):
		data = text.encode("utf-16-be")
		records += struct.pack(">HHHHHH", 3, 1, 0x409, number, len(data), len(strings))
		strings += data
	return struct.pack(">HHH", 0, len(names), 6 + len(records)) + records + strings


def head(units_per_em: int = 1000, magic: int = 0x5F0F3CF5) -> bytes:
	return struct.pack(">IIIIHH", 0x00010000, 0x00010000, 0, magic, 0, units_per_em) + b"\0" * 34


def hhea(metrics: int) -> bytes:
	return struct.pack(">I", 0x00010000) + b"\0" * 30 + struct.pack(">H", metrics)


def maxp(glyphs: int) -> bytes:
	return struct.pack(">IH", 0x00005000, glyphs)


def hmtx(advances: list[int], bearings: int = 0) -> bytes:
	"""The advance of each glyph, then left side bearings alone for glyphs that share the last advance."""
	return b"".join(struct.pack(">Hh", advance, 0) for advance in advances) + b"\0\0" * bearings


def os2(fs_type: int = 0) -> bytes:
	return struct.pack(">HhHHH", 4, 500, 400, 5, fs_type) + b"\0" * 86


def cmap(*subtables: tuple[int, int, bytes]) -> bytes:
	"""A cmap of subtables, each with its platform and encoding."""
	offset = 4 + 8 * len(subtables)
	records, body = b"", b""
	for platform, encoding, data in subtables:
		records += struct.pack(">HHI", platform, encoding, offset + len(body))
		body += data
	return struct.pack(">HH", 0, len(subtables)) + records + body


def _runs(mapping: dict[int, int]) -> list[tuple[int, int, int]]:
	"""First code, last code and first glyph of each run of codes whose glyphs follow one another."""
	runs: list[tuple[int, int, int]] = []
	for code, glyph in sorted(mapping.items()):
		if runs and code == runs[-1][1] + 1 and glyph == runs[-1][2] + code - runs[-1][0]:
			runs[-1] = (runs[-1][0], code, runs[-1][2])
		else:
			runs.append((code, code, glyph))
	return runs


def cmap4(mapping: dict[int, int], by_offset: bool = False) -> bytes:
	"""Format 4: the glyph of a code by the delta of its segment, or, by_offset, from the array of glyphs."""
	runs = [*_runs(mapping), (0xFFFF, 0xFFFF, 1)]
	count = len(runs)
	ends = struct.pack(f">{count}H", *(last for _first, last, _glyph in runs))
	starts = struct.pack(f">{count}H", *(first for first, _last, _glyph in runs))
	glyphs = b""
	deltas, offsets = [], []
	for index, (first, last, glyph) in enumerate(runs):
		if by_offset and first != 0xFFFF:
			offsets.append(2 * (count - index) + len(glyphs))
			deltas.append(0)
			glyphs += struct.pack(f">{last - first + 1}H", *range(glyph, glyph + last - first + 1))
		else:
			offsets.append(0)
			deltas.append((glyph - first) & 0xFFFF)
	body = (
		struct.pack(">HHHH", count * 2, 0, 0, 0)
		+ ends
		+ b"\0\0"
		+ starts
		+ struct.pack(f">{count}H", *deltas)
		+ struct.pack(f">{count}H", *offsets)
		+ glyphs
	)
	return struct.pack(">HHH", 4, 6 + len(body), 0) + body


def cmap12(mapping: dict[int, int]) -> bytes:
	groups = b"".join(struct.pack(">III", first, last, glyph) for first, last, glyph in _runs(mapping))
	return struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(groups) // 12) + groups


def small(
	characters: str,
	advances: dict[str, int] | None = None,
	units_per_em: int = 1000,
	fs_type: int | None = 0,
	version: bytes = TRUETYPE,
	wide: bool = False,
) -> bytes:
	"""A font with the tables the app reads and no outlines: a glyph for each character, 600 units wide unless
	advances says otherwise; wide maps the characters in format 12, as a font with characters beyond U+FFFF does."""
	advances = advances or {}
	mapping = {ord(character): index for index, character in enumerate(characters, start=1)}
	widths = [500, *(advances.get(character, 600) for character in characters)]
	found = {
		"head": head(units_per_em),
		"hhea": hhea(len(widths)),
		"maxp": maxp(len(widths)),
		"hmtx": hmtx(widths),
		"cmap": cmap((3, 10, cmap12(mapping))) if wide else cmap((3, 1, cmap4(mapping))),
		"name": name_table("Klein", "Regular"),
	}
	if fs_type is not None:
		found["OS/2"] = os2(fs_type)
	return assemble(version, found)


def _glyphs(found: dict[str, bytes]) -> dict[str, int]:
	"""The glyph of each character of a font whose cmap has a subtable of format 4 with deltas alone, as Inter has."""
	data = found["cmap"]
	offset = struct.unpack(">I", data[8:12])[0]
	count = struct.unpack(">H", data[offset + 6 : offset + 8])[0] // 2
	ends = struct.unpack(f">{count}H", data[offset + 14 : offset + 14 + 2 * count])
	base = offset + 16 + 2 * count
	starts = struct.unpack(f">{count}H", data[base : base + 2 * count])
	deltas = struct.unpack(f">{count}H", data[base + 2 * count : base + 4 * count])
	ranges = struct.unpack(f">{count}H", data[base + 4 * count : base + 6 * count])
	glyphs = {}
	for index in range(count):
		for code in range(starts[index], ends[index] + 1):
			if ranges[index]:
				at = base + 4 * count + 2 * index + ranges[index] + 2 * (code - starts[index])
				glyph = struct.unpack(">H", data[at : at + 2])[0]
			else:
				glyph = (code + deltas[index]) & 0xFFFF
			glyphs[chr(code)] = glyph
	return glyphs


def ligature(feature: str, first: int, rest: list[int], glyph: int) -> bytes:
	"""A GSUB table with one feature, for the default and the Latin script, that replaces the glyphs first and rest
	by glyph (LookupType 4, ligature substitution)."""
	replaced = struct.pack(">HH", glyph, len(rest) + 1) + struct.pack(f">{len(rest)}H", *rest)
	ligature_set = struct.pack(">HH", 1, 4) + replaced
	coverage = struct.pack(">HHH", 1, 1, first)
	subtable = struct.pack(">HHHH", 1, 8 + len(ligature_set), 1, 8) + ligature_set + coverage
	lookups = struct.pack(">HH", 1, 4) + struct.pack(">HHHH", 4, 0, 1, 8) + subtable
	features = struct.pack(">H4sH", 1, feature.encode("latin-1"), 8) + struct.pack(">HHH", 0, 1, 0)
	script = struct.pack(">HH", 4, 0) + struct.pack(">HHHH", 0, 0xFFFF, 1, 0)
	scripts = struct.pack(">H4sH4sH", 2, b"DFLT", 14, b"latn", 14) + script
	header = struct.pack(">HHHHH", 1, 0, 10, 10 + len(scripts), 10 + len(scripts) + len(features))
	return header + scripts + features + lookups


def _smaller(found: dict[str, bytes], factor: Fraction) -> bytes:
	"""The head table with more units to the em, which sets every outline, advance and height of the font smaller
	alike, as a font of smaller letters is."""
	data = found["head"]
	units = round(struct.unpack(">H", data[18:20])[0] / factor)
	return data[:18] + struct.pack(">H", units) + data[20:]


def company(weight: str = "Regular", feature: str = "liga") -> bytes:
	"""The company font of the proof in the weight Regular or Bold: Inter as „Beispiel Sans“, smaller by SMALLER,
	with a ligature in the feature that sets a single dot for „Nr.“."""
	version, found = tables((FONTS / SOURCES[weight]).read_bytes())
	glyphs = _glyphs(found)
	found["name"] = name_table(FAMILY, weight)
	found["head"] = _smaller(found, SMALLER)
	found["GSUB"] = ligature(feature, glyphs["N"], [glyphs["r"], glyphs["."]], glyphs["."])
	return assemble(version, found)
