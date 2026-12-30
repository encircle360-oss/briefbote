"""A booked invoice of an invented company with a chart of accounts, at fixed past dates, for the dunning check of the
upgrade job (briefbote/tests/upgrade_receivables.py): Forderungsbote dunns it by its German levels, and the print
format Mahnung must print what the Dunning carries. Every name, account and number is invented; a second run finds
what the first made."""

from datetime import date

import frappe
from frappe.utils.nestedset import get_root_of

COMPANY = "Mahnbeispiel GmbH"
ABBR = "MBG"
CUSTOMER = "Zahlungsziel Muster KG"
ITEM = "MAHNBEISPIEL-LEISTUNG"
INVOICE_DATE = date(2026, 6, 1)
DUE_DATE = date(2026, 6, 15)
AMOUNT = 1190
BANK = "Mahnbank Beispiel"
COMPANY_IBAN = "DE04123456780000000041"
BANK_ACCOUNT_NAME = "Geschäftskonto Mahnbeispiel"
PRICE_LIST = "Mahnbeispiel Verkauf"


def _leaf(doctype: str) -> str:
	found = frappe.db.get_value(doctype, {"is_group": 0}, "name", order_by="name")
	if found:
		return found
	field = frappe.scrub(doctype)
	return (
		frappe.get_doc(
			{"doctype": doctype, f"{field}_name": "Muster", f"parent_{field}": get_root_of(doctype)}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _account(name: str, parent: str, root_type: str, account_type: str = "") -> str:
	full = f"{name} - {ABBR}"
	if not frappe.db.exists("Account", full):
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": name,
				"parent_account": frappe.db.get_value(
					"Account", {"account_name": parent, "company": COMPANY, "is_group": 1}, "name"
				),
				"company": COMPANY,
				"root_type": root_type,
				"account_type": account_type,
			}
		).insert(ignore_permissions=True)
	return full


def income_account() -> str:
	"""The account the charges of a Dunning are booked to."""
	return _account("Mahnerträge", "Indirect Income", "Income", "Income Account")


def make() -> str:
	"""Company, customer, item, the settings of the company with its bank account, and the booked invoice; returns the
	invoice. Committed, since the dunning check commits too."""
	from erpnext.setup.setup_wizard.operations.install_fixtures import install
	from frappe.desk.page.setup_wizard.install_fixtures import update_genders

	if not frappe.db.exists("Company", COMPANY):
		update_genders()
		install("Germany")
		if not frappe.db.exists("Fiscal Year", {"year_start_date": "2026-01-01"}):
			frappe.get_doc(
				{
					"doctype": "Fiscal Year",
					"year": "Mahnbeispiel 2026",
					"year_start_date": "2026-01-01",
					"year_end_date": "2026-12-31",
				}
			).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": COMPANY,
				"abbr": ABBR,
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	income_account()
	ledger = _account("Geschäftskonto", "Bank Accounts", "Asset", "Bank")
	if not frappe.db.exists("Bank", BANK):
		frappe.get_doc({"doctype": "Bank", "bank_name": BANK, "swift_number": "MAHNDEB1XXX"}).insert(
			ignore_permissions=True
		)
	bank_account = frappe.db.get_value("Bank Account", {"account_name": BANK_ACCOUNT_NAME})
	if not bank_account:
		bank_account = (
			frappe.get_doc(
				{
					"doctype": "Bank Account",
					"account_name": BANK_ACCOUNT_NAME,
					"bank": BANK,
					"account": ledger,
					"is_company_account": 1,
					"company": COMPANY,
					"iban": COMPANY_IBAN,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	if not frappe.db.exists("Business Document Settings", COMPANY):
		frappe.get_doc(
			{
				"doctype": "Business Document Settings",
				"company": COMPANY,
				"bank_accounts": [{"bank_account": bank_account}],
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": CUSTOMER,
				"customer_type": "Company",
				"customer_group": _leaf("Customer Group"),
				"territory": _leaf("Territory"),
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_group": _leaf("Item Group"),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Price List", PRICE_LIST):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": PRICE_LIST,
				"currency": "EUR",
				"selling": 1,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
	found = frappe.db.get_value("Sales Invoice", {"company": COMPANY, "customer": CUSTOMER, "docstatus": 1})
	if not found:
		invoice = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": COMPANY,
				"customer": CUSTOMER,
				"posting_date": INVOICE_DATE,
				"set_posting_time": 1,
				"due_date": DUE_DATE,
				"currency": "EUR",
				"conversion_rate": 1,
				"selling_price_list": PRICE_LIST,
				"price_list_currency": "EUR",
				"plc_conversion_rate": 1,
				"ignore_pricing_rule": 1,
				"debit_to": frappe.db.get_value("Company", COMPANY, "default_receivable_account"),
				"items": [
					{
						"item_code": ITEM,
						"qty": 1,
						"rate": AMOUNT,
						"income_account": frappe.db.get_value("Company", COMPANY, "default_income_account"),
						"cost_center": frappe.db.get_value("Company", COMPANY, "cost_center"),
					}
				],
				"payment_schedule": [
					{"due_date": DUE_DATE, "invoice_portion": 100, "payment_amount": AMOUNT}
				],
			}
		).insert(ignore_permissions=True)
		invoice.submit()
		found = invoice.name
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the dunning check runs after it in the same session
	return found
