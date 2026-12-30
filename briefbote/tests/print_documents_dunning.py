"""The dunning letters of the proof: open invoices, the levels of Forderungsbote and Dunnings of the invented company
Beispiel GmbH, written to a test site as Forderungsbote and ERPNext keep them once submitted.

	bench --site <site> execute briefbote.tests.print_documents_dunning.run

It runs after print_documents.run, whose company, customers and settings it uses, on a site with Forderungsbote. The
levels are Dunning Types with the fields of Forderungsbote and their Dunning Letter Texts; each Dunning carries what
Forderungsbote stores on it: its payment deadline, the letter text rendered with that deadline, and its interest by
period, computed with Forderungsbote's own function from the German base rate. The cases: a payment reminder; a first
dunning letter to a business with three invoices in default, the first across the change of the base rate on 1 July,
with interest and the flat sum; a first dunning letter to a consumer with interest only; a Dunning of a Dunning Type
that is no level, as ERPNext books it; a plain reminder of a Dunning Type that is no level, without interest and fee; a
second dunning letter over forty invoices whose charges were waived; an
English letter; Dunnings of the levels of Forderungsbote's German preset as it comes, loaded for the company, to a
business and a consumer in German and English; a payment reminder of a company without a bank account. A second run
changes nothing.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import frappe

from briefbote.tests.print_documents import ABBR, COMPANY, CUSTOMERS, SMALL_ABBR, SMALL_COMPANY, insert, money

TODAY = date(2026, 11, 25)
CENT = Decimal("0.01")
SERIES = "Basiszinssatz § 247 BGB"
INCOME_ACCOUNT = f"Mahnerträge - {ABBR}"
LONG_NUMBER = "BSP-AUSLAND-RE-2026-000123"
# An invoice number without a hyphen, longer than the usual column, which the column makes room for.
PLAIN_NUMBER = "RE2026AUSLAND0001234"
DEADLINE = "{deadline}"
# The deadline in a Dunning Letter Text, as Forderungsbote documents it for the letter text of a level.
TEMPLATE_DEADLINE = "{{ frappe.utils.formatdate(payment_deadline) }}"
# A blank line of the editor after the salutation and before the closing, as DIN 5008 sets them apart.
SALUTATION = {
	"de": "<p>Sehr geehrte Damen und Herren,</p><p><br></p>",
	"en": "<p>Dear Sir or Madam,</p><p><br></p>",
}
CLOSING = {"de": "<p>Mit freundlichen Grüßen</p>", "en": "<p>Kind regards</p>"}
TEXTS = {
	1: {
		"de": "<p>nach unseren Unterlagen sind die folgenden Rechnungen noch offen. Bitte überweisen Sie den offenen "
		"Betrag bis zum {deadline}. Haben Sie inzwischen bezahlt, betrachten Sie dieses Schreiben bitte als "
		"gegenstandslos.</p>",
		"en": "<p>according to our records, the invoices below are still open. Please transfer the amount due by "
		"{deadline}. If you have paid in the meantime, please disregard this letter.</p>",
	},
	2: {
		"de": "<p>trotz unserer Zahlungserinnerung sind die folgenden Rechnungen noch offen. Bitte überweisen Sie "
		"den offenen Betrag mit den angegebenen Zinsen und Kosten bis zum {deadline}.</p>",
		"en": "<p>despite our payment reminder, the invoices below are still open. Please transfer the total "
		"amount with the interest and charges stated by {deadline}.</p>",
	},
	3: {
		"de": "<p>die folgenden Rechnungen sind trotz unserer Mahnung weiterhin offen. Bitte überweisen Sie den "
		"offenen Betrag spätestens bis zum {deadline}.</p>",
		"en": "<p>despite our dunning letter, the invoices below are still open. Please transfer the amount due "
		"by {deadline} at the latest.</p>",
	},
}


@dataclass
class Level:
	"""A level of Forderungsbote: a Dunning Type with its level fields; number 0 is a Dunning Type of ERPNext alone."""

	title: str
	number: int
	kind: str = "All"
	spread: Decimal = Decimal(0)
	fee: Decimal = Decimal(0)
	rate: Decimal = Decimal(0)
	payment_days: int = 14
	company: str = COMPANY
	# The letter texts of which level a Dunning Type without level carries; none by default.
	words: int = 0
	# The printed title of its letter text per language, which Forderungsbote stores on the Dunning; none: the letter
	# prints the title of the Dunning Type.
	titles: dict = field(default_factory=dict)

	@property
	def name(self) -> str:
		return f"{self.title} - {ABBR if self.company == COMPANY else SMALL_ABBR}"


REMINDER_TITLES = {"de": "Zahlungserinnerung", "en": "Payment Reminder"}
FIRST_TITLES = {"de": "1. Mahnung", "en": "Reminder"}
# The levels are named apart from the titles they print, as Forderungsbote names a level with the abbreviation of its
# company, and apart from the titles of Forderungsbote's German preset, which the proof loads beside them.
LEVELS = {
	"reminder": Level("Stufe 1", 1, titles=REMINDER_TITLES),
	"first": Level("Stufe 2 Unternehmen", 2, "Business", Decimal(9), Decimal(40), titles=FIRST_TITLES),
	"first_consumer": Level("Stufe 2 Verbraucher", 2, "Consumer", Decimal(5), titles=FIRST_TITLES),
	"second": Level(
		"Stufe 3 Unternehmen",
		3,
		"Business",
		Decimal(9),
		Decimal(40),
		titles={"de": "2. Mahnung", "en": "Second Reminder"},
	),
	"erpnext": Level("Mahnung mit Zinssatz", 0, rate=Decimal(12)),
	# ERPNext keeps the title of a Dunning Type unique across companies.
	"small_reminder": Level("Freundliche Zahlungserinnerung", 1, company=SMALL_COMPANY),
	"plain": Level("Erinnerung", 0, words=1),
}


@dataclass
class Open:
	name: str
	customer: str
	issued: date
	due: date
	total: Decimal
	outstanding: Decimal
	language: str = "de"
	company: str = COMPANY


def invoices() -> list[Open]:
	found = [
		Open(
			"RE-2026-0201",
			"inland",
			date(2026, 5, 4),
			date(2026, 5, 18),
			Decimal("1190.00"),
			Decimal("1190.00"),
		),
		Open(
			"RE-2026-0202",
			"inland",
			date(2026, 9, 1),
			date(2026, 9, 15),
			Decimal("2380.00"),
			Decimal("1880.00"),
		),
		Open(
			"RE-2026-0203",
			"inland",
			date(2026, 10, 20),
			date(2026, 11, 3),
			Decimal("595.00"),
			Decimal("595.00"),
		),
		Open(
			"RE-2026-0204",
			"privat",
			date(2026, 8, 3),
			date(2026, 8, 17),
			Decimal("476.00"),
			Decimal("476.00"),
		),
		Open(
			"KB-2026-0201",
			"privat",
			date(2026, 9, 1),
			date(2026, 9, 15),
			Decimal("210.00"),
			Decimal("210.00"),
			company=SMALL_COMPANY,
		),
		Open(
			"RE-2026-0205",
			"usa",
			date(2026, 9, 1),
			date(2026, 10, 1),
			Decimal("1680.00"),
			Decimal("1680.00"),
			"en",
		),
		# An invoice whose number is longer than its column, as numbers with a prefix of the company, a series and the
		# year make it.
		Open(
			LONG_NUMBER, "inland", date(2026, 9, 1), date(2026, 9, 15), Decimal("1190.00"), Decimal("1190.00")
		),
		Open(
			PLAIN_NUMBER, "inland", date(2026, 9, 1), date(2026, 9, 15), Decimal("714.00"), Decimal("714.00")
		),
		# The invoices of the Dunnings of the German preset as it comes.
		Open(
			"RE-2026-0206",
			"inland",
			date(2026, 9, 1),
			date(2026, 9, 15),
			Decimal("1428.00"),
			Decimal("1428.00"),
		),
		Open(
			"RE-2026-0207",
			"privat",
			date(2026, 10, 20),
			date(2026, 11, 3),
			Decimal("238.00"),
			Decimal("238.00"),
		),
		Open(
			"RE-2026-0208",
			"usa",
			date(2026, 8, 3),
			date(2026, 9, 2),
			Decimal("2142.00"),
			Decimal("2142.00"),
			"en",
		),
		Open(
			"RE-2026-0209",
			"privat",
			date(2026, 9, 1),
			date(2026, 9, 15),
			Decimal("357.00"),
			Decimal("357.00"),
			"en",
		),
	]
	found += [
		Open(
			f"RE-2026-{300 + index:04d}",
			"inland",
			date(2026, 6, 1) + timedelta(days=2 * index),
			date(2026, 6, 15) + timedelta(days=2 * index),
			Decimal("119.00") * (index % 4 + 1),
			Decimal("119.00") * (index % 4 + 1),
		)
		for index in range(1, 41)
	]
	return found


@dataclass
class Notice:
	name: str
	customer: str
	day: date
	level: str
	rows: list[str]
	# The first day of default of each invoice that carries interest, by the rule of the level.
	defaults: dict[str, date] = field(default_factory=dict)
	fee: Decimal = Decimal(0)
	language: str = "de"
	company: str = COMPANY
	waived: bool = False
	# The level of Forderungsbote's German preset the Dunning is of, by number and kind of customer; none: of LEVELS.
	preset: tuple[int, str] | None = None


def notices() -> list[Notice]:
	return [
		Notice("MZ-2026-0001", "inland", date(2026, 11, 10), "reminder", ["RE-2026-0202", "RE-2026-0203"]),
		Notice("MZ-2026-0004", "privat", date(2026, 10, 1), "reminder", ["RE-2026-0204"]),
		Notice(
			"MZ-2026-0002",
			"inland",
			TODAY,
			"first",
			["RE-2026-0201", "RE-2026-0202", "RE-2026-0203"],
			# 30 days after due date and receipt (§ 286 Abs. 3 BGB) for the first two; the day after the deadline of
			# the payment reminder MZ-2026-0001 for the third.
			defaults={
				"RE-2026-0201": date(2026, 6, 18),
				"RE-2026-0202": date(2026, 10, 16),
				"RE-2026-0203": date(2026, 11, 25),
			},
			fee=Decimal(40),
		),
		Notice(
			"MZ-2026-0003",
			"privat",
			TODAY,
			"first_consumer",
			["RE-2026-0204"],
			defaults={"RE-2026-0204": date(2026, 10, 16)},
		),
		Notice("MZ-2026-0005", "inland", TODAY, "erpnext", ["RE-2026-0201"]),
		Notice(
			"MZ-2026-0006",
			"inland",
			TODAY,
			"second",
			[f"RE-2026-{300 + index:04d}" for index in range(1, 41)],
			waived=True,
		),
		Notice("MZ-2026-0007", "usa", TODAY, "first", ["RE-2026-0205"], language="en"),
		# A reminder of a Dunning Type that is no level, without interest and fee: it needs no rule and asks for payment.
		Notice("MZ-2026-0009", "inland", date(2026, 11, 10), "plain", ["RE-2026-0203"]),
		# Dunnings of the levels of Forderungsbote's German preset as it comes, with its titles and letter texts and
		# their salutation: to a business in German and English, to a consumer in German and English.
		Notice(
			"MZ-2026-0010",
			"inland",
			TODAY,
			"preset",
			["RE-2026-0206"],
			defaults={"RE-2026-0206": date(2026, 10, 16)},
			fee=Decimal(40),
			preset=(2, "Business"),
		),
		Notice("MZ-2026-0011", "privat", date(2026, 11, 10), "preset", ["RE-2026-0207"], preset=(1, "All")),
		Notice(
			"MZ-2026-0012",
			"usa",
			TODAY,
			"preset",
			["RE-2026-0208"],
			defaults={"RE-2026-0208": date(2026, 10, 3)},
			language="en",
			preset=(3, "Business"),
		),
		Notice(
			"MZ-2026-0013",
			"privat",
			TODAY,
			"preset",
			["RE-2026-0209"],
			defaults={"RE-2026-0209": date(2026, 10, 16)},
			language="en",
			preset=(2, "Consumer"),
		),
		# A reminder of an invoice whose number needs more room than its column.
		Notice("MZ-2026-0014", "inland", date(2026, 11, 10), "reminder", [LONG_NUMBER, "RE-2026-0203"]),
		# A number without a hyphen on its own, and among forty invoices at the break to the second page.
		Notice("MZ-2026-0016", "inland", date(2026, 11, 10), "reminder", [PLAIN_NUMBER]),
		Notice(
			"MZ-2026-0015",
			"inland",
			date(2026, 11, 10),
			"reminder",
			[
				*(f"RE-2026-{300 + index:04d}" for index in range(1, 16)),
				PLAIN_NUMBER,
				*(f"RE-2026-{300 + index:04d}" for index in range(16, 41)),
			],
		),
		# A company without a bank account: the letter cannot say where to pay.
		Notice("MZ-2026-0008", "privat", TODAY, "small_reminder", ["KB-2026-0201"], company=SMALL_COMPANY),
	]


def run() -> None:
	if "forderungsbote" not in frappe.get_installed_apps():
		raise SystemExit(
			"The dunning letters of the proof need Forderungsbote, which computes their charges."
		)
	for level in LEVELS.values():
		write_level(level)
	opened = {invoice.name: invoice for invoice in invoices()}
	for invoice in opened.values():
		write_invoice(invoice)
	preset = load_preset()
	for notice in sorted(notices(), key=lambda notice: notice.day):
		write_notice(notice, opened, preset_terms(notice, preset) if notice.preset else None)
	frappe.clear_cache()


def write_level(level: Level) -> None:
	if frappe.db.exists("Dunning Type", level.name):
		return
	fields = {"dunning_type": level.title, "company": level.company, "dunning_fee": level.fee}
	if level.number:
		fields |= {
			"dunning_level": level.number,
			"customer_kind": level.kind,
			"wait_days": 15 if level.number > 1 else 5,
			"payment_days": level.payment_days,
			"reference_interest_rate": SERIES if level.spread else None,
			"interest_spread": level.spread,
			"interest_start": "First Reminder or 30 Days After Due Date and Receipt",
			"flat_sum_basis": "Once per Invoice",
		}
	insert("Dunning Type", name=level.name, rate_of_interest=level.rate, **fields)
	if not (level.number or level.words):
		return
	for index, language in enumerate(("de", "en"), start=1):
		insert(
			"Dunning Letter Text",
			name=f"{level.name}-{language}",
			parent=level.name,
			parenttype="Dunning Type",
			parentfield="dunning_letter_text",
			idx=index,
			language=language,
			is_default_language=int(language == "de"),
			body_text=(SALUTATION[language] + TEXTS[level.number or level.words][language]).replace(
				DEADLINE, TEMPLATE_DEADLINE
			),
			closing_text=CLOSING[language],
			letter_title=level.titles.get(language),
		)


def load_preset() -> dict[tuple[int, str], str]:
	"""The levels of Forderungsbote's German preset for the company, loaded as on the list of Dunning Types, by number and
	kind of customer; the account its charges are booked to is written beside the levels of the proof."""
	insert(
		"Account",
		name=INCOME_ACCOUNT,
		account_name=INCOME_ACCOUNT.split(" - ")[0],
		company=COMPANY,
		root_type="Income",
		report_type="Profit and Loss",
		account_type="Income Account",
		account_currency="EUR",
		is_group=0,
	)
	api = "forderungsbote.api."
	names = frappe.get_attr("forderungsbote.dunning_levels.load_german_presets")(COMPANY, INCOME_ACCOUNT)
	found = {}
	for name in names:
		level = frappe.get_attr(api + "dunning_level")(name)
		found[(int(level["dunning_level"]), level["customer_kind"])] = name
	return found


def preset_terms(notice: Notice, preset: dict[tuple[int, str], str]) -> Terms:
	"""The terms of a Dunning of the preset: its letter text in the language of the Dunning, with the salutation and
	title it carries, nothing added, to be rendered as ERPNext renders it once the charges of the Dunning are known."""
	name = preset[notice.preset]
	level = frappe.get_attr("forderungsbote.api.dunning_level")(name)
	text = frappe.get_all(
		"Dunning Letter Text",
		filters={"parent": name, "language": notice.language},
		fields=["body_text", "closing_text", "letter_title"],
	)[0]
	context = {
		"payment_deadline": notice.day + timedelta(days=int(level["payment_days"])),
		"customer_name": CUSTOMERS[notice.customer].name,
		"customer_kind": "Consumer" if notice.customer == "privat" else "Business",
		"language": notice.language,
	}
	return Terms(
		name,
		int(level["dunning_level"]),
		context["customer_kind"],
		Decimal(str(level["interest_spread"] or 0)),
		Decimal(0),
		text.body_text,
		text.closing_text or "",
		text.letter_title,
		context,
	)


def write_invoice(invoice: Open) -> None:
	customer = CUSTOMERS[invoice.customer]
	insert(
		"Sales Invoice",
		name=invoice.name,
		company=invoice.company,
		customer=customer.name,
		customer_name=customer.name,
		customer_address=f"{customer.name}-Billing",
		posting_date=invoice.issued,
		due_date=invoice.due,
		currency="EUR",
		party_account_currency="EUR",
		conversion_rate=1,
		docstatus=1,
		language=invoice.language,
		total=invoice.total,
		net_total=invoice.total,
		grand_total=invoice.total,
		base_grand_total=invoice.total,
		rounded_total=invoice.total,
		base_rounded_total=invoice.total,
		disable_rounded_total=1,
		outstanding_amount=invoice.outstanding,
	)


def periods(outstanding: Decimal, first: date, last: date, spread: Decimal) -> list[dict]:
	"""The interest periods as Forderungsbote computes them, each amount rounded to the cent."""
	found = frappe.get_attr("forderungsbote.api.default_interest")(outstanding, first, last, SERIES, spread)
	return [
		{**period, "amount": period["amount"].quantize(CENT, ROUND_HALF_UP), "outstanding": outstanding}
		for period in found or ()
	]


def letter_text(level: Level, language: str, deadline: date) -> tuple[str, str]:
	"""The letter text and closing of the level as ERPNext renders them into the Dunning, with its deadline."""
	if not (level.number or level.words):
		return "", ""
	text = SALUTATION[language] + TEXTS[level.number or level.words][language]
	return text.replace(DEADLINE, deadline.strftime("%d.%m.%Y")), CLOSING[language]


@dataclass
class Terms:
	"""What a Dunning takes from its Dunning Type: the level, its rules and the letter text rendered for it."""

	dunning_type: str
	number: int
	kind: str
	spread: Decimal
	rate: Decimal
	body: str
	closing: str
	title: str | None
	# The values a letter text of a preset is rendered with, besides the charges of the Dunning; none: rendered already.
	context: dict | None = None


def terms_of(notice: Notice) -> Terms:
	level = LEVELS[notice.level]
	deadline = notice.day + timedelta(days=level.payment_days)
	body, closing = letter_text(level, notice.language, deadline)
	return Terms(
		level.name,
		level.number,
		level.kind,
		level.spread,
		level.rate,
		body,
		closing,
		level.titles.get(notice.language),
	)


def write_notice(notice: Notice, opened: dict[str, Open], terms: Terms | None = None) -> None:
	if frappe.db.exists("Dunning", notice.name):
		return
	terms = terms or terms_of(notice)
	customer = CUSTOMERS[notice.customer]
	payment_days = int(frappe.db.get_value("Dunning Type", terms.dunning_type, "payment_days") or 0)
	deadline = notice.day + timedelta(days=payment_days)
	outstanding, interest_total = Decimal(0), Decimal(0)
	found_periods = []
	series_title = frappe.get_attr("forderungsbote.api.reference_rate_title")(SERIES, notice.language)
	for index, name in enumerate(notice.rows, start=1):
		invoice = opened[name]
		accrued = Decimal(0)
		if terms.number and name in notice.defaults:
			rows = periods(invoice.outstanding, notice.defaults[name], notice.day, terms.spread)
			found_periods += [(name, row) for row in rows]
			accrued = sum((row["amount"] for row in rows), Decimal(0))
		elif not terms.number:
			accrued = money(invoice.outstanding * terms.rate / 100 / 365 * (notice.day - invoice.due).days)
		outstanding += invoice.outstanding
		interest_total += accrued
		insert(
			"Overdue Payment",
			name=f"{notice.name}-{index:03d}",
			parent=notice.name,
			parenttype="Dunning",
			parentfield="overdue_payments",
			idx=index,
			docstatus=1,
			sales_invoice=name,
			due_date=invoice.due,
			invoice_portion=100,
			payment_amount=invoice.total,
			outstanding=invoice.outstanding,
			paid_amount=invoice.total - invoice.outstanding,
			overdue_days=str((notice.day - invoice.due).days),
			dunning_level=max(terms.number, 1),
			interest=accrued,
		)
	for index, (name, row) in enumerate(found_periods, start=1):
		insert(
			"Dunning Interest Period",
			name=f"{notice.name}-zins-{index:03d}",
			parent=notice.name,
			parenttype="Dunning",
			parentfield="interest_periods",
			idx=index,
			docstatus=1,
			sales_invoice=name,
			from_date=row["from_date"],
			to_date=row["to_date"],
			days=row["days"],
			outstanding=row["outstanding"],
			series_title=series_title,
			reference_rate=row["reference_rate"],
			spread=row["spread"],
			rate=row["rate"],
			amount=row["amount"],
		)
	fee = Decimal(0) if notice.waived else notice.fee
	body, closing = terms.body, terms.closing
	if terms.context is not None:
		values = {**terms.context, "dunning_fee": fee, "total_interest": interest_total}
		body, closing = frappe.render_template(body, values), frappe.render_template(closing, values)
	insert(
		"Dunning",
		name=notice.name,
		company=notice.company,
		customer=customer.name,
		customer_name=customer.name,
		customer_address=f"{customer.name}-Billing",
		posting_date=notice.day,
		currency="EUR",
		conversion_rate=1,
		docstatus=1,
		status="Unresolved",
		language=notice.language,
		dunning_type=terms.dunning_type,
		rate_of_interest=terms.rate
		if not terms.number
		else (found_periods[-1][1]["rate"] if found_periods else 0),
		dunning_fee=fee,
		total_outstanding=outstanding,
		total_interest=interest_total,
		dunning_amount=interest_total + fee,
		base_dunning_amount=interest_total + fee,
		grand_total=outstanding + interest_total + fee,
		body_text=body,
		closing_text=closing,
		letter_title=terms.title,
		payment_deadline=deadline if terms.number else None,
		customer_kind=terms.kind if terms.number else None,
		interest_series=SERIES if found_periods else None,
		applied_spread=terms.spread if found_periods else 0,
		applied_flat_sum_basis="Once per Invoice" if terms.number else None,
		without_charges=int(notice.waived),
		waiver_reason="Kulanz nach Rücksprache" if notice.waived else None,
	)
