"""The base rates of the Einstellungen Geschäftspost: the shipped rates a table lacks, added on every migrate, and the
opt-in retrieval from the Deutsche Bundesbank, daily for the companies that switched it on and by the button „Jetzt
abrufen“. A retrieval is one GET of the time series of its data interface and, only for a half-year the series does
not carry yet, one GET of its page; it sends nothing of the site and appends rows only as
briefbote/dunning/bundesbank.py decides. docs/mahnung.md describes it for the user.

Rows are inserted into the table directly, without saving the settings: a field of the settings that no longer
validates must not hold back the base rates, and nothing but the table, the time of the check and `modified` changes.
`modified` moves when rows are added, so that a form opened before reports the change instead of saving its older
table over the new rows; it stays when a check finds nothing new.
"""

import json
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import frappe
import requests
from frappe import _
from frappe.utils import fmt_money, formatdate, get_datetime, getdate, now_datetime, nowdate

from briefbote.briefbote import printing
from briefbote.dunning import bundesbank, interest
from briefbote.dunning.bundesbank import Decision, Result

SETTINGS = printing.SETTINGS
ROWS = "Business Document Base Rate"
TABLE = "base_rates"
SWITCH = "base_rate_auto_update"
# Seconds to connect and to wait for data, seconds for the whole response, and its largest size: the page has about
# 350 kB. One attempt per run; the next run is the retry.
TIMEOUT = (10, 30)
DEADLINE = 60
MAX_BYTES = 2_000_000
CHUNK = 64 * 1024
UNREACHABLE = "unreachable"
SAVEPOINT = "briefbote_base_rates"


class FetchFailed(Exception):
	pass


def today() -> date:
	return getdate(nowdate())


def stored(settings) -> list[interest.BaseRate]:
	return [
		interest.BaseRate(getdate(row.valid_from), Decimal(str(row.rate)))
		for row in settings.get(TABLE) or ()
	]


def _table(company: str) -> tuple[list[interest.BaseRate], int]:
	"""The rows of the company as they are in the database, read under a lock on its settings so that two runs cannot
	append the same date, and the highest idx."""
	frappe.db.get_value(SETTINGS, company, "name", for_update=True)
	rows = frappe.get_all(
		ROWS,
		filters={"parent": company, "parenttype": SETTINGS, "parentfield": TABLE},
		fields=["valid_from", "rate", "idx"],
	)
	return (
		[interest.BaseRate(getdate(row.valid_from), Decimal(str(row.rate))) for row in rows],
		max((row.idx for row in rows), default=0),
	)


def _append(company: str, rows, last: int, checked: dict | None = None) -> None:
	for idx, row in enumerate(rows, start=last + 1):
		frappe.get_doc(
			{
				"doctype": ROWS,
				"parent": company,
				"parenttype": SETTINGS,
				"parentfield": TABLE,
				"idx": idx,
				"valid_from": row.valid_from,
				"rate": float(row.rate),
			}
		).db_insert()
	frappe.db.set_value(
		SETTINGS,
		company,
		{"modified": now_datetime(), "modified_by": frappe.session.user, **(checked or {})},
		update_modified=False,
	)


def _each(companies, work) -> None:
	"""Work on each company in a savepoint of its own: a failure is undone and logged, and the others go on."""
	for company in companies:
		frappe.db.savepoint(SAVEPOINT)
		try:
			work(company)
		except Exception:
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.log_error(
				title=_(bundesbank.TITLE_NOT_SAVED), reference_doctype=SETTINGS, reference_name=company
			)
		else:
			frappe.db.release_savepoint(SAVEPOINT)


def _add_published(company: str) -> None:
	rows, last = _table(company)
	lacking = interest.lacking(rows, interest.PUBLISHED)
	if lacking:
		_append(company, lacking, last)


def add_published() -> None:
	"""Give every table the shipped rates for dates it does not hold; a row it holds stays as it is. Runs on every
	migrate, so a failure is logged rather than stopping the migration."""
	_each(frappe.get_all(SETTINGS, pluck="name"), _add_published)


# Address, Accept header, parser and name of each source.
SOURCES = {
	bundesbank.SERIES: (
		bundesbank.SERIES_SOURCE,
		"text/csv",
		bundesbank.parse_series,
		bundesbank.SERIES_NAME,
	),
	bundesbank.PAGE: (bundesbank.SOURCE, "text/html", bundesbank.parse, bundesbank.PAGE_NAME),
}


def _seconds() -> float:
	return time.monotonic()


def fetch(source: str) -> str:
	"""The answer of a source, only from its own address: no redirect is followed, and a body larger than MAX_BYTES or
	slower than DEADLINE is given up."""
	url, accept, _parser, _name = SOURCES[source]
	started = _seconds()
	with requests.get(
		url,
		timeout=TIMEOUT,
		allow_redirects=False,
		stream=True,
		headers={"Accept": accept},
	) as response:
		if response.status_code != 200:
			raise FetchFailed(f"HTTP {response.status_code}")
		body = bytearray()
		for chunk in response.iter_content(chunk_size=CHUNK):
			body += chunk
			if len(body) > MAX_BYTES:
				raise FetchFailed(f"more than {MAX_BYTES} bytes")
			if _seconds() - started > DEADLINE:
				raise FetchFailed(f"more than {DEADLINE} seconds")
	return body.decode("utf-8-sig")


def _read(source: str) -> tuple[tuple[interest.BaseRate, ...] | None, str]:
	"""The half-years of a source, or None and why it was not used; a failed source goes to the Error Log."""
	_url, _accept, parser, name = SOURCES[source]
	try:
		text = fetch(source)
	except (requests.RequestException, FetchFailed, UnicodeDecodeError) as error:
		frappe.log_error(title=_(bundesbank.TITLE_UNREACHABLE), message=frappe.get_traceback())
		return None, _(bundesbank.UNREACHABLE).format(_(name), error)
	try:
		return parser(text), ""
	except bundesbank.Unreadable as refusal:
		message = _(refusal.reason).format(*[_value(item) for item in refusal.values])
		frappe.log_error(title=_(bundesbank.TITLE_SOURCE_REFUSED), message=message)
		return None, message


@dataclass(frozen=True, slots=True)
class Gathered:
	"""What one run read: the combined rows, the sources used and why another was not."""

	combined: bundesbank.Combined | None
	used: tuple[str, ...]
	notes: tuple[str, ...]


def gather() -> Gathered:
	"""At most two GETs: the series, then the page only where page_needed() says so or the series failed."""
	notes = []
	series, note = _read(bundesbank.SERIES)
	notes.append(note)
	page = None
	if series is None or bundesbank.page_needed(series[-1].valid_from, today()):
		page, note = _read(bundesbank.PAGE)
		notes.append(note)
	used = tuple(source for source, rows in ((bundesbank.SERIES, series), (bundesbank.PAGE, page)) if rows)
	combined = bundesbank.combine(series, page) if used else None
	return Gathered(combined, used, tuple(note for note in notes if note))


def _value(value) -> str:
	if isinstance(value, tuple):
		return ", ".join(_value(item) for item in value)
	if isinstance(value, date):
		return formatdate(value)
	return str(value)


def _name(source: str) -> str:
	return _(SOURCES[source][3])


def _row(row: interest.BaseRate, origin: dict) -> str:
	return _(bundesbank.ADDED_ROW).format(
		fmt_money(float(row.rate), precision=2), formatdate(row.valid_from), _name(origin[row.valid_from])
	)


def _sources(gathered: Gathered, added) -> str:
	"""The value of „Quellen des Abrufs“: each source read, with the rows it added."""
	lines = []
	for source in gathered.used:
		line = f"{_name(source)}: {SOURCES[source][0]}"
		dates = [
			formatdate(row.valid_from) for row in added if gathered.combined.origin[row.valid_from] == source
		]
		lines.append(f"{line} ({_(bundesbank.ADDED_FROM).format(', '.join(dates))})" if dates else line)
	return "\n".join(lines)


def _say(message: str, gathered: Gathered) -> str:
	return " ".join((message, *gathered.notes))


def _apply(company: str, gathered: Gathered) -> dict:
	rows, last = _table(company)
	combined = gathered.combined
	decision = (
		Decision(Result.REFUSED, reason=combined.reason, values=combined.values)
		if combined.reason
		else bundesbank.decide(rows, combined.rows, today())
	)
	if decision.result == Result.REFUSED:
		message = _(decision.reason).format(*[_value(item) for item in decision.values])
		frappe.log_error(
			title=_(bundesbank.TITLE_REFUSED),
			message=message,
			reference_doctype=SETTINGS,
			reference_name=company,
		)
		return {"result": decision.result, "message": _say(message, gathered)}
	checked = {"base_rate_last_check": now_datetime(), "base_rate_source": _sources(gathered, decision.rows)}
	if decision.result == Result.NOTHING_NEW:
		frappe.db.set_value(SETTINGS, company, checked, update_modified=False)
		return {"result": decision.result, "message": _say(_(bundesbank.NOTHING_NEWER), gathered)}
	_append(company, decision.rows, last, checked)
	added = ", ".join(_row(row, combined.origin) for row in decision.rows)
	return {"result": decision.result, "message": _say(_(bundesbank.ADDED_ROWS).format(added), gathered)}


def daily() -> None:
	"""One run for all companies that switched the retrieval on, none where no company did."""
	companies = frappe.get_all(SETTINGS, filters={SWITCH: 1}, pluck="name")
	if not companies:
		return
	gathered = gather()
	if gathered.combined is None:
		return
	_each(companies, lambda company: _apply(company, gathered))


@frappe.whitelist(methods=["POST"])
def fetch_now(company: str) -> dict:
	"""The retrieval of the daily job for one company, for the button „Jetzt abrufen“: what happened, in the words of
	the user."""
	settings = frappe.get_doc(SETTINGS, company)
	settings.check_permission("write")
	if not settings.get(SWITCH):
		frappe.throw(_(bundesbank.SWITCHED_OFF).format(company))
	gathered = gather()
	if gathered.combined is None:
		return {"result": UNREACHABLE, "message": _say(_(bundesbank.NO_SOURCE), gathered)}
	return _apply(company, gathered)


def switched_on(settings) -> datetime:
	"""When the retrieval was last switched on, from the versions the settings keep (track_changes); the creation of
	the settings where no version says so, as for settings created with the retrieval on."""
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": SETTINGS, "docname": settings.name},
		fields=["creation", "data"],
		order_by="creation desc",
		limit=100,
	):
		changed = json.loads(version.data or "{}").get("changed") or ()
		if any(field == SWITCH and str(new) in ("1", "True") for field, _old, new in changed):
			return get_datetime(version.creation)
	return get_datetime(settings.creation)


def overdue(settings) -> list[str]:
	"""The warning of the check where the switched-on retrieval has not succeeded for a week, counted from the last
	success or from when the retrieval was switched on, whichever is later."""
	if not settings.get(SWITCH):
		return []
	last = get_datetime(settings.base_rate_last_check) if settings.base_rate_last_check else None
	since = switched_on(settings)
	if not bundesbank.retrieval_overdue(True, last, since, now_datetime()):
		return []
	if last and last >= since:
		return [_(bundesbank.OVERDUE_SINCE).format(formatdate(last))]
	return [_(bundesbank.OVERDUE_NEVER).format(formatdate(since))]
