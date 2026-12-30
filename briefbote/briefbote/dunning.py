"""What the print format Mahnung reads of a Dunning beyond the frame of the letter: the title of its Dunning Type, the
payment deadline, the letter text and closing Forderungsbote renders into it with their salutation, the printed title in
the language of the letter, the open invoices with their dates and
amounts, the interest and the fee it carries and the periods of its interest. Forderungsbote computes and stores all
of it on the Dunning (briefbote/dunning/letter.py); nothing is computed here, and a finding stands instead of a claim
where the letter cannot claim.

Briefbote also answers Forderungsbote whether an invoice pointed a consumer to default 30 days after due date and
receipt (§ 286 Abs. 3 Satz 1 BGB), through the hook forderungsbote_consumer_default_notice (hooks.py).
"""

import frappe
from frappe.translate import get_user_lang
from frappe.utils import cint, flt, formatdate, getdate

from briefbote.briefbote import receivables
from briefbote.briefbote.printing import (
	CONSUMER_NOTICE_FIELD,
	company_particulars,
	document_status,
	invoice_kind,
	settings,
	t,
	tells_consumer_default,
)
from briefbote.correspondence import body
from briefbote.dunning import letter
from briefbote.layout import letter as letters
from briefbote.layout import status

# The title of the findings, which stand instead of a claim (findings.html).
FINDINGS_TITLE = "This letter claims nothing until the following is resolved:"
# The title of a Dunning without a Dunning Type.
UNTITLED = "Reminder"
CURRENCY = {"fieldtype": "Currency", "options": "currency"}
NOTICE_FIELD = CONSUMER_NOTICE_FIELD
PERCENT = {"fieldtype": "Float", "precision": 2}


def _date(value) -> str:
	return formatdate(value) if value else ""


def _money(doc, value) -> str:
	return frappe.format(value, CURRENCY, doc)


def _number(value) -> str:
	"""A number in the format of the document's language, without the zeros after its last digit."""
	text = frappe.format(flt(value), PERCENT)
	return text.rstrip("0").rstrip(",.") if any(mark in text for mark in ",.") else text


def _rate(value) -> str:
	return f"{frappe.format(flt(value), PERCENT)} %"


def _text(markup: str | None) -> str:
	"""The letter text as the owning app rendered it, in the typography of the letter; it prints no image."""
	found = body.render(markup, lambda source: None)
	return "" if found.empty else found.html


def _bank(config) -> str:
	if not config.bank_accounts:
		return ""
	bank = company_particulars(config.company, config).banks[0]
	parts = [
		bank.name,
		f"IBAN {letters.iban(bank.iban)}" if bank.iban else "",
		f"BIC {bank.bic}" if bank.bic else "",
	]
	return t("Bank details: {0}").format(" · ".join(part for part in parts if part))


def _is_level(dunning_type: str | None) -> bool:
	"""Whether the Dunning Type is a level of Forderungsbote: it has a level number."""
	return bool(
		dunning_type
		and receivables.installed()
		and cint(frappe.db.get_value("Dunning Type", dunning_type, "dunning_level"))
	)


def _periods(doc) -> list[dict]:
	"""The interest periods of the Dunning as the letter lists them; a row that carries forward the unpaid charges
	of an earlier Dunning names it instead of its days."""
	rows = []
	for row in doc.get("interest_periods") or ():
		carried = row.get("carried_from")
		rows.append(
			{
				"invoice": row.sales_invoice,
				"carried": t("Unpaid interest and fee of {0} of {1}").format(
					carried, _date(frappe.db.get_value("Dunning", carried, "posting_date"))
				)
				if carried
				else "",
				"from": _date(row.from_date),
				"to": _date(row.to_date),
				"days": str(cint(row.days)),
				"outstanding": _money(doc, row.outstanding),
				"rate": _rate(row.rate),
				"amount": _money(doc, row.amount),
			}
		)
	return rows


def _series_title(doc) -> str:
	"""The printed title of the reference rate in the language of the Dunning: as Forderungsbote stored it with the
	interest periods, else as it gives it now, else the name of the series."""
	stored = next(
		(row.series_title for row in doc.get("interest_periods") or () if row.get("series_title")), ""
	)
	return stored or receivables.reference_rate_title(doc.interest_series, doc.get("language"))


def _basis(doc) -> str:
	"""The basis of the rates of the periods: the reference rate and the spread above it."""
	if not doc.get("interest_series"):
		return ""
	return t("Rate per year: {0} plus {1} percentage points, for each day of the period.").format(
		_series_title(doc), _number(doc.get("applied_spread"))
	)


def _type_title(dunning_type: str | None) -> str:
	"""The title of the Dunning Type, never its name, which carries the abbreviation of the company."""
	if not dunning_type:
		return ""
	return frappe.db.get_value("Dunning Type", dunning_type, "dunning_type") or ""


def letter_title(doc) -> str:
	"""The title the letter prints: the printed title Forderungsbote stores on the Dunning in its language, else the
	title of its Dunning Type."""
	return (doc.get("letter_title") or "").strip() or _type_title(doc.get("dunning_type")) or t(UNTITLED)


def explicit_language() -> bool:
	"""Whether the print was asked for in a language of its own: the language of the print view or of a call to print
	(_lang, language), or a print language a caller set around it that is not the user's."""
	form = frappe.local.form_dict or {}
	if form.get("_lang") or form.get("language"):
		return True
	return frappe.local.lang != get_user_lang()


def briefbote_dunning_language(doc) -> str:
	"""The language the letter prints in, set for the rest of the print: the one asked for explicitly, else the language
	of the Dunning, in which Forderungsbote renders its title, text, series title and closing, so that labels and text
	never mix."""
	if not explicit_language() and doc.get("language"):
		frappe.local.lang = doc.language
	return frappe.local.lang


def briefbote_dunning(doc) -> dict:
	"""What the print format Mahnung prints of a Dunning besides the frame of the letter."""
	config = settings(doc.company)
	posted = getdate(doc.posting_date)
	level = _is_level(doc.get("dunning_type"))
	found = letter.findings(
		letter.Facts(
			receivables=receivables.installed(),
			dunning_type=_type_title(doc.get("dunning_type")),
			level=level,
			bank=bool(config.bank_accounts),
			text=bool(_text(doc.get("body_text"))),
			interest_problem=(doc.get("interest_problem") or "").strip(),
			charges=bool(flt(doc.total_interest) or flt(doc.dunning_fee)),
		)
	)
	invoices = {
		row.name: row
		for row in frappe.get_all(
			"Sales Invoice",
			filters={"name": ("in", [row.sales_invoice for row in doc.overdue_payments])},
			fields=["name", "posting_date"],
		)
	}
	rows = []
	for row in doc.overdue_payments:
		issued = (
			getdate(invoices[row.sales_invoice].posting_date) if row.sales_invoice in invoices else posted
		)
		amount = flt(row.payment_amount)
		rows.append(
			{
				"invoice": row.sales_invoice,
				"date": _date(issued),
				"due": _date(row.due_date),
				"amount": _money(doc, amount),
				"paid": _money(doc, amount - flt(row.outstanding)),
				"open": _money(doc, row.outstanding),
				"days": str(max((posted - getdate(row.due_date)).days, 0)),
			}
		)
	claims = not found
	totals = [(t("Open invoices"), _money(doc, doc.total_outstanding), "sum")]
	if claims and flt(doc.total_interest):
		totals.append(
			(
				t("Default interest (Section 288 BGB) up to {0}").format(_date(posted)),
				_money(doc, doc.total_interest),
				"",
			)
		)
	if claims and flt(doc.dunning_fee):
		totals.append((t("Lump sum (Section 288(5) BGB)"), _money(doc, doc.dunning_fee), ""))
	if len(totals) > 1:
		totals.append((t("Total Amount"), _money(doc, doc.grand_total), "total"))
	asks = status.asks_for_payment(document_status(doc)) and claims
	title = letter_title(doc)
	deadline = doc.get("payment_deadline") if level else None
	return {
		"title": title,
		"subject": f"{title} {doc.name}",
		"info": [
			(label, value)
			for label, value in (
				(t("Number"), doc.name),
				(t("Date"), _date(posted)),
				(t("Customer No."), doc.customer if doc.customer != doc.customer_name else ""),
				(t("Payment Deadline"), _date(deadline)),
			)
			if value
		],
		"findings": [t(text).format(*values) for text, values in found],
		"findings_title": t(FINDINGS_TITLE),
		"rows": rows,
		"totals": totals,
		"periods": _periods(doc) if claims and len(totals) > 1 else [],
		"basis": _basis(doc) if claims else "",
		"text": _text(doc.get("body_text")) if asks else "",
		"closing_text": _text(doc.get("closing_text")) if asks else "",
		"bank": _bank(config) if asks else "",
		"closing": t("Payments received by {0} are taken into account.").format(_date(posted)),
	}


def printed_by_rechnung() -> bool:
	"""Whether the invoices are printed with the print format Rechnung: where it is the default print format of the
	Sales Invoice."""
	return frappe.get_meta("Sales Invoice").default_print_format == "Rechnung"


def tells_on_paper(doc) -> bool:
	"""Whether the printout of the invoice carries the notice of § 286 Abs. 3 BGB: printed with Rechnung, the default
	print format of the Sales Invoice, by the rule that format prints the notice by (tells_consumer_default)."""
	return printed_by_rechnung() and tells_consumer_default(doc, invoice_kind(doc))


def store_consumer_notice(doc, method: str | None = None) -> None:
	"""On submitting a Sales Invoice: store whether its printout carries the notice, so that the answer to
	Forderungsbote stays what the invoice told, whatever changes later."""
	doc.set(NOTICE_FIELD, int(tells_on_paper(doc)))


def consumer_default_notice(sales_invoice: str) -> bool:
	"""Whether the invoice pointed its consumer to default 30 days after due date and receipt, as stored when it was
	submitted (store_consumer_notice); an invoice without a stored answer told nothing. Forderungsbote asks this through
	its hook forderungsbote_consumer_default_notice."""
	if not sales_invoice:
		return False
	return bool(frappe.db.get_value("Sales Invoice", sales_invoice, NOTICE_FIELD))
