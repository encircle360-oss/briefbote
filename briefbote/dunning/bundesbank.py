"""The base rate of § 247 BGB from the page on which the Deutsche Bundesbank publishes it, and what of a fetched page
the table of a company takes. The table is never overwritten: a page changes it only by appending the half-years after
its newest row, and only where the page agrees with every row the table holds for a date the page names. Fetching and
saving are left to briefbote/briefbote/base_rates.py; docs/mahnung.md describes the rules for the user.

The page is read rather than the time series BBIN1.M.DE.BBK.BBKBAS2.EUR.ME of the statistics web service of the
Bundesbank: the series holds a value per month and carries a new half-year only once the series reaches that month,
while the page names the rate as soon as the Bundesbank has announced it.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from html.parser import HTMLParser

from briefbote.dunning.interest import BaseRate

SOURCE = "https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820"

# The page lists every half-year since July 2002; a handful of rows or fewer is a changed page, not the table.
MIN_ROWS = 5
# The retrieval runs daily; a week without success means it fails, not that a run was missed.
OVERDUE_AFTER = timedelta(days=7)

TOO_FEW = (
	"The page of the Deutsche Bundesbank held {0} base rates instead of at least {1}; nothing was changed."
)
TWICE = "The page of the Deutsche Bundesbank names two base rates for {0}; nothing was changed."
CONTRADICTS = "The page of the Deutsche Bundesbank names another base rate than the table for {0}; nothing was changed. Compare the table with the page and correct it by hand where it is wrong."
OLDER = "The newest base rate on the page of the Deutsche Bundesbank is valid from {0}, before the newest of the table from {1}; nothing was changed."
UNREACHABLE = "The page of the Deutsche Bundesbank could not be fetched ({0}); nothing was changed."
ADDED_ROWS = "Added from the page of the Deutsche Bundesbank: {0}."
ADDED_ROW = "{0} % valid from {1}"
NOTHING_NEWER = (
	"The page of the Deutsche Bundesbank names no base rate newer than those of the table; nothing was added."
)
SWITCHED_OFF = "The automatic retrieval of the base rate is switched off for {0}. Switch it on and save the settings first."
OVERDUE_SINCE = "The base rate is to be fetched automatically from the Deutsche Bundesbank, but no retrieval has succeeded since {0}; the Error Log says why."
OVERDUE_NEVER = "The base rate is to be fetched automatically from the Deutsche Bundesbank, but no retrieval has succeeded yet; the Error Log says why, and Fetch Now tries at once."
TITLE_UNREACHABLE = "Base rate: Bundesbank not reachable"
TITLE_REFUSED = "Base rate: retrieval refused"
TITLE_NOT_SAVED = "Base rate: table not updated"
FETCH_NOW = "Fetch Now"
DIALOG_TITLE = "Base Rate from the Deutsche Bundesbank"
TEXTS = (
	TOO_FEW,
	TWICE,
	CONTRADICTS,
	OLDER,
	UNREACHABLE,
	ADDED_ROWS,
	ADDED_ROW,
	NOTHING_NEWER,
	SWITCHED_OFF,
	OVERDUE_SINCE,
	OVERDUE_NEVER,
	TITLE_UNREACHABLE,
	TITLE_REFUSED,
	TITLE_NOT_SAVED,
	FETCH_NOW,
	DIALOG_TITLE,
)

MINUS_SIGNS = (0x2212, 0x2012, 0x2013, 0x2014, 0xFE63, 0xFF0D)
RATE = re.compile(r"([+-]?\d+(?:[.,]\d+)?)%")
VALID_FROM = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
CELLS = ("td", "th")


class Result(StrEnum):
	ADDED = "added"
	NOTHING_NEW = "nothing new"
	REFUSED = "refused"


@dataclass(frozen=True, slots=True)
class Decision:
	result: Result
	rows: tuple[BaseRate, ...] = ()
	reason: str = ""
	values: tuple = ()


class _Rows(HTMLParser):
	"""The text of each cell of each row of the tables of a page."""

	def __init__(self):
		super().__init__()
		self.rows: list[list[str]] = []
		self._row: list[str] | None = None
		self._cell: list[str] | None = None

	def handle_starttag(self, tag, attrs):
		if tag == "tr":
			self._row, self._cell = [], None
		elif tag in CELLS and self._row is not None:
			self._cell = []

	def handle_endtag(self, tag):
		if tag in CELLS and self._row is not None and self._cell is not None:
			self._row.append("".join(self._cell))
			self._cell = None
		elif tag == "tr" and self._row is not None:
			self.rows.append(self._row)
			self._row = self._cell = None

	def handle_data(self, data):
		if self._cell is not None:
			self._cell.append(data)


def _compact(text: str) -> str:
	"""The text without spaces and invisible format characters, every minus sign the hyphen: the page writes a
	negative rate as U+2212, a word joiner and a narrow no-break space before the digits."""
	kept = "".join(char for char in text if not char.isspace() and unicodedata.category(char) != "Cf")
	return kept.translate(dict.fromkeys(MINUS_SIGNS, "-"))


def _rate(text: str) -> Decimal | None:
	found = RATE.fullmatch(_compact(text))
	return Decimal(found[1].replace(",", ".")) if found else None


def _valid_from(text: str) -> date | None:
	"""Only 1 January and 1 July: § 247 Abs. 1 Satz 2 BGB changes the base rate on these days and on no other."""
	found = VALID_FROM.fullmatch(_compact(text))
	if not found or found[1] != "01" or found[2] not in ("01", "07"):
		return None
	return date(int(found[3]), int(found[2]), 1)


def _row(cells: list[str]) -> BaseRate | None:
	if len(cells) != 2:
		return None
	rates = [_rate(cell) for cell in cells if _rate(cell) is not None]
	dates = [_valid_from(cell) for cell in cells if _valid_from(cell) is not None]
	return BaseRate(dates[0], rates[0]) if len(rates) == 1 and len(dates) == 1 else None


def parse(page: str) -> tuple[BaseRate, ...]:
	"""Each row of the page with a rate in percent and a date of 1 January or 1 July, by date; a row the page holds
	twice reads once, two rates for one date both stay for decide() to refuse."""
	reader = _Rows()
	reader.feed(page)
	reader.close()
	found = {_row(cells) for cells in reader.rows} - {None}
	return tuple(sorted(found, key=lambda row: (row.valid_from, row.rate)))


def decide(stored: Iterable[BaseRate], fetched: Sequence[BaseRate]) -> Decision:
	"""What the table of a company takes from a fetched page: the rows after its newest one, or nothing, with the
	reason, where the page is implausible or contradicts the table."""
	stored = list(stored)
	if len(fetched) < MIN_ROWS:
		return Decision(Result.REFUSED, reason=TOO_FEW, values=(len(fetched), MIN_ROWS))
	published: dict[date, Decimal] = {}
	twice = set()
	for row in fetched:
		if published.setdefault(row.valid_from, row.rate) != row.rate:
			twice.add(row.valid_from)
	if twice:
		return Decision(Result.REFUSED, reason=TWICE, values=(tuple(sorted(twice)),))
	contradicted = sorted(
		row.valid_from for row in stored if published.get(row.valid_from, row.rate) != row.rate
	)
	if contradicted:
		return Decision(Result.REFUSED, reason=CONTRADICTS, values=(tuple(contradicted),))
	if not stored:
		return Decision(Result.ADDED, rows=tuple(fetched))
	newest_stored = max(row.valid_from for row in stored)
	newest_fetched = max(published)
	if newest_fetched < newest_stored:
		return Decision(Result.REFUSED, reason=OLDER, values=(newest_fetched, newest_stored))
	new = tuple(row for row in fetched if row.valid_from > newest_stored)
	return Decision(Result.ADDED, rows=new) if new else Decision(Result.NOTHING_NEW)


def retrieval_overdue(enabled: bool, last_success: datetime | None, now: datetime) -> bool:
	"""Whether the automatic retrieval is switched on and has not succeeded for longer than OVERDUE_AFTER."""
	return enabled and (last_success is None or now - last_success > OVERDUE_AFTER)
