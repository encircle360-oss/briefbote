"""The upgrade of a site from the released Briefbote, whose Einstellungen Geschäftspost kept the particulars of the
company, to the Briefbote that reads them from ERP-Germany, as CI proves it in the job Upgrade of the company
particulars:

	bench --site <site> execute briefbote.tests.upgrade_identity.before --kwargs "{'directory': '<directory>'}"
	(ERP-Germany is installed, the newer Briefbote is checked out, bench migrate runs)
	bench --site <site> execute briefbote.tests.upgrade_identity.after --kwargs "{'directory': '<directory>'}"

before runs with the released Briefbote, from a copy of this file: its proof writes the settings of three invented
companies with registered office, register, Steuernummer and managing directors, and before writes down what the
settings hold and what the footer of an invoice names. after checks the upgraded site: the particulars are in the
fields of ERP-Germany, the management valid from the day of the first invoice, a Steuernummer in the form of a notice
(which needs its Bundesland, unknown to the settings) named as refused by ERP-Germany's check instead of moved, the values of the settings
still readable, the invoice carrying the finding of the unknown small-business status until the tax regime is recorded
in ERP-Germany and then the same particulars as before without a finding, and a second run of the hand-over changing
nothing.

Only Frappe is imported at the top, so that before also runs with the released Briefbote."""

import html
import json
import re
import sys
from pathlib import Path

import frappe

FILE = "identity-before.json"
SETTINGS = "Business Document Settings"
INVOICE = "RE-2026-0101"
OLD_FIELDS = (
	"registered_office",
	"register_court",
	"register_number",
	"tax_number",
	"managing_directors",
	"executive_board",
	"supervisory_board_chair",
)
LOG_TITLE = "Briefbote: particulars of the company handed to ERP-Germany"
FOOT = ("Sitz: Musterstadt", "Amtsgericht Musterstadt", "HRB 99999", "Erika Mustermann", "Max Mustermann")


def _text(markup: str) -> str:
	return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).replace("\u00a0", " ").split())


def printout() -> str:
	from frappe.translate import print_language

	with print_language("de"):
		return _text(frappe.get_print("Sales Invoice", INVOICE, "Rechnung", no_letterhead=0))


def settings() -> dict:
	columns = [column for column in OLD_FIELDS if column in frappe.db.get_table_columns(SETTINGS)]
	return {
		row.name: {column: row.get(column) or "" for column in columns}
		for row in frappe.get_all(SETTINGS, fields=["name", *columns])
	}


def before(directory: str) -> None:
	from briefbote.tests import print_documents

	frappe.set_user("Administrator")
	# A site set up with the wizard has the warehouse types; ERPNext saves a company only with them.
	if not frappe.db.exists("Warehouse Type", "Transit"):
		frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert(ignore_permissions=True)
	print_documents.run()
	frappe.db.commit()
	found = {"settings": settings(), "printout": printout()}
	missing = [particular for particular in FOOT if particular not in found["printout"]]
	if missing:
		raise SystemExit(f"Der frühere Fuß nennt {missing} nicht: {found['printout']}")
	Path(directory).mkdir(parents=True, exist_ok=True)
	(Path(directory) / FILE).write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
	sys.stdout.write(f"Vor dem Update: Einstellungen von {len(found['settings'])} Unternehmen notiert.\n")


def company(name: str) -> dict:
	frappe.clear_document_cache("Company", name)
	doc = frappe.get_doc("Company", name)
	return {
		"registered_office": doc.get("registered_office") or "",
		"register": " ".join(part for part in (doc.get("register_type"), doc.get("register_number")) if part),
		"register_court": doc.get("register_court") or "",
		"officers": sorted((row.officer_name, row.role) for row in doc.get("officers") or ()),
		"derived": all(row.get("first_day_derived") for row in doc.get("officers") or ()),
		"tax_numbers": [row.number for row in doc.get("tax_registrations") or () if row.kind == "Tax Number"],
	}


def regular_taxpayer(company: str) -> None:
	"""The company taxed as a regular taxpayer since 2020, recorded the way ERP-Germany documents a fact of taxation
	(record_tax_regime), so that its invoices know their small-business status as the earlier Briefbote assumed it."""
	if "erp_germany" not in frappe.get_installed_apps():
		return
	frappe.get_attr("erp_germany.identity.record_tax_regime")(
		company,
		"2020-01-01",
		reason="Regelbesteuerung des Beispiels seit 2020",
		small_business=0,
		vat_taxation="Agreed Consideration",
		permanent_extension=0,
		ignore_permissions=True,
	)


def after(directory: str) -> None:
	from briefbote.briefbote import identity, identity_handover

	frappe.set_user("Administrator")
	saved = json.loads((Path(directory) / FILE).read_text(encoding="utf-8"))
	found = []
	frappe.flags.briefbote_identity = None
	if not identity.installed():
		found.append(f"ERP-Germany hält die Identität nicht: {identity.state()}")
	if settings() != saved["settings"]:
		found.append(
			f"Die Werte der Einstellungen sind nicht mehr lesbar: {settings()} statt {saved['settings']}"
		)
	logged = frappe.get_all("Error Log", filters={"method": LOG_TITLE}, pluck="error")
	for name, old in saved["settings"].items():
		held = company(name)
		if old.get("registered_office") and held["registered_office"] != old["registered_office"]:
			found.append(f"{name}: Sitz {held['registered_office']!r} statt {old['registered_office']!r}.")
		if old.get("register_number") and held["register"] != old["register_number"]:
			found.append(f"{name}: Register {held['register']!r} statt {old['register_number']!r}.")
		if old.get("register_court") and held["register_court"] != old["register_court"]:
			found.append(
				f"{name}: Registergericht {held['register_court']!r} statt {old['register_court']!r}."
			)
		directors = sorted(
			(line.strip(), "Managing Director")
			for line in (old.get("managing_directors") or "").splitlines()
			if line.strip()
		)
		if directors and held["officers"] != directors:
			found.append(f"{name}: Geschäftsführung {held['officers']} statt {directors}.")
		if directors and not held["derived"]:
			found.append(f"{name}: die Geschäftsführung ist nicht als abgeleitet markiert.")
		number = old.get("tax_number")
		if number and held["tax_numbers"]:
			found.append(
				f"{name}: die Steuernummer {number} ohne Bundesland ist übernommen: {held['tax_numbers']}."
			)
		if number and not any(
			f"{name}: ERP-Germany's check refuses the Steuernummer" in entry for entry in logged
		):
			found.append(f"{name}: das Fehlerprotokoll nennt die abgelehnte Steuernummer {number} nicht.")
	unknown = printout()
	if "Kleinunternehmer ist, ist nicht bekannt" not in unknown:
		found.append(f"Vor der Besteuerung in ERP-Germany fehlt der Befund des Kleinunternehmers: {unknown}")
	for name in saved["settings"]:
		regular_taxpayer(name)
	text = printout()
	found += [
		f"Der Fuß nennt „{particular}“ nicht mehr: {text}" for particular in FOOT if particular not in text
	]
	if "ERP-Germany" in text:
		found.append(f"Der Ausdruck trägt einen Befund zu ERP-Germany: {text}")
	companies = {name: company(name) for name in saved["settings"]}
	identity_handover.execute()
	if {name: company(name) for name in saved["settings"]} != companies:
		found.append("Ein zweiter Lauf der Übergabe hat etwas geändert.")
	if len(frappe.get_all("Error Log", filters={"method": LOG_TITLE})) != len(logged):
		found.append("Ein zweiter Lauf der Übergabe hat das Fehlerprotokoll noch einmal beschrieben.")
	sys.stdout.write(
		(
			"\n".join(found)
			or "Nach dem Update: Sitz, Register und Geschäftsführung bei ERP-Germany, Fuß wie vorher."
		)
		+ "\n"
	)
	if found:
		sys.stderr.write("".join(f"PROBLEM: {line}\n" for line in found))
		sys.stderr.flush()
		raise SystemExit("Das Update hat nicht gehalten, was es soll.")
