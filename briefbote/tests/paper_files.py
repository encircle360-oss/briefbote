"""Image files for the tests and the proof of the letter paper, built without an image library: a PNG and an SVG of
an A4 sheet, white or clear, with dark patches where a test wants ink, and a JPEG that is nothing but its size.

The letter paper of the proof marks each image with patches at places of its own, in the top margin of a page, beside
its text, low on the page and in the zone of the foot, so that a printout shows by its pixels which image lies behind
which page and whether it reaches every part of the sheet.
"""

import struct
import zlib

WIDTH, HEIGHT = 210, 297
# The side of a patch in millimetres.
PATCH = 3
INK = b"\x33\x33\x33"
WHITE = b"\xff\xff\xff"
# Where the patches of the letter paper of the proof lie, left and top in millimetres from the corner of the sheet:
# in a strip right of the text and of the foot, which end 200 mm from the left edge, so that whatever else a printout
# paints in that strip is an image at a wrong place. The first of each is in the top margin, the last in the zone of
# the foot.
LEFT = 206
FIRST_PAGE = ((LEFT, 1), (LEFT, 120), (LEFT, 240), (LEFT, 268))
FOLLOWING_PAGES = ((LEFT, 7), (LEFT, 140), (LEFT, 252), (LEFT, 280))


def png(width: int, height: int, patches: tuple[tuple[int, int], ...] = (), scale: int = 1) -> bytes:
	"""A white PNG without transparency, scale pixels to the millimetre, with a dark patch at each place."""

	def chunk(kind: bytes, data: bytes) -> bytes:
		return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

	def row(y: int) -> bytes:
		inked = [left for left, top in patches if top * scale <= y < (top + PATCH) * scale]
		return b"".join(
			INK if any(left * scale <= x < (left + PATCH) * scale for left in inked) else WHITE
			for x in range(width)
		)

	rows = b"".join(b"\x00" + row(y) for y in range(height))
	header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
	return (
		b"\x89PNG\r\n\x1a\n"
		+ chunk(b"IHDR", header)
		+ chunk(b"IDAT", zlib.compress(rows, 9))
		+ chunk(b"IEND", b"")
	)


def svg(patches: tuple[tuple[int, int], ...] = ()) -> bytes:
	"""A clear SVG of the sheet with a viewBox alone, as a drawing program exports it, with a dark patch at each
	place."""
	marks = "".join(
		f'<rect x="{left}" y="{top}" width="{PATCH}" height="{PATCH}" fill="#333333"/>'
		for left, top in patches
	)
	return (
		'<?xml version="1.0" encoding="UTF-8"?>\n'
		f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}">{marks}</svg>\n'
	).encode()


def jpeg(width: int, height: int) -> bytes:
	"""The start of a JPEG up to the frame that carries its size; no generator could print it."""
	frame = struct.pack(">BHHB", 8, height, width, 3) + bytes(9)
	return (
		b"\xff\xd8\xff\xe0"
		+ struct.pack(">H", 16)
		+ b"JFIF\x00"
		+ bytes(9)
		+ b"\xff\xc0"
		+ struct.pack(">H", len(frame) + 2)
		+ frame
	)


def first_page() -> bytes:
	"""The letter paper of the first page of the proof: a scan, white where it is blank."""
	return png(WIDTH * 4, HEIGHT * 4, FIRST_PAGE, scale=4)


def following_pages() -> bytes:
	"""The letter paper of the following pages of the proof: a drawing, clear where it is blank."""
	return svg(FOLLOWING_PAGES)
