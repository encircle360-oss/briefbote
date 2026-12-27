"""Checks of a printout that measure where its words stand against each other: an amount that ends where the column it
sums ends, a text that never breaks over two lines, the distance of the head of a table from the line above, and the
darkness of a line that must be seen. The module imports no Frappe; the proof in CI reads the words with
`pdftotext -bbox` and the pixels with `pdftoppm -gray`.
"""

import re
from itertools import pairwise

from briefbote.proof.pages import MM, Page, Word, lines, text_of
from briefbote.proof.raster import INCH_MM, PAPER, Area, Raster

# A date as the printouts set it, 20.11.2026; and the words that introduce one.
DATE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
INTRODUCING = ("vom", "of")
# How far in points the right edge of an amount may lie from that of its column.
TOLERANCE = 1.0


def aligned(pages: list[Page], head: str, label: str) -> list[str]:
	"""The last word of every line that starts with the label ends where the column head of that page ends."""
	problems = []
	for number, page in enumerate(pages, start=1):
		heads = [word for word in page.words if word.text == head]
		if not heads:
			continue
		edge = max(word.x1 for word in heads)
		for line in lines(page.words):
			if text_of(line).startswith(label) and abs(line[-1].x1 - edge) > TOLERANCE:
				problems.append(
					f"Seite {number}: „{label}“ endet bei {line[-1].x1:.1f} pt, die Spalte „{head}“ bei {edge:.1f} pt"
				)
	return problems


def on_one_line(pages: list[Page], texts) -> list[str]:
	"""Each text stands whole on one line of some page."""
	every = [text_of(line) for page in pages for line in lines(page.words)]
	return [
		f"„{text}“ steht auf keiner Zeile ganz" for text in texts if not any(text in line for line in every)
	]


def date_breaks(pages: list[Page]) -> list[str]:
	"""No line ends with „vom“ or „of“ while the next line begins with the date it introduces."""
	problems = []
	for number, page in enumerate(pages, start=1):
		found = lines(page.words)
		for line, following in pairwise(found):
			if line[-1].text in INTRODUCING and DATE.fullmatch(following[0].text):
				problems.append(
					f"Seite {number}: „{line[-1].text}“ am Ende einer Zeile, „{following[0].text}“ auf der nächsten"
				)
	return problems


def space_above(pages: list[Page], head: str, minimum: float) -> list[str]:
	"""The line that is the head of a table stands at least minimum millimetres below the line above it, on the
	first page that has the head below another line."""
	for page in pages:
		found = lines(page.words)
		for index, line in enumerate(found):
			if text_of(line) == head and index:
				gap = (min(word.y0 for word in line) - max(word.y1 for word in found[index - 1])) / MM
				if gap < minimum:
					text = f"{gap:.1f}".replace(".", ",")
					return [f"„{head}“ steht {text} mm unter der Zeile darüber, mindestens {minimum:g} mm"]
				return []
	return []


def darkest(raster: Raster, within: Area) -> int:
	"""The grey of the darkest pixel within the area, 255 where it lies off the image."""
	scale = raster.dpi / INCH_MM
	left, top = max(int(within.left * scale), 0), max(int(within.top * scale), 0)
	right, bottom = (
		min(int(within.right * scale), raster.width),
		min(int(within.bottom * scale), raster.height),
	)
	values = [
		value
		for y in range(top, bottom)
		for value in raster.pixels[y * raster.width + left : y * raster.width + right]
	]
	return min(values, default=255)


def above(word: Word, height: float) -> Area:
	"""The band of the given height in millimetres right above a word and as wide as it."""
	return Area(word.x0 / MM, word.y0 / MM - height, word.x1 / MM, word.y0 / MM)


def as_wide_as(pages: list[Page], text: str, least: float) -> list[str]:
	"""Every word that reads as the text is at least so many millimetres wide, and one is there. A font that sets a
	ligature for letters of the word keeps the letters in the text of the PDF and sets the word narrower."""
	found = [
		(number, word)
		for number, page in enumerate(pages, start=1)
		for word in page.words
		if word.text == text
	]
	if not found:
		return [f"„{text}“ steht nirgends"]
	return [
		f"Seite {number}: „{text}“ ist {(word.x1 - word.x0) / MM:.1f} mm breit statt mindestens {least:.1f} mm, "
		+ "die Schrift setzt eine Ligatur"
		for number, word in found
		if (word.x1 - word.x0) / MM < least
	]


# A patch of a letter paper image is darker than INKED; where there is none, the page is lighter than PAPER.
INKED = 128


def patches(raster: Raster, inked, blank, side: float) -> list[str]:
	"""Each place of inked, left and top in millimetres from the corner of the sheet, carries a dark patch of the
	side in millimetres, and each place of blank carries none. The middle third of a patch is judged: a generator
	blurs its edge and may set it a fraction of a millimetre off."""

	def darkness(left: float, top: float) -> int:
		return darkest(raster, Area(left + side / 3, top + side / 3, left + 2 * side / 3, top + 2 * side / 3))

	missing = [
		f"kein Fleck des Briefpapiers bei {left:g} mm von links, {top:g} mm von oben"
		for left, top in inked
		if darkness(left, top) >= INKED
	]
	return missing + [
		f"Fleck eines anderen Briefpapiers bei {left:g} mm von links, {top:g} mm von oben"
		for left, top in blank
		if darkness(left, top) < PAPER
	]
