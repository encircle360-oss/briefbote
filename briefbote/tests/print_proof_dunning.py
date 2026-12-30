"""The proof of the print format Mahnung as PDF, for CI: the Dunnings of print_documents_dunning.py with both PDF
generators, on blank and on pre-printed paper, checked page by page with the checks of print_proof.py:

	bench --site <site> execute briefbote.tests.print_proof_dunning.run --kwargs "{'directory': '<directory>'}"

A Dunning has no positions; its table is that of the open invoices, which ends with their sum. A Dunning that claims
interest lists its periods after the sum, as Forderungsbote stored them.
"""

import dataclasses

from briefbote.tests.print_proof import ENGLISH_PARTICULARS, Case
from briefbote.tests.proof_runner import Layout, listing, run_cases

HEAD = "Rechnung Datum Fällig am Betrag Bezahlt Offen Tage"
HEAD_EN = "Invoice Date Due Date Amount Paid Open Days"
OPEN = "Offene Rechnungen"
NO_INVOICE = ("Rechnungsnummer", "Rechnungsdatum", "Leistungsdatum")
NO_CHARGES = ("Verzugszinsen", "Pauschale")
PERIODS = "Berechnung der Verzugszinsen"
DUNNING = {"doctype": "Dunning", "print_format": "Mahnung", "table_head": HEAD}

CASES = (
	Case(
		"MZ-2026-0001",
		(1, 1),
		OPEN,
		(
			"Zahlungserinnerung MZ-2026-0001",
			"RE-2026-0202",
			"RE-2026-0203",
			"Sehr geehrte Damen und Herren,",
			"bis zum 24.11.2026",
			"Zahlungsfrist 24.11.2026",
			"Mit freundlichen Grüßen",
			"Zahlungen, die bis zum 10.11.2026 eingegangen sind, sind berücksichtigt.",
			"DE04 1234 5678 0000 0000 41",
		),
		(*NO_INVOICE, *NO_CHARGES, PERIODS),
		papers=("eigenes-papier", "briefpapier"),
		kept=(OPEN,),
		**DUNNING,
	),
	Case(
		"MZ-2026-0002",
		(1, 3),
		"Gesamtbetrag",
		(
			"1. Mahnung MZ-2026-0002",
			"Zahlungsfrist 09.12.2026",
			"Verzugszinsen (§ 288 BGB) bis 25.11.2026",
			"Pauschale (§ 288 Abs. 5 BGB)",
			"1.880,00 €",
			"500,00 €",
			"191",
			PERIODS,
			"18.06.2026",
			"30.06.2026",
			"01.07.2026",
			"Basiszinssatz nach § 247 BGB zuzüglich 9 Prozentpunkte",
		),
		NO_INVOICE,
		papers=("eigenes-papier", "briefpapier"),
		kept=(OPEN, "Gesamtbetrag"),
		**DUNNING,
	),
	Case(
		"MZ-2026-0003",
		(1, 2),
		"Gesamtbetrag",
		(
			"1. Mahnung MZ-2026-0003",
			"Verzugszinsen (§ 288 BGB)",
			PERIODS,
			"16.10.2026",
			"zuzüglich 5 Prozentpunkte",
		),
		(*NO_INVOICE, "Pauschale"),
		kept=(OPEN, "Gesamtbetrag"),
		**DUNNING,
	),
	Case(
		"MZ-2026-0005",
		(1, 1),
		OPEN,
		("Mahnung mit Zinssatz MZ-2026-0005", "keine Stufe von Forderungsbote"),
		(
			*NO_INVOICE,
			"Verzugszinsen (§ 288 BGB) bis",
			"Pauschale (",
			"Bitte überweisen",
			"Bankverbindung",
			"Zahlungsfrist",
			PERIODS,
		),
		kept=(OPEN,),
		**DUNNING,
	),
	Case(
		"MZ-2026-0006",
		(2, 8),
		OPEN,
		("2. Mahnung MZ-2026-0006", "RE-2026-0340", "spätestens"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS),
		kept=(OPEN,),
		**DUNNING,
	),
	Case(
		"MZ-2026-0007",
		(1, 1),
		"Open invoices",
		(
			"Reminder MZ-2026-0007",
			"RE-2026-0205",
			"Dear Sir or Madam,",
			"Payment Deadline 09.12.2026",
			"Payments received by 25.11.2026 are taken into account.",
			"Kind regards",
		),
		("Default interest", "Lump sum"),
		language="en",
		particulars=ENGLISH_PARTICULARS,
		kept=("Open invoices",),
		doctype="Dunning",
		print_format="Mahnung",
		table_head=HEAD_EN,
	),
)


# A plain reminder of a Dunning Type that is no level: no charges, so it asks for payment without any finding.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0009",
		(1, 1),
		OPEN,
		("Erinnerung MZ-2026-0009", "bis zum 24.11.2026", "DE04 1234 5678 0000 0000 41"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS, "Zahlungsfrist", "fordert nichts"),
		kept=(OPEN,),
		**DUNNING,
	),
)

# Dunnings of the levels of Forderungsbote's German preset as it comes: its printed titles, its letter texts with
# their salutation and nothing added, the title of the base rate in the language of the letter.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0010",
		(1, 2),
		"Gesamtbetrag",
		(
			"Mahnung MZ-2026-0010",
			"Sehr geehrte Damen und Herren,",
			"trotz unserer Zahlungserinnerung",
			"mit den angegebenen Zinsen und Kosten bis zum 09.12.2026",
			"bis zum 09.12.2026",
			"Pauschale (§ 288 Abs. 5 BGB)",
			PERIODS,
			"Basiszinssatz nach § 247 BGB zuzüglich 9 Prozentpunkte",
			"Mit freundlichen Grüßen",
		),
		(*NO_INVOICE, "(BSP)", "1. Mahnung"),
		kept=(OPEN, "Gesamtbetrag"),
		**DUNNING,
	),
	Case(
		"MZ-2026-0011",
		(1, 1),
		OPEN,
		("Zahlungserinnerung MZ-2026-0011", "Guten Tag Erika Beispiel,", "bis zum 24.11.2026"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS, "(BSP)", "Sehr geehrte"),
		kept=(OPEN,),
		**DUNNING,
	),
	Case(
		"MZ-2026-0012",
		(1, 2),
		"Total Amount",
		(
			"Second Reminder MZ-2026-0012",
			"Dear Sir or Madam,",
			"with the interest stated by 09.12.2026",
			"base rate under section 247 of the German Civil Code plus 9 percentage points",
			"Kind regards",
		),
		("(BSP)", "Basiszinssatz"),
		language="en",
		particulars=ENGLISH_PARTICULARS,
		kept=("Open invoices", "Total Amount"),
		doctype="Dunning",
		print_format="Mahnung",
		table_head=HEAD_EN,
	),
	Case(
		"MZ-2026-0013",
		(1, 2),
		"Total Amount",
		(
			"Reminder MZ-2026-0013",
			"Dear Erika Beispiel,",
			"base rate under section 247 of the German Civil Code plus 5 percentage points",
		),
		("(BSP)", "Lump sum", "Dear Sir or Madam", "Basiszinssatz"),
		language="en",
		particulars=ENGLISH_PARTICULARS,
		kept=("Open invoices", "Total Amount"),
		doctype="Dunning",
		print_format="Mahnung",
		table_head=HEAD_EN,
	),
)

# An invoice number longer than its column wraps within it and never runs into the date.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0014",
		(1, 1),
		OPEN,
		("Zahlungserinnerung MZ-2026-0014", "RE-2026-0203", "01.09.2026"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS),
		kept=(OPEN,),
		**DUNNING,
	),
)

# An invoice number without a hyphen gets the room it needs, alone and at the break to the second page.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0016",
		(1, 1),
		OPEN,
		("Zahlungserinnerung MZ-2026-0016", "RE2026AUSLAND0001234"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS),
		kept=(OPEN,),
		**DUNNING,
	),
	Case(
		"MZ-2026-0015",
		(2, 3),
		OPEN,
		("Zahlungserinnerung MZ-2026-0015", "RE2026AUSLAND0001234", "RE-2026-0340"),
		(*NO_INVOICE, *NO_CHARGES, PERIODS),
		kept=(OPEN,),
		**DUNNING,
	),
)

# A company without a bank account: a finding instead of the demand.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0008",
		(1, 1),
		OPEN,
		("Freundliche Zahlungserinnerung MZ-2026-0008", "kein Bankkonto gewählt"),
		(*NO_INVOICE, *NO_CHARGES, "Bitte überweisen", "Bankverbindung"),
		particulars=(),
		kept=(OPEN,),
		**DUNNING,
	),
)

# Drafts and cancelled documents: the mark on every page and no demand.
CASES = (
	*CASES,
	Case(
		"MZ-2026-0002",
		(1, 2),
		"Gesamtbetrag",
		("1. Mahnung MZ-2026-0002",),
		(*NO_INVOICE, "Bitte überweisen", "Bankverbindung"),
		kept=(OPEN, "Gesamtbetrag"),
		variant="entwurf",
		docstatus=0,
		**DUNNING,
	),
	Case(
		"MZ-2026-0006",
		(2, 8),
		OPEN,
		("2. Mahnung MZ-2026-0006",),
		(*NO_INVOICE, "Bitte überweisen", "Bankverbindung"),
		kept=(OPEN,),
		variant="storniert",
		docstatus=2,
		**DUNNING,
	),
)


# The sum and the claims end where the column of the open amounts ends; the text keeps its distance from the table.
CHARGED = Layout(
	aligned=(
		("Offen", "Offene Rechnungen"),
		("Offen", "Verzugszinsen"),
		("Offen", "Gesamtbetrag"),
	),
	space_above=(HEAD, 4),
)
LAYOUTS = {
	"MZ-2026-0001": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0002": dataclasses.replace(CHARGED, aligned=(*CHARGED.aligned, ("Offen", "Pauschale"))),
	"MZ-2026-0003": CHARGED,
	"MZ-2026-0005": Layout(aligned=(("Offen", "Offene Rechnungen"),)),
	"MZ-2026-0006": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0007": Layout(aligned=(("Open", "Open invoices"),), space_above=(HEAD_EN, 4)),
	"MZ-2026-0008": Layout(aligned=(("Offen", "Offene Rechnungen"),)),
	"MZ-2026-0009": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0015": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0016": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0014": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0010": dataclasses.replace(CHARGED, aligned=(*CHARGED.aligned, ("Offen", "Pauschale"))),
	"MZ-2026-0011": Layout(aligned=(("Offen", "Offene Rechnungen"),), space_above=(HEAD, 4)),
	"MZ-2026-0012": Layout(
		aligned=(("Open", "Open invoices"), ("Open", "Default interest"), ("Open", "Total Amount")),
		space_above=(HEAD_EN, 4),
	),
	"MZ-2026-0013": Layout(
		aligned=(("Open", "Open invoices"), ("Open", "Default interest"), ("Open", "Total Amount")),
		space_above=(HEAD_EN, 4),
	),
}


def run(directory: str) -> None:
	run_cases(directory, CASES, "# Mahnungen als PDF", listing, LAYOUTS)
