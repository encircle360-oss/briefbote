"""Hand the particulars of the company that the Einstellungen Geschäftspost kept to ERP-Germany, which keeps the legal
and tax identity of a company from now on (docs/schnittstellen.md of ERP-Germany, "Woher die Felder kommen").

It runs as the post_model_sync patch briefbote.patches.hand_particulars_to_erp_germany, the way ERP-Germany documents a
sister app's one-time move: ensure_identity_schema() first, then per company the Company document, its fields set and
its child rows appended only where the table is still empty, saved with every check of ERP-Germany, one savepoint per
company; each row written with a derived first day carries ERP-Germany's mark first_day_derived, where describe() offers
it, so that a person confirms it. While Steuerbote is installed and has not moved its own, richer data yet (its patch
steuerbote.patches.move_the_identity_to_erp_germany), the patch steps aside. The same hand-over runs after every bench
migrate (hooks.py, after_migrate), so that a site that installs ERP-Germany later, or whose Steuerbote moved first, is
served by its next migrate.

Each particular of each company is handed over once: a default value of Frappe (tabDefaultValue, key
briefbote_identity_handover::<company>::<particular>) records that it went over, was already there or differed, so that a
later migrate leaves it alone, also once a person deleted or changed it in ERP-Germany. Frappe keeps the columns of the
fields the settings no longer have, so the old values stay readable; the check of the settings shows a Steuernummer that
stayed behind.

Nothing is assumed: a register number goes over as register type and number only where it begins with a register type
of ERP-Germany, a register court into a list of courts only where exactly one entry matches, a Steuernummer only where
ERP-Germany's own check (erp_germany.tax_ids.validate) finds nothing blocking without the Bundesland, which the settings
never had. Management and Steuernummer need a first day of validity, which the settings never had either: the Company's
date of establishment (date of incorporation as fallback), else 1 January of the year of the earliest dated document of
the company that Briefbote prints, else 1 January of the year the Company record was created, never the day of the
migration. The report names that derived day. A company that does not validate with the particulars is skipped and tried again by the next
migrate. The notes name the company and the particular, never a value; each goes into the output of the migration, and
each note no earlier entry names into the Error Log.
"""

from datetime import date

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
MOVED_FROM = "{0}: the {1} of the Einstellungen Geschäftspost went to ERP-Germany as valid from {2}, derived from {3}; confirm or correct the day on the tab Legal and Tax of the company."
NO_FIRST_DAY = "{0}: the {1} of the Einstellungen Geschäftspost did not go over, since neither a date of establishment of the company nor any of its documents gives its first day; enter it with its first day on the tab Legal and Tax of the company."
NO_REGIME = "{0}: ERP-Germany knows no tax regime of the company for today, so every invoice, quotation, order confirmation, proforma invoice and delivery note with prices carries the finding that the small-business status is unknown. Record the tax regime on the tab Legal and Tax of the company; one row without an end is enough."
ESTABLISHED = "the date of establishment of the company"
EARLIEST = "1 January of the year of its earliest document"
CREATED = "1 January of the year the company was created"
MARKER = "briefbote_identity_handover::{0}::{1}"
MARKER_PARENT = "briefbote_identity_handover"
STEUERBOTE = "steuerbote"
STEUERBOTE_PATCH = "steuerbote.patches.move_the_identity_to_erp_germany"
# The documents Briefbote prints for a company, with the field of their day.
DATED_DOCUMENTS = (
	("Quotation", "transaction_date"),
	("Sales Order", "transaction_date"),
	("Delivery Note", "posting_date"),
	("Sales Invoice", "posting_date"),
	("Purchase Order", "transaction_date"),
	("Dunning", "posting_date"),
	("Payment Entry", "posting_date"),
	("Business Letter", "date"),
)
NOT_SAVED = "{0}: ERP-Germany refuses the {1} of the Einstellungen Geschäftspost; the Error Log names why, the check of the settings shows the value. Enter it on the tab Legal and Tax of the company."
REFUSED_TITLE = "Briefbote: particular refused by ERP-Germany"
REFUSED_LOG = "{0}: ERP-Germany refuses the {1} of the Einstellungen Geschäftspost: {2}"


def steuerbote_first() -> bool:
	"""Whether Steuerbote is installed and has not yet moved its identity, which is richer than the settings'."""
	return STEUERBOTE in frappe.get_installed_apps() and not frappe.db.exists(
		"Patch Log", {"patch": STEUERBOTE_PATCH}
	)


def execute(step_aside: bool = False) -> None:
	"""The hand-over of every company whose settings still hold particulars, where ERP-Germany keeps the identity;
	with step_aside, as the patch, nothing while Steuerbote has yet to move its own."""
	if identity.APP not in frappe.get_installed_apps() or (step_aside and steuerbote_first()):
		return
	try:
		frappe.get_attr(f"{identity.APP}.install.ensure_identity_schema")()
	except AttributeError, ImportError:
		return
	frappe.flags.briefbote_identity = None
	if not identity.installed():
		return
	notes = []
	for row in old_settings():
		if frappe.db.exists(COMPANY, row.name):
			notes += hand_over(row.name, row)
	today = getdate(nowdate())
	for company in frappe.get_all(COMPANY, pluck="name", order_by="name"):
		notes += regime_notes(company, today)
	report(notes)


def old_settings() -> list:
	"""The particulars the earlier settings hold, by company, from the columns Frappe keeps; none without them."""
	if not frappe.db.table_exists(SETTINGS):
		return []
	present = [column for column in OLD_FIELDS if column in frappe.db.get_table_columns(SETTINGS)]
	if not present:
		return []
	settings = frappe.qb.DocType(SETTINGS)
	return (
		frappe.qb.from_(settings)
		.select(settings.name, *(settings[column] for column in present))
		.run(as_dict=True)
	)


def regime_notes(company: str, day) -> list[str]:
	"""The note that ERP-Germany knows no tax regime of the company for the day, as every invoice will say."""
	return [NO_REGIME.format(company)] if identity.small_business(company, day) is None else []


def handed_over(company: str, particular: str) -> bool:
	"""Whether the particular went over, was there, differed or was refused, as recorded, read from the table."""
	return bool(
		frappe.db.get_value(
			"DefaultValue",
			{"parent": MARKER_PARENT, "defkey": MARKER.format(company, particular)},
			"defvalue",
		)
	)


def mark(company: str, particulars) -> None:
	"""Record the particulars as handed over, under a parent of their own: Frappe sends the defaults of __default and of
	the user to every desk session, these it sends to nobody."""
	for particular in particulars:
		frappe.db.set_default(MARKER.format(company, particular), "1", parent=MARKER_PARENT)


def forget() -> None:
	"""Delete every record of the hand-over, when Briefbote is removed."""
	frappe.db.delete("DefaultValue", {"parent": MARKER_PARENT})


def lines(text: str | None) -> list[str]:
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


def first_day(company: str) -> tuple[date | None, str]:
	"""The first day of a particular of the company that the settings held without one, and where it comes from: the
	date of establishment of the company (of incorporation as fallback), else 1 January of the year of its earliest
	dated document Briefbote prints, else 1 January of the year the company itself was created, never the day of the
	migration."""
	established = frappe.db.get_value(
		COMPANY, company, ["date_of_establishment", "date_of_incorporation"], as_dict=True
	)
	if established and (established.date_of_establishment or established.date_of_incorporation):
		return getdate(established.date_of_establishment or established.date_of_incorporation), ESTABLISHED
	days = []
	for doctype, field in DATED_DOCUMENTS:
		if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).has_field("company"):
			continue
		day = frappe.db.get_value(
			doctype, {"company": company, field: ("is", "set")}, field, order_by=f"{field} asc"
		)
		if day:
			days.append(getdate(day))
	if not days:
		created = frappe.db.get_value(COMPANY, company, "creation")
		return (date(getdate(created).year, 1, 1), CREATED) if created else (None, "")
	return date(min(days).year, 1, 1), EARLIEST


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


def apply(doc, old, only: set | None = None) -> tuple[list[str], list[str], list[str]]:
	"""Set on the company what the settings hold and the company lacks, for each particular not yet handed over; the
	particulars set, the particulars settled without a change (already there, differing, not to be moved) and the
	notes."""
	company = doc.name
	moved, settled, notes = [], [], []

	def due(particular: str) -> bool:
		return (
			(only is None or particular in only)
			and bool((old.get(particular) or "").strip())
			and not handed_over(company, particular)
		)

	if due("registered_office"):
		office = old.registered_office.strip()
		if not doc.get("registered_office"):
			doc.registered_office = office
			moved.append("registered_office")
		else:
			if not _same(doc.registered_office, office):
				notes.append(DIFFERS.format(company, "registered office"))
			settled.append("registered_office")
	if due("register_number"):
		number = old.register_number.strip()
		parsed = register(number)
		held = " ".join(part for part in (doc.get("register_type"), doc.get("register_number")) if part)
		if doc.get("register_number"):
			if not _same(held, number):
				notes.append(DIFFERS.format(company, "register number"))
			settled.append("register_number")
		elif parsed is None:
			notes.append(NOT_A_REGISTER.format(company, ", ".join(REGISTER_TYPES)))
			settled.append("register_number")
		else:
			doc.register_type, doc.register_number = parsed
			moved.append("register_number")
	if due("register_court"):
		written = old.register_court.strip()
		chosen = court(doc, written)
		if doc.get("register_court"):
			if not (_same(doc.register_court, written) or _same(doc.register_court, chosen)):
				notes.append(DIFFERS.format(company, "register court"))
			settled.append("register_court")
		elif chosen is None:
			notes.append(NO_COURT.format(company))
			settled.append("register_court")
		else:
			doc.register_court = chosen
			moved.append("register_court")
	day, source = first_day(company)
	named = officers_of(old)
	officers_empty = not doc.get("officers")
	derived = {identity.DERIVED: 1} if identity.marks_derived_days("officers") else {}
	for particular, label, roles in (
		("managing_directors", "managing directors", (MANAGING_DIRECTOR,)),
		("executive_board", "executive board", (BOARD_CHAIR, BOARD_MEMBER)),
		("supervisory_board_chair", "chair of the supervisory board", (SUPERVISORY_CHAIR,)),
	):
		if not due(particular):
			continue
		wanted = [(name, role) for name, role in named if role in roles]
		held = [(row.officer_name, row.role) for row in doc.get("officers") or () if row.role in roles]
		if held or not officers_empty:
			if {(name.casefold(), role) for name, role in held} != {
				(name.casefold(), role) for name, role in wanted
			}:
				notes.append(DIFFERS.format(company, label))
			settled.append(particular)
		elif day is None:
			notes.append(NO_FIRST_DAY.format(company, label))
		else:
			for name, role in wanted:
				doc.append(
					"officers",
					{
						"officer_name": name,
						"officer_kind": NATURAL_PERSON,
						"role": role,
						"from_date": day,
						**derived,
					},
				)
			moved.append(particular)
			notes.append(MOVED_FROM.format(company, label, formatdate(day), source))
	if due("tax_number"):
		tax_number = old.tax_number.strip()
		held = [row for row in doc.get("tax_registrations") or () if row.kind == TAX_NUMBER]
		problems = tax_number_problems(tax_number)
		if held or doc.get("tax_registrations"):
			if not any(_same(row.number, tax_number) or _same(row.elster_number, tax_number) for row in held):
				notes.append(DIFFERS.format(company, "Steuernummer"))
			settled.append("tax_number")
		elif problems:
			notes.append(NOT_A_TAX_NUMBER.format(company, ", ".join(problems)))
			settled.append("tax_number")
		elif day is None:
			notes.append(NO_FIRST_DAY.format(company, "Steuernummer"))
		else:
			doc.append(
				"tax_registrations",
				{
					"kind": TAX_NUMBER,
					"scope": ALL_TAXES,
					"number": tax_number,
					"valid_from": day,
					**({identity.DERIVED: 1} if identity.marks_derived_days("tax_registrations") else {}),
				},
			)
			moved.append("tax_number")
			notes.append(MOVED_FROM.format(company, "Steuernummer", formatdate(day), source))
	return moved, settled, notes


def hand_over(company: str, old) -> list[str]:
	"""Move what the settings of the company hold into its empty fields of ERP-Germany, in a savepoint of its own, and
	record each particular handed over or settled; the notes on the rest. Where the company does not validate with all
	of them, each goes on its own, so that one ERP-Germany refuses does not keep the others back; a refused one is
	recorded too, named without a value, its reason in the Error Log, and shown with its value in the check of the
	settings until a person enters it."""
	frappe.db.savepoint(SAVEPOINT)
	doc = frappe.get_doc(COMPANY, company)
	moved, settled, notes = apply(doc, old)
	if not moved:
		mark(company, settled)
		return notes
	try:
		doc.save(ignore_permissions=True)
		mark(company, [*moved, *settled])
		return notes
	except frappe.ValidationError:
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.clear_last_message()
	mark(company, settled)
	kept = [note for note in notes if "went to ERP-Germany" not in note]
	for particular in moved:
		frappe.db.savepoint(SAVEPOINT)
		single = frappe.get_doc(COMPANY, company)
		_moved, _settled, single_notes = apply(single, old, {particular})
		try:
			single.save(ignore_permissions=True)
			kept += single_notes
		except frappe.ValidationError as error:
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.clear_last_message()
			label = particular.replace("_", " ")
			kept.append(NOT_SAVED.format(company, label))
			frappe.log_error(title=REFUSED_TITLE, message=REFUSED_LOG.format(company, label, error))
		mark(company, [particular])
	return kept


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
