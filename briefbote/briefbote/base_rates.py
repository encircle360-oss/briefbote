"""The base rates of the Einstellungen Geschäftspost: the shipped rates a table lacks, added on every migrate, and the
opt-in retrieval from the Deutsche Bundesbank, daily for the companies that switched it on and by the button „Jetzt
abrufen“. A retrieval is one GET of the time series of its data interface; it sends nothing of the site and appends
rows only as briefbote/dunning/bundesbank.py decides. docs/mahnung.md describes it for the user.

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
from briefbote.dunning.bundesbank import Result

SETTINGS = printing.SETTINGS
ROWS = "Business Document Base Rate"
TABLE = "base_rates"
SWITCH = "base_rate_auto_update"
# Seconds to connect and to wait for data, seconds for the whole response, and its largest size: the series has about
# 9 kB. One attempt per run; the next run is the retry.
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


def _seconds() -> float:
	return time.monotonic()


def fetch() -> str:
	"""The answer of the data interface, only from its own address: no redirect is followed, and a body larger than
	MAX_BYTES or slower than DEADLINE is given up."""
	started = _seconds()
	with requests.get(
		bundesbank.SERIES_SOURCE,
		timeout=TIMEOUT,
		allow_redirects=False,
		stream=True,
		headers={"Accept": "text/csv"},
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


@dataclass(frozen=True, slots=True)
class Reading:
	"""The half-years of the series, or why there are none: the series could not be fetched or was refused."""

	rows: tuple[interest.BaseRate, ...] | None
	result: str = ""
	message: str = ""


def read() -> Reading:
	"""One GET of the series; a failure goes to the Error Log."""
	try:
		text = fetch()
	except (requests.RequestException, FetchFailed, UnicodeDecodeError) as error:
		frappe.log_error(title=_(bundesbank.TITLE_UNREACHABLE), message=frappe.get_traceback())
		return Reading(None, UNREACHABLE, _(bundesbank.UNREACHABLE).format(error))
	try:
		return Reading(bundesbank.parse_series(text))
	except bundesbank.Unreadable as refusal:
		message = _(refusal.reason).format(*[_value(item) for item in refusal.values])
		frappe.log_error(title=_(bundesbank.TITLE_REFUSED), message=message)
		return Reading(None, Result.REFUSED, message)


def _value(value) -> str:
	if isinstance(value, tuple):
		return ", ".join(_value(item) for item in value)
	if isinstance(value, date):
		return formatdate(value)
	return str(value)


def _row(row: interest.BaseRate) -> str:
	return _(bundesbank.ADDED_ROW).format(fmt_money(float(row.rate), precision=2), formatdate(row.valid_from))


def _apply(company: str, fetched: tuple[interest.BaseRate, ...]) -> dict:
	rows, last = _table(company)
	decision = bundesbank.decide(rows, fetched, today())
	if decision.result == Result.REFUSED:
		message = _(decision.reason).format(*[_value(item) for item in decision.values])
		frappe.log_error(
			title=_(bundesbank.TITLE_REFUSED),
			message=message,
			reference_doctype=SETTINGS,
			reference_name=company,
		)
		return {"result": decision.result, "message": message}
	checked = {"base_rate_last_check": now_datetime(), "base_rate_source": bundesbank.SERIES_SOURCE}
	if decision.result == Result.NOTHING_NEW:
		frappe.db.set_value(SETTINGS, company, checked, update_modified=False)
		return {"result": decision.result, "message": _(bundesbank.NOTHING_NEWER)}
	_append(company, decision.rows, last, checked)
	added = ", ".join(_row(row) for row in decision.rows)
	return {"result": decision.result, "message": _(bundesbank.ADDED_ROWS).format(added)}


def daily() -> None:
	"""One GET of the series for all companies that switched the retrieval on, none where no company did."""
	companies = frappe.get_all(SETTINGS, filters={SWITCH: 1}, pluck="name")
	if not companies:
		return
	reading = read()
	if reading.rows is None:
		return
	_each(companies, lambda company: _apply(company, reading.rows))


@frappe.whitelist(methods=["POST"])
def fetch_now(company: str) -> dict:
	"""The retrieval of the daily job for one company, for the button „Jetzt abrufen“: what happened, in the words of
	the user."""
	settings = frappe.get_doc(SETTINGS, company)
	settings.check_permission("write")
	if not settings.get(SWITCH):
		frappe.throw(_(bundesbank.SWITCHED_OFF).format(company))
	reading = read()
	if reading.rows is None:
		return {"result": reading.result, "message": reading.message}
	return _apply(company, reading.rows)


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
