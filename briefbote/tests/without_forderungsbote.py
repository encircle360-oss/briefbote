"""A site with the print app alone, without Forderungsbote, as CI checks it before installing Forderungsbote:

	bench --site <site> execute briefbote.tests.without_forderungsbote.check

The site holds nothing of SEPA direct debit, invoices print with a request to transfer whatever their mode of payment,
the print format Rechnung renders, and the check of the settings says that Forderungsbote is missing. The tests of the
site prove the same with Forderungsbote installed and its absence simulated
(briefbote/tests/test_direct_debit_printing.py)."""

import sys

import frappe
from frappe.translate import print_language

from briefbote.briefbote import printing, receivables, setup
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
