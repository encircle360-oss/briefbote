"""The letter paper of a company as an image behind every page: one image for the first page and, where the company
has one, another for the pages that follow, each a PNG, a JPEG or an SVG of the whole A4 sheet.

The printouts place their content as on pre-printed paper and paint the image behind it, embedded as data. The
Chromium-based generator and the print of a browser repeat an element fixed to the page. wkhtmltopdf repeats only its
running head and foot, paints the head over the text of the page and no part of the document into the margins; there
the sheet is cut in three: the top margin from the running head, where no text stands, the zone of the foot from the
running foot, below its text, and the area between them from a background of the document, which repeats a tile as
high as the text of a page (first_page.html, footer.html and style.html of the templates, docs/architektur.md).

Nothing of a file but its bytes reaches a printout: the kind is read from the content, and an SVG that could load
anything, from the site or elsewhere, is not used.
"""

import base64
import re
from dataclasses import dataclass
from decimal import Decimal

from briefbote.layout import logo

# The value of the setting „Paper“ that asks for the image.
IMAGE = "Letter paper image"
# The A4 sheet in millimetres.
WIDTH, HEIGHT = 210, 297
# The largest file a printout carries: its HTML holds each image up to four times, in the document, its tile, the
# running head and the running foot, and wkhtmltopdf writes a raster image into the PDF once for every part and page.
MAX_BYTES = 512 * 1024
# How far the proportions of an image may be from those of the sheet: a scan is off by a pixel, a sheet of another
# format by far more.
TOLERANCE = Decimal("0.01")
NO_FILE = "no file"
TOO_LARGE = "too large"
NO_IMAGE = "no image"
LOADS = "loads"
KINDS = {logo.PNG: "image/png", logo.JPEG: "image/jpeg"}
SVG = "image/svg+xml"
# What makes an SVG load a file or run a script: a reference that is neither to a part of the SVG itself nor data, in
# an attribute or in a style, an import, a script, foreign content or a stylesheet beside it.
LOADING = re.compile(
	rb"""(?:href|src)\s*=\s*["'](?!\s*(?:\#|data:))"""
	rb"""|url\((?!\s*(?:&quot;|["'])?\s*(?:\#|data:))"""
	rb"""|@import|<script|<foreignObject|<iframe|<\?xml-stylesheet|<!ENTITY""",
	re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Judged:
	"""An image of the letter paper as the printouts take it: its bytes, an SVG from its root element on with a size
	of its own, its kind, why it cannot be used, and whether it has the proportions of the sheet."""

	content: bytes = b""
	kind: str = ""
	problem: str = ""
	fits: bool = True

	@property
	def usable(self) -> bool:
		return not self.problem


def judge(content: bytes) -> Judged:
	if not content:
		return Judged(problem=NO_FILE)
	if len(content) > MAX_BYTES:
		return Judged(problem=TOO_LARGE)
	size = logo.size(content)
	if not size:
		return Judged(problem=NO_IMAGE)
	kind = next((kind for start, kind in KINDS.items() if content.startswith(start)), SVG)
	if kind == SVG:
		if LOADING.search(content):
			return Judged(problem=LOADS)
		content = logo.clean_svg(content)
	width, height = size
	return Judged(content, kind, fits=abs(width * HEIGHT / (height * WIDTH) - 1) <= TOLERANCE)


def chosen(stationery: str | None) -> bool:
	return stationery == IMAGE


def _source(kind: str, content: bytes) -> str:
	return f"data:{kind};base64,{base64.b64encode(content).decode('ascii')}"


def _tile(source: str, top, body) -> str:
	"""An SVG as high as the text of a page that shows the part of the image between the margins."""
	svg = (
		'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
		f'width="{WIDTH}mm" height="{body}mm" viewBox="0 {top} {WIDTH} {body}" preserveAspectRatio="none">'
		f'<image xlink:href="{source}" x="0" y="0" width="{WIDTH}" height="{HEIGHT}" preserveAspectRatio="none"/>'
		"</svg>"
	)
	return _source(SVG, svg.encode("ascii"))


def sheet(first: Judged, following: Judged, top, foot) -> dict:
	"""What the templates paint the letter paper from, empty without a usable image of the first page: the images as
	data URLs, that of the following pages being the first where there is no other, whether the two differ, the tile
	of the area of the text, and in millimetres the sheet, the top margin, the height of the text of a page, and the
	zone of the foot with its distance from the top."""
	if not first.usable:
		return {}
	distinct = following.usable
	first_source = _source(first.kind, first.content)
	following_source = _source(following.kind, following.content) if distinct else first_source
	body = HEIGHT - top - foot
	return {
		"first": first_source,
		"following": following_source,
		"distinct": distinct,
		"tile": _tile(following_source, top, body),
		"width": WIDTH,
		"height": HEIGHT,
		"top": top,
		"body": body,
		"foot": foot,
		"foot_top": HEIGHT - foot,
	}
