"""The base rates of the Einstellungen Geschäftspost: the shipped rates a table lacks, added on every migrate, and the
opt-in retrieval from the page of the Deutsche Bundesbank, daily for the companies that switched it on and by the
button „Jetzt abrufen“. A retrieval is one GET of that page, sends nothing of the site and appends rows only as
briefbote/dunning/bundesbank.py decides; docs/mahnung.md describes it for the user.
"""

from datetime import date
from decimal import Decimal

import frappe
import requests
from frappe import _
from frappe.utils import fmt_money, formatdate, get_datetime, getdate, now_datetime

from briefbote.briefbote import printing
from briefbote.dunning import bundesbank, interest
from briefbote.dunning.bundesbank import Decision, Result

SETTINGS = printing.SETTINGS
# Seconds to connect and to read; one attempt per run, the next run is the retry.
TIMEOUT = (10, 30)
UNREACHABLE = "unreachable"


def stored(settings) -> list[interest.BaseRate]:
	return [
		interest.BaseRate(getdate(row.valid_from), Decimal(str(row.rate)))
		for row in settings.get("base_rates") or ()
	]


def _append(settings, rows) -> None:
	for row in rows:
		settings.append("base_rates", {"valid_from": row.valid_from, "rate": row.rate})


def add_published() -> None:
	"""Give every table the shipped rates for dates it does not hold; a row it holds stays as it is. Runs on every
	migrate, so a failure is logged rather than stopping the migration."""
	for name in frappe.get_all(SETTINGS, pluck="name"):
		try:
			settings = frappe.get_doc(SETTINGS, name)
			lacking = interest.lacking(stored(settings), interest.PUBLISHED)
			if lacking:
				_append(settings, lacking)
				settings.save(ignore_permissions=True)
		except Exception:
			frappe.log_error(
				title=_(bundesbank.TITLE_NOT_SAVED), reference_doctype=SETTINGS, reference_name=name
			)


def fetch() -> str:
	response = requests.get(bundesbank.SOURCE, timeout=TIMEOUT, headers={"Accept": "text/html"})
	response.raise_for_status()
	return response.content.decode("utf-8")


def _retrieve() -> tuple[tuple[interest.BaseRate, ...] | None, str]:
	"""The rows of the page, or None and the error where it could not be fetched."""
	try:
		return bundesbank.parse(fetch()), ""
	except (requests.RequestException, UnicodeDecodeError) as error:
		frappe.log_error(title=_(bundesbank.TITLE_UNREACHABLE), message=frappe.get_traceback())
		return None, str(error)


def _value(value) -> str:
	if isinstance(value, tuple):
		return ", ".join(_value(item) for item in value)
	if isinstance(value, date):
		return formatdate(value)
	return str(value)


def _row(row: interest.BaseRate) -> str:
	return _(bundesbank.ADDED_ROW).format(fmt_money(float(row.rate), precision=2), formatdate(row.valid_from))


def _apply(company: str, fetched: tuple[interest.BaseRate, ...]) -> dict:
	settings = frappe.get_doc(SETTINGS, company)
	decision: Decision = bundesbank.decide(stored(settings), fetched)
	if decision.result == Result.REFUSED:
		message = _(decision.reason).format(*[_value(item) for item in decision.values])
		frappe.log_error(
			title=_(bundesbank.TITLE_REFUSED),
			message=message,
			reference_doctype=SETTINGS,
			reference_name=company,
		)
		return {"result": decision.result, "message": message}
	checked = {"base_rate_last_check": now_datetime(), "base_rate_source": bundesbank.SOURCE}
	if decision.result == Result.NOTHING_NEW:
		settings.db_set(checked, update_modified=False)
		return {"result": decision.result, "message": _(bundesbank.NOTHING_NEWER)}
	_append(settings, decision.rows)
	settings.update(checked)
	settings.save(ignore_permissions=True)
	return {
		"result": decision.result,
		"message": _(bundesbank.ADDED_ROWS).format(", ".join(_row(row) for row in decision.rows)),
	}


def daily() -> None:
	"""One GET of the page for all companies that switched the retrieval on, none where no company did."""
	companies = frappe.get_all(SETTINGS, filters={"base_rate_auto_update": 1}, pluck="name")
	if not companies:
		return
	fetched, _error = _retrieve()
	if fetched is None:
		return
	for company in companies:
		try:
			_apply(company, fetched)
		except Exception:
			frappe.log_error(
				title=_(bundesbank.TITLE_NOT_SAVED), reference_doctype=SETTINGS, reference_name=company
			)


@frappe.whitelist(methods=["POST"])
def fetch_now(company: str) -> dict:
	"""The retrieval of the daily job for one company, for the button „Jetzt abrufen“: what happened, in the words of
	the user."""
	settings = frappe.get_doc(SETTINGS, company)
	settings.check_permission("write")
	if not settings.base_rate_auto_update:
		frappe.throw(_(bundesbank.SWITCHED_OFF).format(company))
	fetched, error = _retrieve()
	if fetched is None:
		return {"result": UNREACHABLE, "message": _(bundesbank.UNREACHABLE).format(error)}
	return _apply(company, fetched)


def overdue(settings) -> list[str]:
	"""The warning of the check where the switched-on retrieval has not succeeded for a week."""
	last = get_datetime(settings.base_rate_last_check) if settings.base_rate_last_check else None
	if not bundesbank.retrieval_overdue(bool(settings.base_rate_auto_update), last, now_datetime()):
		return []
	if not last:
		return [_(bundesbank.OVERDUE_NEVER)]
	return [_(bundesbank.OVERDUE_SINCE).format(formatdate(last))]
