"""Hand the base rates of the Einstellungen Geschäftspost to Forderungsbote before the files of the apps are synced.

Forderungsbote keeps the base rate of § 247 BGB as the series forderungsbote.api.GERMAN_BASE_RATE with every value the
Deutsche Bundesbank published, and takes over the rates a site entered by hand when it is installed. Where it was
installed before, this patch does the same: a rate of a table for a 1 January or 1 July, within the band Briefbote
accepted from the Bundesbank, that the series does not hold, is added; a date for which the companies kept different
rates is left out, and the series never changes a value it holds.

Without Forderungsbote nothing happens. Frappe keeps the tables of the base rates and of the dunning levels after
their DocTypes are gone, and Forderungsbote reads them by name when it is installed and when a company loads its
German levels (days to pay and texts)."""

from datetime import date
from decimal import Decimal

import frappe
from frappe.utils import flt, getdate

APP = "forderungsbote"
TABLE = "Business Document Base Rate"
SERIES = "Reference Interest Rate"
LOWEST = Decimal(-5)
HIGHEST = Decimal(15)


def execute():
	if APP not in frappe.get_installed_apps() or not frappe.db.table_exists(TABLE, cached=False):
		return
	series = frappe.get_attr(f"{APP}.api.GERMAN_BASE_RATE")
	if not frappe.db.exists(SERIES, series):
		return
	table = frappe.qb.DocType(TABLE)
	found: dict[date, set[Decimal]] = {}
	for day, value in frappe.qb.from_(table).select(table.valid_from, table.rate).run():
		if not day or value is None:
			continue
		day, rate = getdate(day), Decimal(str(flt(value, 4)))
		if day.day == 1 and day.month in (1, 7) and LOWEST <= rate <= HIGHEST:
			found.setdefault(day, set()).add(rate)
	doc = frappe.get_doc(SERIES, series)
	held = {getdate(row.valid_from) for row in doc.get("values") or ()}
	lacking = [
		(day, rates.pop()) for day, rates in sorted(found.items()) if day not in held and len(rates) == 1
	]
	for day, rate in lacking:
		doc.append("values", {"valid_from": day, "rate": float(rate)})
	if lacking:
		doc.save(ignore_permissions=True)
