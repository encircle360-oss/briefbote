"""The upgrade of a site from the Briefbote that kept SEPA direct debit, base rates and dunning levels itself to the
Briefbote that reads them from Forderungsbote, as CI proves it in the job Upgrade with Forderungsbote, in every order the two apps can come onto a
site:

	bench --site <site> execute briefbote.tests.upgrade_receivables.before --kwargs "{'directory': '<directory>'}"
	(the newer Briefbote is checked out, bench migrate runs)
	bench --site <site> execute briefbote.tests.upgrade_receivables.after --kwargs "{'directory': '<directory>'}"
	(Briefbote is uninstalled; kept runs with the Python of the bench, since bench execute runs only installed apps)
	briefbote.tests.upgrade_receivables.kept('<directory>')

before runs with the earlier Briefbote, from a copy of this file: it sets up direct debit there as that Briefbote kept
it, in its settings and its DocType SEPA Mandate, with two mandates, a change of one of them in its history and an
invoice that names one, a base rate entered by hand, the automatic retrieval of the base rate, the own title, days and
text of its first dunning level and a fourth level with a text of its own, and writes down
the mandates, the text of the printout Rechnung of an invoice collected by direct debit and the payment part of its
e-invoice (where eu_einvoice is installed). after checks the upgraded site against it: the same mandates with their
history, now in the module of Forderungsbote, the settings where Forderungsbote keeps them, the base rate in its series
with its automatic retrieval on, the German levels of the company with the title, text and days of each kept level
and a fourth level, nothing Forderungsbote reports as not carried over, the same printout and the same payment part, no duplicate hook and no
idle twin in the checks of either app, and a Mahnung that prints the charges, interest periods and deadline of a
Dunning Forderungsbote makes on an invoice of its own invented company. kept checks after an app was uninstalled that the mandates and the link of the invoice are still there.

Only Frappe is imported at the top, so that kept also runs once Briefbote has left the site."""

import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

import frappe

COMPANY = "Beispiel GmbH"
CUSTOMER = "Kunde Muster AG"
INVOICE = "RE-2026-0101"
DEBIT = "Lastschrift Muster"
TERM = "Lastschrift Muster 14 Tage"
TEMPLATE = "Muster Lastschrift (Upgrade)"
CREDITOR_IDENTIFIER = "DE98ZZZ09999999999"
BANK = "Kundenbank Beispiel"
CUSTOMER_IBAN = "DE65123456780532013000"
MANDATE = "SEPA Mandate"
FIELD = "Sales Invoice-sepa_mandate"
FIELDS = (
	"name",
	"company",
	"customer",
	"mandate_reference",
	"scheme",
	"date_of_signature",
	"bank_account",
	"is_default",
	"disabled",
)
RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"
FILE = "receivables-before.json"
# A base rate entered by hand for a half-year the series of Forderungsbote can never ship, before the base rate of
# § 247 BGB existed, and the first level of the earlier settings; both invented.
HAND_RATE = ("1998-07-01", 2.52)
LEVEL_TABLE = "Business Document Dunning Level"
SERIES = "Reference Interest Rate"
LEVEL_TEXT = "Bitte überweisen Sie den offenen Betrag bis zum {deadline}."
LEVEL_DAYS = 10
# The first level kept its own title; the fourth, above the three of Forderungsbote's preset, the title the earlier
# Briefbote printed by default and a text of its own.
LEVEL_TITLE = "Erinnerung"
FINAL_LEVEL = 4
FINAL_TEXT = "Wir übergeben die Forderung nach dem {deadline} einem Inkassounternehmen."
FINAL_DAYS = 7
FINAL_TITLES = {"de": "Letzte Mahnung", "en": "Final Reminder"}
INCOME_ACCOUNT = "Mahnerträge Upgrade"


def _payment_terms() -> None:
	if not frappe.db.exists("Mode of Payment", DEBIT):
		frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": DEBIT, "type": "Bank"}).insert()
	if not frappe.db.exists("Payment Term", TERM):
		frappe.get_doc(
			{
				"doctype": "Payment Term",
				"payment_term_name": TERM,
				"invoice_portion": 100,
				"mode_of_payment": DEBIT,
				"due_date_based_on": "Day(s) after invoice date",
				"credit_days": 14,
			}
		).insert()
	if not frappe.db.exists("Payment Terms Template", TEMPLATE):
		template = frappe.new_doc("Payment Terms Template")
		template.template_name = TEMPLATE
		template.append(
			"terms",
			{
				"payment_term": TERM,
				"invoice_portion": 100,
				"mode_of_payment": DEBIT,
				"due_date_based_on": "Day(s) after invoice date",
				"credit_days": 14,
			},
		)
		template.insert()


def _bank_account() -> str:
	if not frappe.db.exists("Bank", BANK):
		frappe.get_doc({"doctype": "Bank", "bank_name": BANK, "swift_number": "BSPKDEB1XXX"}).insert()
	found = frappe.db.get_value("Bank Account", {"party_type": "Customer", "party": CUSTOMER})
	if found:
		return found
	return (
		frappe.get_doc(
			{
				"doctype": "Bank Account",
				"account_name": f"Konto {CUSTOMER}",
				"bank": BANK,
				"party_type": "Customer",
				"party": CUSTOMER,
				"iban": CUSTOMER_IBAN,
			}
		)
		.insert()
		.name
	)


def _invoice():
	"""The invoice collected by direct debit as a whole under the mandate it names, with the payment schedule ERPNext
	makes from the template."""
	from erpnext.controllers.accounts_controller import get_payment_terms

	doc = frappe.get_doc("Sales Invoice", INVOICE)
	rows = get_payment_terms(TEMPLATE, doc.posting_date, doc.grand_total, doc.base_grand_total)
	doc.set("payment_schedule", rows)
	doc.due_date = rows[-1].due_date
	return doc


def _text(markup: str) -> str:
	"""The words of a rendered print format: without styles, scripts and tags, its spaces collapsed."""
	markup = re.sub(r"<(style|script)\b.*?</\1>", " ", markup, flags=re.DOTALL | re.IGNORECASE)
	return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def printout() -> str:
	doc = _invoice()
	return _text(frappe.get_print("Sales Invoice", INVOICE, print_format="Rechnung", doc=doc))


def payment_part() -> str | None:
	"""The payment means, the creditor identifier and the mandate references of the e-invoice of the invoice, in
	canonical XML; None without eu_einvoice."""
	if "eu_einvoice" not in frappe.get_installed_apps():
		return None
	from eu_einvoice.european_e_invoice.einvoice import get_einvoice

	doc = _invoice()
	doc.company_tax_id = frappe.get_cached_value("Company", COMPANY, "tax_id")
	doc.einvoice_profile = "EN 16931"
	root = ElementTree.fromstring(get_einvoice(doc))
	parts = [
		*root.iter(f"{RAM}CreditorReferenceID"),
		*root.iter(f"{RAM}SpecifiedTradeSettlementPaymentMeans"),
		*root.iter(f"{RAM}DirectDebitMandateID"),
	]
	return "\n".join(ElementTree.canonicalize(ElementTree.tostring(part)) for part in parts)


def mandates() -> list[dict]:
	return [
		{key: str(value) if value is not None else None for key, value in row.items()}
		for row in frappe.get_all(MANDATE, fields=list(FIELDS), order_by="name")
	]


def _versions() -> int:
	return frappe.db.count("Version", {"ref_doctype": MANDATE})


def before(directory: str) -> None:
	from briefbote.tests import print_documents

	frappe.set_user("Administrator")
	print_documents.run()
	_payment_terms()
	account = _bank_account()
	settings = frappe.get_doc("Business Document Settings", COMPANY)
	settings.direct_debit_mode_of_payment = DEBIT
	settings.creditor_identifier = CREDITOR_IDENTIFIER
	settings.append("base_rates", {"valid_from": HAND_RATE[0], "rate": HAND_RATE[1]})
	settings.base_rate_auto_update = 1
	settings.append(
		"dunning_levels", {"level": 1, "title": LEVEL_TITLE, "text": LEVEL_TEXT, "days_to_pay": LEVEL_DAYS}
	)
	settings.append(
		"dunning_levels",
		{"level": FINAL_LEVEL, "title": FINAL_TITLES["de"], "text": FINAL_TEXT, "days_to_pay": FINAL_DAYS},
	)
	settings.save()
	first = frappe.get_doc(
		{
			"doctype": MANDATE,
			"company": COMPANY,
			"customer": CUSTOMER,
			"mandate_reference": "MDT-2026-0101",
			"scheme": "SEPA Core Direct Debit",
			"date_of_signature": "2026-11-02",
			"bank_account": account,
		}
	).insert()
	frappe.get_doc(
		{
			"doctype": MANDATE,
			"company": COMPANY,
			"customer": CUSTOMER,
			"mandate_reference": "MDT-2026-0102",
			"scheme": "SEPA B2B Direct Debit",
			"date_of_signature": "2026-11-20",
			"bank_account": account,
			"disabled": 1,
		}
	).insert()
	first.reload()
	first.is_default = 1
	first.save()
	frappe.db.set_value("Sales Invoice", INVOICE, "sepa_mandate", first.name, update_modified=False)
	frappe.db.commit()
	found = {
		"mandates": mandates(),
		"versions": _versions(),
		"invoice_mandate": first.name,
		"printout": printout(),
		"payment_part": payment_part(),
	}
	if "We will collect the amount of" not in found["printout"] or "MDT-2026-0101" not in found["printout"]:
		raise SystemExit(
			f"Die Rechnung kündigt die Lastschrift nicht unter dem Mandat an: {found['printout']}"
		)
	Path(directory).mkdir(parents=True, exist_ok=True)
	(Path(directory) / FILE).write_text(json.dumps(found, indent=1, ensure_ascii=False), encoding="utf-8")
	sys.stdout.write(f"Vor dem Update: {len(found['mandates'])} Mandate, Ausdruck und E-Rechnung notiert.\n")


def _saved(directory: str) -> dict:
	return json.loads((Path(directory) / FILE).read_text(encoding="utf-8"))


def _kept_problems(saved: dict) -> list[str]:
	found = []
	if not frappe.db.exists("DocType", MANDATE):
		return ["Der DocType SEPA Mandate fehlt."]
	if mandates() != saved["mandates"]:
		found.append(f"Mandate: {mandates()} statt {saved['mandates']}")
	if _versions() != saved["versions"]:
		found.append(f"Versionen der Mandate: {_versions()} statt {saved['versions']}")
	if frappe.db.get_value("Sales Invoice", INVOICE, "sepa_mandate") != saved["invoice_mandate"]:
		found.append("Die Rechnung nennt ihr Mandat nicht mehr.")
	if frappe.db.get_value("DocType", MANDATE, "module") != "Forderungsbote":
		found.append(f"Modul des DocTypes: {frappe.db.get_value('DocType', MANDATE, 'module')}")
	if frappe.db.get_value("Custom Field", FIELD, "module") != "Forderungsbote":
		found.append(f"Modul des Feldes: {frappe.db.get_value('Custom Field', FIELD, 'module')}")
	return found


def _report(found: list[str], success: str) -> None:
	sys.stdout.write(("\n".join(found) or success) + "\n")
	if found:
		raise SystemExit("Das Update hat nicht gehalten, was es soll.")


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
	frappe.set_user("Administrator")
	saved = _saved(directory)
	regular_taxpayer(COMPANY)
	found = _kept_problems(saved)
	if not frappe.db.get_value("Mode of Payment", DEBIT, "sepa_direct_debit"):
		found.append("Die Zahlungsweise ist bei Forderungsbote nicht als Lastschrift markiert.")
	if frappe.db.get_value("Company", COMPANY, "sepa_creditor_identifier") != CREDITOR_IDENTIFIER:
		found.append("Das Unternehmen hat bei Forderungsbote nicht die Gläubiger-Identifikationsnummer.")
	text = printout()
	if text != saved["printout"]:
		found.append(f"Ausdruck vorher:\n{saved['printout']}\nAusdruck nachher:\n{text}")
	part = payment_part()
	if part != saved["payment_part"]:
		found.append(f"E-Rechnung vorher:\n{saved['payment_part']}\nE-Rechnung nachher:\n{part}")
	events = frappe.get_hooks("doc_events").get("Sales Invoice", {})
	for event in ("validate", "after_einvoice_generation"):
		registered = events.get(event) or []
		registered = [registered] if isinstance(registered, str) else registered
		if any(path.startswith("briefbote.") and "direct_debit" in path for path in registered):
			found.append(f"Briefbote meldet noch {event} der Ausgangsrechnung an.")
	series = frappe.get_attr("forderungsbote.api.GERMAN_BASE_RATE")
	rates = dict(frappe.get_attr("forderungsbote.api.reference_rates")(series))
	if float(rates.get(frappe.utils.getdate(HAND_RATE[0]), 0)) != HAND_RATE[1]:
		found.append(
			f"Der Basiszinssatz von Hand fehlt in der Reihe von Forderungsbote: {sorted(rates)[-3:]}"
		)
	if not frappe.db.get_value(SERIES, series, "automatic_retrieval"):
		found.append("Der automatische Abruf des Basiszinssatzes ist bei Forderungsbote nicht eingeschaltet.")
	kept_level = leftover_level()
	if not kept_level or kept_level.text != LEVEL_TEXT or int(kept_level.days_to_pay) != LEVEL_DAYS:
		found.append(f"Die Mahnstufe für die deutschen Stufen von Forderungsbote fehlt: {kept_level}")
	found += level_problems()
	found += mahnung_problems()
	codes = setup_check_codes()
	if codes & {"duplicate_hook", "idle_twin", "print_setting_not_carried_over"}:
		found.append(f"Die Prüfung von Forderungsbote meldet {sorted(codes)}.")
	messages = [row["message"] for row in frappe.get_attr("briefbote.briefbote.setup.check")(COMPANY)]
	if [message for message in messages if "Forderungsbote" in message or "SEPA" in message]:
		found.append(f"Die Prüfung von Briefbote meldet {messages}.")
	_report(
		found,
		"Nach dem Update: Mandate, Einstellungen, Ausdruck und E-Rechnung wie vorher, Basiszinssatz und Mahnstufe bei "
		"Forderungsbote, die Mahnung druckt Zinsen, Zeiträume, Pauschale und Frist, Prüfungen ohne Befund.",
	)


def setup_check_codes() -> set[str]:
	"""The codes of the findings of Forderungsbote's setup check, through its documented function."""
	return {row["code"] for row in frappe.get_attr("forderungsbote.api.setup_findings")()}


def level_problems() -> list[str]:
	"""The company loads the German levels of Forderungsbote as on the list of Dunning Types, and each carries what the
	earlier settings kept: the own title and text and the days to pay of the first level in every language, and the
	fourth level for businesses and consumers with the default title of a final level in each language and its own text
	and days. Read through Forderungsbote's documented function and ERPNext's letter texts."""
	account = _income_account()
	names = frappe.get_attr("forderungsbote.dunning_levels.load_german_presets")(COMPANY, account)
	described = [frappe.get_attr("forderungsbote.api.dunning_level")(name) for name in names]
	found = []
	for number, title, text, days in (
		(1, {"de": LEVEL_TITLE, "en": LEVEL_TITLE}, LEVEL_TEXT, LEVEL_DAYS),
		(FINAL_LEVEL, FINAL_TITLES, FINAL_TEXT, FINAL_DAYS),
	):
		levels = [level for level in described if int(level["dunning_level"]) == number]
		kinds = sorted(level["customer_kind"] for level in levels)
		if kinds != (["All"] if number == 1 else ["Business", "Consumer"]):
			found.append(f"Die Stufe {number} ist für {kinds} angelegt.")
		for level in levels:
			if int(level["payment_days"]) != days:
				found.append(f"{level['dunning_type']}: {level['payment_days']} Tage statt {days}.")
			texts = frappe.get_all(
				"Dunning Letter Text",
				filters={"parent": level["dunning_type"]},
				fields=["language", "letter_title", "body_text"],
			)
			for row in texts:
				if row.letter_title != title.get(row.language):
					found.append(f"{level['dunning_type']} ({row.language}): Titel {row.letter_title!r}.")
				if text.split("{deadline}")[0] not in (row.body_text or ""):
					found.append(f"{level['dunning_type']} ({row.language}): ohne den eigenen Text.")
			if {row.language for row in texts} != {"de", "en"}:
				found.append(f"{level['dunning_type']}: Texte in {sorted(row.language for row in texts)}.")
	return found


def _income_account() -> str:
	"""The account the charges of the levels are booked to, written as the proof writes its company's accounts."""
	name = f"{INCOME_ACCOUNT} - {frappe.db.get_value('Company', COMPANY, 'abbr')}"
	if not frappe.db.exists("Account", name):
		frappe.get_doc(
			{
				"doctype": "Account",
				"name": name,
				"account_name": INCOME_ACCOUNT,
				"company": COMPANY,
				"root_type": "Income",
				"report_type": "Profit and Loss",
				"account_type": "Income Account",
				"account_currency": "EUR",
				"is_group": 0,
			}
		).db_insert()
	return name


def kept(directory: str) -> None:
	frappe.set_user("Administrator")
	_report(_kept_problems(_saved(directory)), "Die Mandate und der Verweis der Rechnung sind geblieben.")


def leftover_level():
	"""The first level of the earlier settings, read from the table Frappe keeps after its DocType is gone, where
	Forderungsbote reads it when a company loads its German levels."""
	table = frappe.qb.DocType(LEVEL_TABLE)
	rows = (
		frappe.qb.from_(table)
		.select(table.level, table.text, table.days_to_pay)
		.where(table.parent == COMPANY)
		.where(table.level == 1)
		.run(as_dict=True)
	)
	return rows[0] if rows else None


def mahnung_problems() -> list[str]:
	"""A Dunning that Forderungsbote makes and computes on a booked invoice prints its charges, interest periods and
	deadline. The invoice is Briefbote's own, at fixed past dates (briefbote/tests/dunned_invoice.py); its levels are
	the German levels of Forderungsbote, loaded as on the list of Dunning Types; only functions of Forderungsbote's
	page Interfaces are called."""
	from frappe.translate import print_language

	from briefbote.briefbote import dunning
	from briefbote.tests import dunned_invoice

	invoice = dunned_invoice.make()
	api = "forderungsbote.api."
	levels = frappe.get_attr("forderungsbote.dunning_levels.load_german_presets")(
		dunned_invoice.COMPANY, dunned_invoice.income_account()
	)
	described = {name: frappe.get_attr(api + "dunning_level")(name) for name in levels}
	reminder = next(name for name, level in described.items() if level["dunning_level"] == 1)
	first = next(
		name
		for name, level in described.items()
		if level["dunning_level"] == 2 and level["customer_kind"] in ("Business", "All")
	)
	make = frappe.get_attr(api + "make_dunning")
	make(invoice, [], reminder, posting_date=date(2026, 7, 5), submit=True)
	name = make(invoice, [], first, posting_date=date(2026, 8, 14), submit=True)
	doc = frappe.get_doc("Dunning", name)
	frappe.db.commit()
	with print_language("de"):
		letter = dunning.briefbote_dunning(doc)
		text = _text(frappe.get_print("Dunning", name, print_format="Mahnung", doc=doc))
	money = {"fieldtype": "Currency", "options": "currency"}
	wanted = [
		frappe.utils.formatdate(doc.payment_deadline),
		frappe.format(doc.total_interest, money, doc),
		frappe.format(doc.dunning_fee, money, doc),
		frappe.format(doc.grand_total, money, doc),
	]
	for row in doc.interest_periods:
		wanted += [
			frappe.utils.formatdate(row.from_date),
			frappe.utils.formatdate(row.to_date),
			frappe.format(row.amount, money, doc),
		]
	found = []
	if letter["findings"] or not doc.interest_periods or not doc.payment_deadline or not doc.dunning_fee:
		found.append(f"Die Mahnung {name} fordert nicht, was sie trägt: {letter['findings']}")
	found += [
		f"Die Mahnung {name} druckt „{value}“ nicht: {text}"
		for value in (" ".join(value.split()) for value in wanted)
		if value not in text
	]
	return found
