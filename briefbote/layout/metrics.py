"""The width of a line of text in the font a printout sets it in: the regular weight of Inter, from the advance
widths of its glyphs (inter_regular_widths.json, written by scripts/build_fonts.py), or the font of the company, from
the advance widths of its files (briefbote/layout/font.py).

The measure leaves out kerning, which narrows a line, and adds a reserve for a font of the system, whose letters may
run wider, and for the rendering of a PDF generator, which rounds each glyph.

Whoever reads the settings of a company says which font its lines are measured in (use); the cores that measure,
the return address, the foot and the columns of a table, ask for a width and need not know the font. The choice holds
for the context of the caller, a request or a job, until the next one is made."""

import json
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path

TABLE = Path(__file__).resolve().parent / "inter_regular_widths.json"
POINT_MM = Decimal("25.4") / 72
RESERVE = Decimal("1.06")
# Bold text measured with the regular weight, where the bold one is not known: the semibold of Inter runs this
# much wider at most.
SEMIBOLD = Decimal("1.06")
# A character the font lacks counts as wide as the letter M.
FALLBACK = "M"
SPACES = {"\N{NO-BREAK SPACE}": " "}
# A text of the kind the printouts set, by which a font is compared with Inter.
SAMPLE = "Beispiel GmbH & Co. KG, Musterstraße 12, 12345 Musterstadt, Rechnung Nr. 2026-0042 vom 27.11.2026"


@dataclass(frozen=True, slots=True)
class Face:
	"""The advance width of each character of one weight of a font, in units of which units_per_em make its size."""

	units_per_em: int
	advances: Mapping[str, int]


_company: ContextVar[tuple[Face, Face | None] | None] = ContextVar("briefbote_company_font", default=None)


def use(regular: Face | None, bold: Face | None = None) -> None:
	"""Measure from now on with the font of a company, its regular and, where there is one, its bold weight; with
	Inter where regular is None."""
	_company.set((regular, bold) if regular else None)


@cache
def _table() -> tuple[int, dict[str, int]]:
	data = json.loads(TABLE.read_text(encoding="utf-8"))
	return data["units_per_em"], data["advances"]


def _ems(text: str, bold: bool) -> tuple[Decimal, Decimal]:
	"""The width of the text in ems: what the font of the company sets, and what Inter sets, every character without
	a company font and the characters such a font lacks, since the stylesheet names Inter next and Inter then prints
	them."""
	inter_units, inter = _table()
	faces = _company.get()
	face = (faces[1] if bold and faces[1] else faces[0]) if faces else None
	own = other = 0
	for character in text:
		advance = None
		if face:
			advance = face.advances.get(character)
			if advance is None and character in SPACES:
				advance = face.advances.get(SPACES[character])
		if advance is None:
			other += inter.get(character, inter[FALLBACK])
		else:
			own += advance
	return (Decimal(own) / face.units_per_em if face else Decimal(0)), Decimal(other) / inter_units


def width(text: str, size_pt: Decimal, bold: bool = False) -> Decimal:
	"""The width of the text in millimetres at the size in points, with the reserve; bold text by the bold weight of
	the font of the company, and wider by SEMIBOLD where it is measured with a regular weight."""
	own, other = _ems(text, bold)
	faces = _company.get()
	measured = other * size_pt * POINT_MM * RESERVE
	if bold:
		measured *= SEMIBOLD
	if not own:
		return measured
	return measured + own * size_pt * POINT_MM * RESERVE * (SEMIBOLD if bold and not faces[1] else 1)


def characters(count: int) -> int:
	"""About as many characters of the font in use as fill the room that holds count characters of Inter, for the
	rules that count characters instead of measuring them."""
	faces = _company.get()
	if not faces:
		return count
	inter_units, inter = _table()
	wide = Decimal(sum(inter[character] for character in SAMPLE)) / inter_units
	return int(count * wide / sum(_ems(SAMPLE, False)))
