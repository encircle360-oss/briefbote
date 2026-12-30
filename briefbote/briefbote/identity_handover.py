"""Hand the particulars of the company that the Einstellungen Geschäftspost kept to ERP-Germany, which keeps the legal
and tax identity of a company from now on (docs/schnittstellen.md of ERP-Germany, "Woher die Felder kommen").

It runs after every bench migrate (hooks.py, after_migrate), so that a site that installs ERP-Germany later hands the
values over with its next migrate. ERP-Germany sets up its fields on the Company in its own after_migrate; this hand-over
asks it first to do so with its documented install.ensure_identity_schema(), which may be called any number of times.
Frappe keeps the columns of the fields the settings no longer have, so the values stay readable until they are moved.

A value goes to ERP-Germany only where its field is empty; a field that holds another value keeps it, and the
difference is named. Nothing is assumed: a register number goes over only as register type and number where it begins
with a register type of ERP-Germany, a register court into a list of courts only where exactly one entry matches.
Management and Steuernummer need a first day of validity, which the settings never had: they go over as valid from the
day of the company's first submitted Sales Invoice, the first document that printed them (else from today), and the
report names that day so that it can be corrected. ERP-Germany checks every value when the company is saved; a value
it refuses is named with its reason and the others go over. A second run changes nothing and names only what still
differs. Each note goes into the output of the migration, and each note no earlier entry names into the Error Log.
"""

import frappe
from frappe.utils import getdate, nowdate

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
CHAIR_MARKS = ("(vorsitz)", "(vorsitzender)", "(vorsitzende)", "(chair)")

DIFFERS = "{0}: the {1} {2} of the Einstellungen Geschäftspost stays there, since the company already has {3} in ERP-Germany. Check which one is right."
NOT_A_REGISTER = "{0}: the register number {1} of the Einstellungen Geschäftspost begins with no register type of ERP-Germany ({2}); enter register type and number on the tab Legal and Tax of the company."
NO_COURT = "{0}: the register court {1} of the Einstellungen Geschäftspost matches no entry of the list of register courts; choose it on the tab Legal and Tax of the company."
MOVED_FROM = "{0}: {1} of the Einstellungen Geschäftspost went to ERP-Germany as valid from {2}, the day of the first submitted Sales Invoice; correct the day on the tab Legal and Tax of the company where it began earlier or later."
REFUSED = "{0}: ERP-Germany refuses the {1} {2} of the Einstellungen Geschäftspost: {3}"
NOT_SAVED = "{0}: the company cannot be saved with the particulars of the Einstellungen Geschäftspost, so none went over: {1}"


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


def _same(first, second) -> bool:
	return " ".join(str(first or "").split()).casefold() == " ".join(str(second or "").split()).casefold()


def plan(company: str, old) -> tuple[list, list[str]]:
	"""What goes to the company, as changes to apply to its document, and the notes on what does not."""
	doc = frappe.get_doc(COMPANY, company)
	changes, notes = [], []
	office = (old.get("registered_office") or "").strip()
	if office:
		if not doc.get("registered_office"):
			changes.append(
				("registered office", office, lambda doc, value=office: doc.set("registered_office", value))
			)
		elif not _same(doc.registered_office, office):
			notes.append(DIFFERS.format(company, "registered office", office, doc.registered_office))
	number = (old.get("register_number") or "").strip()
	if number:
		parsed = register(number)
		held = " ".join(part for part in (doc.get("register_type"), doc.get("register_number")) if part)
		if parsed is None:
			notes.append(NOT_A_REGISTER.format(company, number, ", ".join(REGISTER_TYPES)))
		elif not doc.get("register_number"):
			changes.append(
				(
					"register number",
					number,
					lambda doc, value=parsed: doc.update(
						{"register_type": value[0], "register_number": value[1]}
					),
				)
			)
		elif not _same(held, number):
			notes.append(DIFFERS.format(company, "register number", number, held))
	written = (old.get("register_court") or "").strip()
	if written:
		chosen = court(doc, written)
		if not doc.get("register_court"):
			if chosen is None:
				notes.append(NO_COURT.format(company, written))
			else:
				changes.append(
					("register court", written, lambda doc, value=chosen: doc.set("register_court", value))
				)
		elif not (_same(doc.register_court, written) or _same(doc.register_court, chosen)):
			notes.append(DIFFERS.format(company, "register court", written, doc.register_court))
	day = first_day(company)
	named = officers_of(old)
	for roles in ((MANAGING_DIRECTOR,), (BOARD_CHAIR, BOARD_MEMBER), (SUPERVISORY_CHAIR,)):
		wanted = [(name, role) for name, role in named if role in roles]
		if not wanted:
			continue
		held = [(row.officer_name, row.role) for row in doc.get("officers") or () if row.role in roles]
		text = ", ".join(name for name, _role in wanted)
		if not held:
			changes.append(
				(
					"management",
					text,
					lambda doc, rows=wanted, day=day: [
						doc.append(
							"officers",
							{
								"officer_name": name,
								"officer_kind": NATURAL_PERSON,
								"role": role,
								"from_date": day,
							},
						)
						for name, role in rows
					],
				)
			)
			notes.append(MOVED_FROM.format(company, text, frappe.utils.formatdate(day)))
		elif {(name.casefold(), role) for name, role in held} != {
			(name.casefold(), role) for name, role in wanted
		}:
			notes.append(DIFFERS.format(company, "management", text, ", ".join(name for name, _role in held)))
	tax_number = (old.get("tax_number") or "").strip()
	if tax_number:
		held = [row for row in doc.get("tax_registrations") or () if row.kind == TAX_NUMBER]
		if not held:
			changes.append(
				(
					"Steuernummer",
					tax_number,
					lambda doc, value=tax_number, day=day: doc.append(
						"tax_registrations",
						{"kind": TAX_NUMBER, "scope": ALL_TAXES, "number": value, "valid_from": day},
					),
				)
			)
			notes.append(MOVED_FROM.format(company, tax_number, frappe.utils.formatdate(day)))
		elif not any(_same(row.number, tax_number) or _same(row.elster_number, tax_number) for row in held):
			notes.append(
				DIFFERS.format(company, "Steuernummer", tax_number, ", ".join(row.number for row in held))
			)
	return changes, notes


def _save(company: str, changes: list) -> None:
	doc = frappe.get_doc(COMPANY, company)
	for _label, _value, apply in changes:
		apply(doc)
	doc.save(ignore_permissions=True)


def hand_over(company: str, old) -> list[str]:
	"""Move what the settings of the company hold into its empty fields of ERP-Germany; the notes on the rest. A change
	ERP-Germany refuses when the company is saved is left out and named, the others go over."""
	changes, notes = plan(company, old)
	if not changes:
		return notes
	frappe.db.savepoint(SAVEPOINT)
	try:
		_save(company, changes)
		return notes
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.clear_last_message()
	kept = []
	for change in changes:
		frappe.db.savepoint(SAVEPOINT)
		try:
			_save(company, [*kept, change])
			kept.append(change)
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.clear_last_message()
			notes.append(REFUSED.format(company, change[0], change[1], error))
			notes = [note for note in notes if not note.startswith(f"{company}: {change[1]} ")]
	if not kept:
		notes.append(NOT_SAVED.format(company, ", ".join(change[0] for change in changes)))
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
