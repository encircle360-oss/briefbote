"""The base rate of § 247 BGB from the page on which the Deutsche Bundesbank publishes it, and what of a fetched page
the table of a company takes. Only the one table of the page with the column „gültig ab“ is read, and a row of it
that is no plausible base rate refuses the whole page. The table of a company is never overwritten: a page changes it
only by appending the half-years after its newest row, one after the other up to the half-year after today, and only
where the page agrees with every row the table holds for a date the page names. Fetching and saving are left to
briefbote/briefbote/base_rates.py; docs/mahnung.md describes the rules for the user.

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

# The page lists every half-year since July 2002; fewer rows than this are a changed page, not the table.
MIN_ROWS = 5
# The base rate of § 247 BGB exists since 1 January 2002, as the Bundesbank notes on its time series; since then it has
# stayed between -0.88 % and 3.62 %. A rate outside this band is a typo or a changed page.
FIRST_YEAR = 2002
LOWEST = Decimal(-5)
HIGHEST = Decimal(15)
HEADER = "gültigab"
# The retrieval runs daily; a week without success means it fails, not that a run was missed.
OVERDUE_AFTER = timedelta(days=7)

NO_TABLE = "The page of the Deutsche Bundesbank holds no table of base rates with the column “gültig ab”; nothing was changed."
SEVERAL_TABLES = "The page of the Deutsche Bundesbank holds {0} tables of base rates with the column “gültig ab” instead of one; nothing was changed."
UNREADABLE_ROW = "The table of the Deutsche Bundesbank has a row that is no base rate in percent valid from a 1 January or 1 July: “{0}”; nothing was changed."
IMPLAUSIBLE_RATE = "The page of the Deutsche Bundesbank names {0} % from {1}, outside the plausible range from {2} % to {3} %; nothing was changed."
FUTURE = "The page of the Deutsche Bundesbank names a base rate valid from {0}, later than the next half-year from {1}; nothing was changed."
GAP = "The page of the Deutsche Bundesbank names a base rate from {1} but none for the half-year after {0}; nothing was changed."
SAVE_FIRST = "Save the settings first: Fetch Now reloads them."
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
OVERDUE_NEVER = "The base rate is to be fetched automatically from the Deutsche Bundesbank, but no retrieval has succeeded since it was switched on on {0}; the Error Log says why, and Fetch Now tries at once."
TITLE_UNREACHABLE = "Base rate: Bundesbank not reachable"
TITLE_REFUSED = "Base rate: retrieval refused"
TITLE_NOT_SAVED = "Base rate: table not updated"
FETCH_NOW = "Fetch Now"
DIALOG_TITLE = "Base Rate from the Deutsche Bundesbank"
TEXTS = (
	NO_TABLE,
	SEVERAL_TABLES,
	UNREADABLE_ROW,
	IMPLAUSIBLE_RATE,
	FUTURE,
	GAP,
	SAVE_FIRST,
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


class Unreadable(Exception):
	"""A page whose table of base rates cannot be read safely, with the reason for the user."""

	def __init__(self, reason: str, *values):
		super().__init__(reason)
		self.reason, self.values = reason, values


class _Tables(HTMLParser):
	"""The text of each cell of each row of each table of a page; the rows of a nested table belong to it alone."""

	def __init__(self):
		super().__init__()
		self.tables: list[list[list[str]]] = []
		self._open: list[list[list[str]]] = []
		self._row: list[str] | None = None
		self._cell: list[str] | None = None

	def handle_starttag(self, tag, attrs):
		if tag == "table":
			self._open.append([])
			self.tables.append(self._open[-1])
			self._row = self._cell = None
		elif tag == "tr" and self._open:
			self._row, self._cell = [], None
		elif tag in CELLS and self._row is not None:
			self._cell = []

	def handle_endtag(self, tag):
		if tag in CELLS and self._row is not None and self._cell is not None:
			self._row.append("".join(self._cell))
			self._cell = None
		elif tag == "tr" and self._row is not None:
			self._open[-1].append(self._row)
			self._row = self._cell = None
		elif tag == "table" and self._open:
			self._open.pop()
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
	"""Only 1 January and 1 July from 2002: § 247 Abs. 1 Satz 2 BGB changes the base rate on these days and on no
	other."""
	found = VALID_FROM.fullmatch(_compact(text))
	if not found or found[1] != "01" or found[2] not in ("01", "07") or int(found[3]) < FIRST_YEAR:
		return None
	return date(int(found[3]), int(found[2]), 1)


def _row(cells: list[str]) -> BaseRate | None:
	if len(cells) != 2:
		return None
	rates = [_rate(cell) for cell in cells if _rate(cell) is not None]
	dates = [_valid_from(cell) for cell in cells if _valid_from(cell) is not None]
	return BaseRate(dates[0], rates[0]) if len(rates) == 1 and len(dates) == 1 else None


def _is_base_rate_table(rows: list[list[str]]) -> bool:
	return any(HEADER in _compact(cell).lower() for cells in rows for cell in cells)


def _table_rows(rows: list[list[str]]) -> list[BaseRate]:
	"""The rows of the table of base rates; a row without a digit is a heading, any other row must be a base rate."""
	found = []
	for cells in rows:
		if not any(char.isdigit() for cell in cells for char in cell):
			continue
		row = _row(cells)
		if row is None:
			raise Unreadable(UNREADABLE_ROW, " | ".join(" ".join(cell.split()) for cell in cells))
		if not LOWEST <= row.rate <= HIGHEST:
			raise Unreadable(IMPLAUSIBLE_RATE, row.rate, row.valid_from, LOWEST, HIGHEST)
		found.append(row)
	return found


def parse(page: str) -> tuple[BaseRate, ...]:
	"""The rows of the one table of the page with the column „gültig ab“, by date; a row the table holds twice reads
	once, two rates for one date both stay for decide() to refuse. Unreadable where there is no such table with rows,
	more than one, or a row of it that is no plausible base rate."""
	reader = _Tables()
	reader.feed(page)
	reader.close()
	read = [
		rows for rows in (_table_rows(table) for table in reader.tables if _is_base_rate_table(table)) if rows
	]
	if not read:
		raise Unreadable(NO_TABLE)
	if len(read) > 1:
		raise Unreadable(SEVERAL_TABLES, len(read))
	return tuple(sorted(set(read[0]), key=lambda row: (row.valid_from, row.rate)))


def following(day: date) -> date:
	"""The 1 January or 1 July after the half-year that starts on day."""
	return date(day.year, 7, 1) if day.month < 7 else date(day.year + 1, 1, 1)


def _gap(previous: date | None, rows: Sequence[BaseRate]) -> tuple[date, date] | None:
	for row in rows:
		if previous is not None and row.valid_from != following(previous):
			return previous, row.valid_from
		previous = row.valid_from
	return None


def decide(stored: Iterable[BaseRate], fetched: Sequence[BaseRate], today: date) -> Decision:
	"""What the table of a company takes from the rows of a page: the half-years after its newest row, each right
	after the one before, up to the half-year after today; or nothing, with the reason, where the page is implausible
	or contradicts the table. A page that lacks only the next half-year the table already holds by hand is nothing
	new, not a refusal."""
	stored = list(stored)
	fetched = sorted(fetched, key=lambda row: row.valid_from)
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
	limit = following(date(today.year, 1 if today.month < 7 else 7, 1))
	newest_fetched = max(published)
	if newest_fetched > limit:
		return Decision(Result.REFUSED, reason=FUTURE, values=(newest_fetched, limit))
	newest_stored = max((row.valid_from for row in stored), default=None)
	if newest_stored is not None and newest_fetched < newest_stored:
		if newest_stored == following(newest_fetched):
			return Decision(Result.NOTHING_NEW)
		return Decision(Result.REFUSED, reason=OLDER, values=(newest_fetched, newest_stored))
	new = tuple(row for row in fetched if newest_stored is None or row.valid_from > newest_stored)
	gap = _gap(newest_stored, new)
	if gap:
		return Decision(Result.REFUSED, reason=GAP, values=gap)
	return Decision(Result.ADDED, rows=new) if new else Decision(Result.NOTHING_NEW)


def retrieval_overdue(
	enabled: bool, last_success: datetime | None, switched_on: datetime | None, now: datetime
) -> bool:
	"""Whether the automatic retrieval is switched on and has not succeeded for longer than OVERDUE_AFTER, counted
	from the last success or from when it was switched on, whichever is later."""
	since = max((moment for moment in (last_success, switched_on) if moment is not None), default=None)
	return enabled and (since is None or now - since > OVERDUE_AFTER)
