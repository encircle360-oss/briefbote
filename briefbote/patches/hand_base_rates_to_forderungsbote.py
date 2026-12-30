"""Hand the base rates of the Einstellungen Geschäftspost to Forderungsbote after the files of the apps are synced, so
that the series of Forderungsbote is saved with its current DocType; Frappe keeps the table of the earlier DocType.

Forderungsbote keeps the base rate of § 247 BGB as the series forderungsbote.api.GERMAN_BASE_RATE with every value the
Deutsche Bundesbank published, and takes over the rates a site entered by hand when it is installed. Where it was
installed before, this patch does the same: a rate of a table for a 1 January or 1 July, within the band Briefbote
accepted from the Bundesbank, that the series does not hold, is added; a date for which the companies kept different
rates is left out, and the series never changes a value it holds. Each rate left out is named in the output of the
migration and in the Error Log. Where a company had the base rate fetched automatically, the series gets its automatic
retrieval switched on; it is never switched off here.

Without Forderungsbote nothing happens. Frappe keeps the tables of the base rates and of the dunning levels after
their DocTypes are gone, and Forderungsbote reads them by name when it is installed and when a company loads its
German levels (days to pay and texts)."""

from datetime import date
from decimal import Decimal

import frappe
from frappe.utils import flt, getdate

from briefbote.briefbote import receivables

APP = "forderungsbote"
TABLE = "Business Document Base Rate"
SETTINGS = "Business Document Settings"
AUTOMATIC = "base_rate_auto_update"
SERIES = "Reference Interest Rate"
LOG_TITLE = "Briefbote: base rates left out of the hand-over to Forderungsbote"
NOT_HALF_YEAR = "The base rate {0} % from {1} is not valid from a 1 January or 1 July and is left out."
OUT_OF_BAND = "The base rate {0} % from {1} lies outside -5 % to 15 % and is left out."
DIFFERENT = "The companies kept different base rates from {0} ({1}); none is handed over, enter the right one by hand."
LOWEST = Decimal(-5)
HIGHEST = Decimal(15)


def fetched_automatically() -> bool:
	"""Whether a company had the earlier settings fetch the base rate automatically; Frappe keeps the column."""
	if AUTOMATIC not in frappe.db.get_table_columns(SETTINGS):
		return False
	settings = frappe.qb.DocType(SETTINGS)
	return any(frappe.qb.from_(settings).select(settings[AUTOMATIC]).run(pluck=True))


def execute():
	if not receivables.installed() or not frappe.db.table_exists(TABLE, cached=False):
		return
	series = frappe.get_attr(f"{APP}.api.GERMAN_BASE_RATE")
	if not frappe.db.exists(SERIES, series):
		return
	table = frappe.qb.DocType(TABLE)
	found: dict[date, set[Decimal]] = {}
	skipped = []
	for day, value in frappe.qb.from_(table).select(table.valid_from, table.rate).run():
		if not day or value is None:
			continue
		day, rate = getdate(day), Decimal(str(flt(value, 4)))
		if day.day != 1 or day.month not in (1, 7):
			skipped.append(NOT_HALF_YEAR.format(rate, day))
		elif not LOWEST <= rate <= HIGHEST:
			skipped.append(OUT_OF_BAND.format(rate, day))
		else:
			found.setdefault(day, set()).add(rate)
	doc = frappe.get_doc(SERIES, series)
	held = {getdate(row.valid_from) for row in doc.get("values") or ()}
	lacking = []
	for day, rates in sorted(found.items()):
		if day in held:
			continue
		if len(rates) > 1:
			skipped.append(DIFFERENT.format(day, ", ".join(str(rate) for rate in sorted(rates))))
			continue
		lacking.append((day, next(iter(rates))))
	for day, rate in lacking:
		doc.append("values", {"valid_from": day, "rate": float(rate)})
	automatic = fetched_automatically() and not doc.automatic_retrieval
	if automatic:
		doc.automatic_retrieval = 1
	if lacking or automatic:
		doc.save(ignore_permissions=True)
	for note in skipped:
		print(note)  # noqa: T201 - the output of bench migrate is where an operator reads it
	if skipped:
		frappe.log_error(title=LOG_TITLE, message="\n".join(skipped))
