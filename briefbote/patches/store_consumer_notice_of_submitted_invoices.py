"""Store on each submitted invoice whether its printout pointed a consumer to default 30 days after due date and
receipt (§ 286 Abs. 3 BGB), by the rule that applied when it was printed, so that Briefbote answers Forderungsbote from
what the invoice told (briefbote/briefbote/dunning.py) and not from today's data.

The rule of the earlier Briefbote: printed with Rechnung, the default print format of the Sales Invoice; the customer of
type Individual; at least one instalment the customer transfers himself, an instalment being debited where its mode of
payment was the one the Einstellungen Geschäftspost of the company named for direct debit. That column is read by name,
since Frappe keeps it after its field is gone. The field is made here, since the fixtures are synced after the patches;
an invoice the rule does not cover keeps no, which the hook answers."""

import json
from pathlib import Path

import frappe

from briefbote.briefbote.dunning import NOTICE_FIELD, printed_by_rechnung

SETTINGS = "Business Document Settings"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "custom_field.json"


def make_field() -> None:
	name = f"Sales Invoice-{NOTICE_FIELD}"
	if frappe.db.exists("Custom Field", name):
		return
	row = next(row for row in json.loads(FIXTURE.read_text(encoding="utf-8")) if row["name"] == name)
	frappe.get_doc({key: value for key, value in row.items() if key not in ("name", "modified")}).insert(
		ignore_permissions=True
	)


def _debit_modes() -> dict[str, str]:
	"""The mode of payment each company named for direct debit in the earlier settings, where the column is left."""
	if not frappe.db.table_exists(
		SETTINGS
	) or "direct_debit_mode_of_payment" not in frappe.db.get_table_columns(SETTINGS):
		return {}
	table = frappe.qb.DocType(SETTINGS)
	return dict(frappe.qb.from_(table).select(table.company, table.direct_debit_mode_of_payment).run())


def told(modes: list[str | None], debit_mode: str | None) -> bool:
	"""Whether an invoice of a consumer had an instalment to transfer: no schedule at all, or a row not debited."""
	return not modes or any(not debit_mode or mode != debit_mode for mode in modes)


def execute():
	make_field()
	if not printed_by_rechnung():
		return
	individuals = set(frappe.get_all("Customer", filters={"customer_type": "Individual"}, pluck="name"))
	invoices = frappe.get_all(
		"Sales Invoice", filters={"docstatus": 1, "is_return": 0}, fields=["name", "company", "customer"]
	)
	invoices = [invoice for invoice in invoices if invoice.customer in individuals]
	if not invoices:
		return
	modes: dict[str, list] = {}
	for row in frappe.get_all(
		"Payment Schedule",
		filters={"parenttype": "Sales Invoice", "parent": ("in", [invoice.name for invoice in invoices])},
		fields=["parent", "mode_of_payment", "payment_amount"],
	):
		if row.payment_amount:
			modes.setdefault(row.parent, []).append(row.mode_of_payment)
	debit = _debit_modes()
	for invoice in invoices:
		if told(modes.get(invoice.name, []), debit.get(invoice.company)):
			frappe.db.set_value("Sales Invoice", invoice.name, NOTICE_FIELD, 1, update_modified=False)
