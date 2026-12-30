"""A site with the print app alone, without Forderungsbote, as CI checks it before installing Forderungsbote:

	bench --site <site> execute briefbote.tests.without_forderungsbote.check

The site holds nothing of SEPA direct debit, invoices print with a request to transfer whatever their mode of payment,
the print format Rechnung renders, a Dunning with interest or a fee prints its open invoices with a finding instead of a claim, a reminder without them
asks for payment, and the check
of the settings says that Forderungsbote is missing. The tests of the site prove the same with Forderungsbote
installed and its absence simulated (briefbote/tests/test_direct_debit_printing.py, briefbote/tests/test_dunning_printing.py)."""

import sys

import frappe
from frappe.translate import print_language

from briefbote.briefbote import dunning, printing, receivables, setup
from briefbote.setup import check as checks
from briefbote.tests import print_documents as documents
from briefbote.tests.test_direct_debit_printing import make_payment_terms

INVOICE = "RE-2026-0101"
TEMPLATE = "Muster Lastschrift"


def problems() -> list[str]:
	found = []
	if receivables.installed():
		found.append("Forderungsbote ist installiert.")
	if frappe.db.exists("DocType", receivables.MANDATE):
		found.append("Der DocType SEPA Mandate ist da.")
	if frappe.get_meta("Sales Invoice").has_field("sepa_mandate"):
		found.append("Die Ausgangsrechnung hat das Feld sepa_mandate.")
	doc = frappe.get_doc("Sales Invoice", INVOICE)
	from erpnext.controllers.accounts_controller import get_payment_terms

	rows = get_payment_terms(TEMPLATE, doc.posting_date, doc.grand_total, doc.base_grand_total)
	doc.set("payment_schedule", rows)
	doc.due_date = rows[-1].due_date
	with print_language("de"):
		payment = printing.briefbote_invoice(doc)["payment"]
	if not payment or not payment[0].startswith("Bitte überweisen Sie"):
		found.append(f"Die Rechnung bittet nicht um Überweisung: {payment}")
	if "Rechnung" not in (frappe.get_print("Sales Invoice", INVOICE, print_format="Rechnung", doc=doc) or ""):
		found.append("Das Druckformat Rechnung druckt nicht.")
	reminder = frappe.new_doc("Dunning")
	reminder.update(
		{
			"name": "MZ-OHNE-0001",
			"company": documents.COMPANY,
			"customer": doc.customer,
			"customer_name": doc.customer,
			"posting_date": "2026-12-15",
			"currency": "EUR",
			"docstatus": 1,
			"total_outstanding": doc.grand_total,
			"total_interest": 5,
			"dunning_fee": 40,
			"grand_total": doc.grand_total + 45,
		}
	)
	reminder.append(
		"overdue_payments",
		{
			"sales_invoice": INVOICE,
			"due_date": doc.due_date,
			"payment_amount": doc.grand_total,
			"outstanding": doc.grand_total,
		},
	)
	with print_language("de"):
		letter = dunning.briefbote_dunning(reminder)
	if len(letter["findings"]) != 1 or "Forderungsbote" not in letter["findings"][0]:
		found.append(f"Die Mahnung nennt Forderungsbote nicht: {letter['findings']}")
	if len(letter["totals"]) != 1 or letter["text"] or letter["bank"]:
		found.append(f"Die Mahnung fordert ohne Forderungsbote: {letter['totals']}")
	reminder.update(
		{
			"total_interest": 0,
			"dunning_fee": 0,
			"grand_total": doc.grand_total,
			"body_text": "<p>Bitte zahlen Sie.</p>",
		}
	)
	with print_language("de"):
		plain = dunning.briefbote_dunning(reminder)
	if plain["findings"] or not plain["text"] or not plain["bank"]:
		found.append(
			f"Die Erinnerung ohne Kosten bittet ohne Forderungsbote nicht um Zahlung: {plain['findings']}"
		)
	messages = [row["message"] for row in setup.check(documents.COMPANY)]
	if frappe._(checks.NO_RECEIVABLES) not in messages:
		found.append(f"Die Prüfung nennt Forderungsbote nicht: {messages}")
	return found


def check() -> None:
	frappe.set_user("Administrator")
	documents.run()
	make_payment_terms()
	found = problems()
	sys.stdout.write(("\n".join(found) or "Die Site druckt ohne Forderungsbote wie erwartet.") + "\n")
	if found:
		raise SystemExit("Briefbote druckt ohne Forderungsbote nicht, wie es soll.")
