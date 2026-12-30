"""Hand the particulars of the company that the Einstellungen Geschäftspost kept to ERP-Germany, which keeps the legal
and tax identity of a company from now on (docs/schnittstellen.md of ERP-Germany, "Woher die Felder kommen").

It runs as the post_model_sync patch briefbote.patches.hand_particulars_to_erp_germany, the way ERP-Germany documents a
sister app's one-time move: ensure_identity_schema() first, then per company the Company document, its fields set and
its child rows appended only where they are still empty, saved with every check of ERP-Germany, one savepoint per
company. It runs again after every bench migrate (hooks.py, after_migrate), so that a site that installs ERP-Germany
later hands the values over with its next migrate; a second run changes nothing. Frappe keeps the columns of the
fields the settings no longer have, so the values stay readable, also of a company that was skipped.

Nothing is assumed: a register number goes over as register type and number only where it begins with a register type
of ERP-Germany, a register court into a list of courts only where exactly one entry matches, a Steuernummer only where
ERP-Germany's own check (erp_germany.tax_ids.validate) finds nothing blocking without the Bundesland, which the settings
never had. Management and Steuernummer need a first day of validity, which the settings never had either: they go over
as valid from the day of the company's first submitted Sales Invoice, the first document that printed them, else from
the day of the hand-over, and the report names that day so that it can be corrected. A company that does not validate
with the particulars is skipped. The notes name the company and the particular, never a value; each goes into the
output of the migration, and each note no earlier entry names into the Error Log.
"""

import frappe
from frappe.utils import formatdate, getdate, nowdate

from briefbote.briefbote import identity

SETTINGS = "Business Document Settings"
COMPANY = "Company"
LOG_TITLE = "Briefbote: particulars of the company handed to ERP-Germany"
SAVEPOINT = "briefbote_identity_handover"
OLD_FIELDS = (
	"registered_office",
	"register_court",
	"register_number",
	"tax_number",
	"managing_directors",
	"executive_board",
	"supervisory_board_chair",
)
# The values of the fields and child tables of ERP-Germany that the hand-over writes.
REGISTER_TYPES = ("HRA", "HRB", "GnR", "GsR", "PR", "VR")
MANAGING_DIRECTOR = "Managing Director"
BOARD_CHAIR = "Executive Board Chair"
BOARD_MEMBER = "Executive Board Member"
SUPERVISORY_CHAIR = "Supervisory Board Chair"
NATURAL_PERSON = "Natural Person"
TAX_NUMBER = "Tax Number"
ALL_TAXES = "All Taxes"
BLOCKING = "blocking"
CHAIR_MARKS = ("(vorsitz)", "(vorsitzender)", "(vorsitzende)", "(chair)")

DIFFERS = "{0}: the {1} of the Einstellungen Geschäftspost stays there, since the company already has another one in ERP-Germany. Check which one is right."
NOT_A_REGISTER = "{0}: the register number of the Einstellungen Geschäftspost begins with no register type of ERP-Germany ({1}); enter register type and number on the tab Legal and Tax of the company."
NO_COURT = "{0}: the register court of the Einstellungen Geschäftspost matches no entry of the list of register courts; choose it on the tab Legal and Tax of the company."
NOT_A_TAX_NUMBER = "{0}: ERP-Germany's check refuses the Steuernummer of the Einstellungen Geschäftspost ({1}); enter it with its Bundesland on the tab Legal and Tax of the company."
MOVED_FROM = "{0}: the {1} of the Einstellungen Geschäftspost went to ERP-Germany as valid from {2}, the day of the first submitted Sales Invoice or of the hand-over; correct the day on the tab Legal and Tax of the company where it began earlier or later."
NOT_SAVED = "{0}: the company does not validate with the particulars of the Einstellungen Geschäftspost ({1}), so none went over. Save the company on its tab Legal and Tax to see why."


def execute() -> None:
	"""The hand-over of every company whose settings still hold particulars, where ERP-Germany keeps the identity."""
	if identity.APP not in frappe.get_installed_apps():
		return
	try:
		frappe.get_attr(f"{identity.APP}.install.ensure_identity_schema")()
	except AttributeError, ImportError:
		return
	frappe.flags.briefbote_identity = None
	if not identity.installed() or not frappe.db.table_exists(SETTINGS):
		return
	present = [column for column in OLD_FIELDS if column in frappe.db.get_table_columns(SETTINGS)]
	if not present:
		return
	settings = frappe.qb.DocType(SETTINGS)
	rows = (
		frappe.qb.from_(settings)
		.select(settings.name, *(settings[column] for column in present))
		.run(as_dict=True)
	)
	notes = []
	for row in rows:
		if frappe.db.exists(COMPANY, row.name):
			notes += hand_over(row.name, row)
	report(notes)


def lines(text: str | None) -> list[str]:
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


def first_day(company: str):
	"""The day the particulars began to print: the first submitted Sales Invoice of the company, else today."""
	day = frappe.db.get_value(
		"Sales Invoice", {"company": company, "docstatus": 1}, "posting_date", order_by="posting_date asc"
	)
	return getdate(day) if day else getdate(nowdate())


def officers_of(old) -> list[tuple[str, str]]:
	"""The management the settings named, as name and function of ERP-Germany."""
	found = [(name, MANAGING_DIRECTOR) for name in lines(old.get("managing_directors"))]
	for line in lines(old.get("executive_board")):
		mark = next((mark for mark in CHAIR_MARKS if line.casefold().endswith(mark)), None)
		found.append((line[: -len(mark)].strip(), BOARD_CHAIR) if mark else (line, BOARD_MEMBER))
	if (old.get("supervisory_board_chair") or "").strip():
		found.append((old.supervisory_board_chair.strip(), SUPERVISORY_CHAIR))
	return found


def register(value: str | None) -> tuple[str, str] | None:
	"""Register type and number of a register number written as one text, where it begins with a register type."""
	parts = (value or "").split(None, 1)
	if len(parts) == 2 and parts[0].upper() in {kind.upper() for kind in REGISTER_TYPES}:
		kind = next(kind for kind in REGISTER_TYPES if kind.upper() == parts[0].upper())
		return kind, parts[1].strip()
	return None


def court(doc, value: str) -> str | None:
	"""The register court for the company's field: the text itself in a text field, else the one entry of the list
	that names the same court, with or without the word Amtsgericht."""
	field = doc.meta.get_field("register_court")
	if not field or field.fieldtype != "Select":
		return value

	def key(text: str) -> str:
		return " ".join(text.split()).casefold().removeprefix("amtsgericht").strip()

	found = [option for option in (field.options or "").split("\n") if option and key(option) == key(value)]
	return found[0] if len(found) == 1 else None


def tax_number_problems(value: str) -> list[str]:
	"""The codes of ERP-Germany's check that refuse a Steuernummer without its Bundesland."""
	findings = frappe.get_attr(f"{identity.APP}.tax_ids.validate")("tax_number", value, None)
	return [finding.code for finding in findings if finding.severity == BLOCKING]


def _same(first, second) -> bool:
	return " ".join(str(first or "").split()).casefold() == " ".join(str(second or "").split()).casefold()


def apply(doc, old) -> tuple[list[str], list[str]]:
	"""Set on the company what the settings hold and the company lacks; the particulars set and the notes on the rest."""
	company = doc.name
	moved, notes = [], []
	office = (old.get("registered_office") or "").strip()
	if office:
		if not doc.get("registered_office"):
			doc.registered_office = office
			moved.append("registered office")
		elif not _same(doc.registered_office, office):
			notes.append(DIFFERS.format(company, "registered office"))
	number = (old.get("register_number") or "").strip()
	if number:
		parsed = register(number)
		held = " ".join(part for part in (doc.get("register_type"), doc.get("register_number")) if part)
		if parsed is None:
			notes.append(NOT_A_REGISTER.format(company, ", ".join(REGISTER_TYPES)))
		elif not doc.get("register_number"):
			doc.register_type, doc.register_number = parsed
			moved.append("register number")
		elif not _same(held, number):
			notes.append(DIFFERS.format(company, "register number"))
	written = (old.get("register_court") or "").strip()
	if written:
		chosen = court(doc, written)
		if not doc.get("register_court"):
			if chosen is None:
				notes.append(NO_COURT.format(company))
			else:
				doc.register_court = chosen
				moved.append("register court")
		elif not (_same(doc.register_court, written) or _same(doc.register_court, chosen)):
			notes.append(DIFFERS.format(company, "register court"))
	day = first_day(company)
	named = officers_of(old)
	for label, roles in (
		("managing directors", (MANAGING_DIRECTOR,)),
		("executive board", (BOARD_CHAIR, BOARD_MEMBER)),
		("chair of the supervisory board", (SUPERVISORY_CHAIR,)),
	):
		wanted = [(name, role) for name, role in named if role in roles]
		if not wanted:
			continue
		held = [(row.officer_name, row.role) for row in doc.get("officers") or () if row.role in roles]
		if not held:
			for name, role in wanted:
				doc.append(
					"officers",
					{"officer_name": name, "officer_kind": NATURAL_PERSON, "role": role, "from_date": day},
				)
			moved.append(label)
			notes.append(MOVED_FROM.format(company, label, formatdate(day)))
		elif {(name.casefold(), role) for name, role in held} != {
			(name.casefold(), role) for name, role in wanted
		}:
			notes.append(DIFFERS.format(company, label))
	tax_number = (old.get("tax_number") or "").strip()
	if tax_number:
		held = [row for row in doc.get("tax_registrations") or () if row.kind == TAX_NUMBER]
		problems = tax_number_problems(tax_number)
		if held:
			if not any(_same(row.number, tax_number) or _same(row.elster_number, tax_number) for row in held):
				notes.append(DIFFERS.format(company, "Steuernummer"))
		elif problems:
			notes.append(NOT_A_TAX_NUMBER.format(company, ", ".join(problems)))
		else:
			doc.append(
				"tax_registrations",
				{"kind": TAX_NUMBER, "scope": ALL_TAXES, "number": tax_number, "valid_from": day},
			)
			moved.append("Steuernummer")
			notes.append(MOVED_FROM.format(company, "Steuernummer", formatdate(day)))
	return moved, notes


def hand_over(company: str, old) -> list[str]:
	"""Move what the settings of the company hold into its empty fields of ERP-Germany, in a savepoint of its own; the
	notes on the rest. A company that does not validate is skipped and named, without a value."""
	frappe.db.savepoint(SAVEPOINT)
	doc = frappe.get_doc(COMPANY, company)
	moved, notes = apply(doc, old)
	if not moved:
		return notes
	try:
		doc.save(ignore_permissions=True)
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.clear_last_message()
		kept = [
			note
			for note in notes
			if not note.startswith(f"{company}: the ") or "went to ERP-Germany" not in note
		]
		return [*kept, NOT_SAVED.format(company, ", ".join(moved))]
	return notes


def report(notes: list[str]) -> None:
	"""Each note in the output of the migration and, the notes no earlier entry names, together in the Error Log."""
	for note in notes:
		print(note)  # noqa: T201 - the output of bench migrate is where an operator reads it
	if not notes:
		return
	logged = "\n".join(frappe.get_all("Error Log", filters={"method": LOG_TITLE}, pluck="error"))
	fresh = [note for note in notes if note not in logged]
	if fresh:
		frappe.log_error(title=LOG_TITLE, message="\n\n".join(fresh))
