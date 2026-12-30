"""A site whose ERP-Germany does not keep the legal and tax identity, as CI checks it: once without ERP-Germany, once
with its latest release, which has no identity yet.

	bench --site <site> execute briefbote.tests.without_erp_germany.check --kwargs "{'state': 'absent'}"
	bench --site <site> execute briefbote.tests.without_erp_germany.check --kwargs "{'state': 'too old'}"

Briefbote keeps printing: the footer names the company, its address and contact, the USt-IdNr. of the field tax_id of
ERPNext and the bank account; it lacks registered office, management and Steuernummer, and the first page says so in a
finding. Every invoice carries the finding that the small-business status is unknown, and the check of the settings
names the missing source as an error. The tests of the site prove the same with ERP-Germany installed and its absence
simulated (briefbote/tests/test_printing.py)."""

import sys

import frappe
from frappe.translate import print_language

from briefbote.briefbote import identity, printing, setup
from briefbote.invoice import completeness
from briefbote.setup import check as checks
from briefbote.tests import print_documents as documents

INVOICE = "RE-2026-0101"
FINDINGS = {"absent": checks.IDENTITY_ABSENT, "too old": checks.IDENTITY_TOO_OLD}


def problems(state: str) -> list[str]:
	frappe.flags.briefbote_identity = None
	found = []
	if identity.state() != state:
		found.append(f"ERP-Germany ist {identity.state()} statt {state}.")
	doc = frappe.get_doc("Sales Invoice", INVOICE)
	with print_language("de"):
		frame = printing.briefbote_letter(doc)
		invoice = printing.briefbote_invoice(doc)
		finding = printing.t(identity.FINDINGS[state])
		unknown = printing.t(completeness.SMALL_BUSINESS_UNKNOWN).split("{")[0]
	foot = " ".join(line for block in frame["footer"] for line in block).replace("\u00a0", " ")
	if frame["identity_findings"] != [finding]:
		found.append(f"Der Befund der ersten Seite ist „{frame['identity_findings']}“ statt „{finding}“.")
	for kept in (documents.COMPANY, "USt-IdNr.: DE123456789", "IBAN DE04"):
		if kept not in foot:
			found.append(f"Der Fuß nennt „{kept}“ nicht: {foot}")
	for lacking in ("Sitz:", "Geschäftsführer", "Steuernummer"):
		if lacking in foot:
			found.append(f"Der Fuß nennt „{lacking}“ ohne ERP-Germany: {foot}")
	if not any(text.startswith(unknown) for text in invoice["findings"]):
		found.append(
			f"Die Rechnung nennt den unbekannten Kleinunternehmerstatus nicht: {invoice['findings']}"
		)
	messages = [row["message"] for row in setup.check(documents.COMPANY)]
	if FINDINGS[state] not in messages:
		found.append(f"Die Prüfung der Einstellungen nennt die fehlende Quelle nicht: {messages}")
	html = frappe.get_print("Sales Invoice", INVOICE, "Rechnung", no_letterhead=0)
	if "bb-findings" not in html:
		found.append("Der Ausdruck der Rechnung zeigt keinen Befund.")
	return found


def check(state: str) -> None:
	frappe.set_user("Administrator")
	documents.run()
	found = problems(state)
	sys.stdout.write(
		(
			"\n".join(found)
			or f"Ohne die Identität von ERP-Germany ({state}): Fuß mit Befund, Prüfung mit Fehler."
		)
		+ "\n"
	)
	if found:
		raise SystemExit(
			"Der Druck ohne die Identität von ERP-Germany hält nicht, was er soll:\n" + "\n".join(found)
		)
