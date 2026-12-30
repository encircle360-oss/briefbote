"""What the print formats read beyond the fields of their document: the settings of the company, its particulars,
the address of the recipient, the fonts and the logo, and for an invoice its kind, notices and totals. The print
formats call these as Jinja methods (hooks.py); the rules live in the pure modules under briefbote/layout and
briefbote/invoice. Nothing here loads anything over the network: the fonts and the logo come from disk as data URLs.
"""

import base64
import html
import mimetypes
import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import cache
from pathlib import Path

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_default_address
from frappe.utils import cint, flt, formatdate, getdate, strip_html

from briefbote.briefbote import identity, receivables, tax_cases
from briefbote.invoice import advances, completeness, document, payment_notice, self_billing, sepa, taxes
from briefbote.layout import columns, din5008, letter, logo, medium, status, theme

SETTINGS = "Business Document Settings"
# Whether a printed document may embed a private file attached to the document of this DocType and name.
type Attachment = Callable[[str, str], bool]
FONTS = Path(__file__).resolve().parents[1] / "public" / "fonts"
FONT_FAMILY = "Inter Tabular"
BLANK_PAPER = "Blank paper"
# The context of the texts of the printouts in briefbote/translations/de.csv, so that a short text such as „Amount“
# reads on paper as Briefbote translates it and leaves the desk of ERPNext alone.
CONTEXT = "Briefbote"
# The top margin of every page in millimetres; the first page puts letterhead, address field and information block
# below it, at their places on the sheet.
TOP_MARGIN = 12
# The foot of every page has one height, in whole CSS pixels (style.html): a gap, the rule, four lines of blocks, a
# gap of a line and the page line. wkhtmltopdf prints it at the top of its bottom margin of FOOTER_ZONE millimetres;
# the Chromium-based generator of Frappe measures the foot and sets its bottom margin below it
# (prepare_options_for_pdf in frappe/utils/pdf_generator/browser.py), which is therefore the rest of the zone: both
# leave the text the same height of the page and put the foot at the same place, its page line 13 mm above the edge.
FOOT_PIXELS = 87
FOOTER_ZONE = 36
FOOT_HEIGHT = FOOT_PIXELS * 25.4 / 96
BOTTOM_MARGIN = {"chrome": round(FOOTER_ZONE - FOOT_HEIGHT, 3)}
# The lines of a description in the editor of ERPNext, which strip_html would join into one.
BREAKS = re.compile(r"<br\s*/?>|</p>|</div>|</li>", re.IGNORECASE)


def t(text: str, lang: str | None = None) -> str:
	"""A text of a printout in the language of the document, the language of the print without one, a date never torn
	from the „vom“ or „of“ before it (briefbote/layout/letter.py)."""
	return letter.dates_together(_(text, lang=lang, context=CONTEXT))


def translator(lang: str | None):
	"""t for one language, for the parts of a printout that print in the language of their document."""
	return lambda text: t(text, lang)


@cache
def font_faces() -> str:
	"""The @font-face rules of the two weights of Inter, embedded, so that no PDF generator fetches a font.

	Two spaces stand between src: and url(: before wkhtmltopdf, Frappe appends !important to every CSS url( that
	follows a colon and at most one space (URL_NOTATION_PATTERN in frappe/utils/data.py, expand_relative_urls), which
	makes the src of a @font-face invalid and drops the font."""
	rules = []
	for weight, name in ((400, "Inter-Regular.ttf"), (600, "Inter-SemiBold.ttf")):
		data = base64.b64encode((FONTS / name).read_bytes()).decode("ascii")
		rules.append(
			f'@font-face {{ font-family: "{FONT_FAMILY}"; font-style: normal; font-weight: {weight}; '
			f'src:  url(data:font/ttf;base64,{data}) format("truetype"); }}'
		)
	return "\n".join(rules)


def settings(company: str):
	"""The Einstellungen Geschäftspost of the company, or empty ones with the defaults of the DocType."""
	if company and frappe.db.exists(SETTINGS, company):
		return frappe.get_cached_doc(SETTINGS, company)
	return frappe.new_doc(SETTINGS, company=company)


def _address(name: str | None):
	return frappe.get_cached_doc("Address", name) if name else None


def _register(company_doc) -> tuple[str, str]:
	"""Register court and number of the fields erpnext_germany or ERP-Germany give the Company, where they exist."""
	court = company_doc.get("register_court") or ""
	number = " ".join(
		part for part in (company_doc.get("register_type"), company_doc.get("register_number")) if part
	)
	return court, number


def document_day(doc) -> date:
	"""The day of a document, on which its particulars count: its posting or transaction date, else the day it was
	made."""
	return getdate(doc.get("posting_date") or doc.get("transaction_date") or doc.get("date") or doc.creation)


def _legal(company_doc, day: date | None, lang: str | None = None) -> dict:
	"""The legal particulars of the company on the day: from ERP-Germany, else only what ERPNext keeps itself."""
	block = identity.legal_block(company_doc.name, day or getdate(), lang) if company_doc.name else None
	if block is not None:
		return {
			"registered_office": block.get("registered_office") or "",
			"register_court": block.get("register_court") or "",
			"register_number": block.get("register") or "",
			"managing_directors": tuple(block.get("managing_directors") or ()),
			"executive_board": tuple(block.get("executive_board") or ()),
			"liable_partners": tuple(block.get("liable_partners") or ()),
			"supervisory_chair": block.get("supervisory_board_chair") or "",
			"vat_id": block.get("vat_id") or "",
			"tax_number": block.get("tax_number") or "",
		}
	court, number = _register(company_doc)
	return {"register_court": court, "register_number": number, "vat_id": company_doc.tax_id or ""}


def _bank(row) -> letter.Bank:
	account = frappe.get_cached_doc("Bank Account", row.bank_account)
	bank = frappe.db.get_value("Bank", account.bank, ["bank_name", "swift_number"], as_dict=True) or {}
	return letter.Bank(
		name=bank.get("bank_name") or account.bank or "",
		iban=account.iban or "",
		bic=bank.get("swift_number") or "",
	)


def company_particulars(
	company: str, config, day: date | None = None, lang: str | None = None
) -> letter.Company:
	"""The particulars of the company for letterhead and footer, the legal ones as they were valid on the day of the
	document (today without one); none for a letter without a company."""
	if not company:
		return letter.Company(name="")
	company_doc = frappe.get_cached_doc("Company", company)
	address = _address(config.company_address or get_default_address("Company", company))
	return letter.Company(
		name=company_doc.company_name,
		street=address.address_line1 if address else "",
		street2=(address.address_line2 or "") if address else "",
		pincode=(address.pincode or "") if address else "",
		city=(address.city or "") if address else "",
		country=company_doc.country or "",
		phone=company_doc.phone_no or "",
		email=company_doc.email or "",
		website=company_doc.website or "",
		banks=tuple(_bank(row) for row in config.bank_accounts),
		**_legal(company_doc, day, lang),
	)


def _embeddable_file(url: str, carries: Attachment) -> str | None:
	"""The File of url whose content a printout may embed: a public file, or a file attached to a document that
	carries says the printed document may draw on. Frappe attaches an existing private file only for a user who may
	read it (File.validate_private_file_access), so the attachment shows that the document may carry the file. Who
	prints does not count: printouts are also made by users without rights on the document and by background jobs.
	Several Files may share one url, each attached to another document; any of them may be the one that qualifies."""
	if url.startswith("/files/"):
		public = frappe.db.get_value("File", {"file_url": url, "is_private": 0}, "name")
		if public:
			return public
	attached = frappe.get_all(
		"File",
		filters={"file_url": url, "attached_to_name": ("is", "set")},
		fields=["name", "attached_to_doctype", "attached_to_name"],
		order_by="creation",
	)
	return next(
		(row.name for row in attached if carries(row.attached_to_doctype or "", row.attached_to_name)), None
	)


def file_content(url: str, carries: Attachment) -> bytes:
	"""The content of a file of the site that a printout may embed (_embeddable_file), or nothing where it may not or
	where the file cannot be read."""
	found = _embeddable_file(url, carries)
	if not found:
		return b""
	try:
		content = frappe.get_doc("File", found).get_content()
	except frappe.DoesNotExistError:
		return b""
	except OSError:
		return b""
	return content.encode("utf-8") if isinstance(content, str) else content or b""


def _logo_content(url: str | None, company: str) -> bytes:
	"""The file of the logo in the settings of the company, or nothing where it cannot be read."""
	return file_content(url, lambda doctype, name: (doctype, name) == (SETTINGS, company)) if url else b""


def logo_proportions(url: str | None, company: str) -> logo.Size | None:
	"""Width and height of the logo in the settings of the company in its own units, or None where it cannot be read
	or has no size."""
	return logo.size(_logo_content(url, company))


def _logo(url: str | None, height: float, company: str) -> dict:
	"""The logo in the settings of the company as a data URL with the width and height it prints at, in millimetres;
	empty where it cannot be read or has no size, so that the letterhead shows the name of the company
	(briefbote/layout/logo.py)."""
	content = _logo_content(url, company)
	proportions = logo.size(content)
	if not proportions:
		return {}
	kind = mimetypes.guess_type(url)[0] or "image/png"
	if kind == "image/svg+xml":
		content = logo.clean_svg(content)
	width, height = logo.box(proportions, Decimal(str(height)), logo.MAX_WIDTH)
	return {
		"src": f"data:{kind};base64,{base64.b64encode(content).decode('ascii')}",
		"width": float(width),
		"height": float(height),
	}


def recipient(doc, home_country: str, lang: str | None = None) -> list[str]:
	"""The address of the recipient of a document of a customer or a supplier."""
	party_name = doc.get("customer_name") or doc.get("supplier_name") or doc.get("party_name") or ""
	address = _address(doc.get("customer_address") or doc.get("supplier_address"))
	contact = doc.get("contact_display") or ""
	party = letter.Party(
		name=party_name,
		contact=contact if contact and contact != party_name else "",
		street=(address.address_line1 or "") if address else "",
		street2=(address.address_line2 or "") if address else "",
		pincode=(address.pincode or "") if address else "",
		city=(address.city or "") if address else "",
		country=(address.country or "") if address else "",
	)
	return letter.address_lines(party, home_country, translator(lang))


def pre_printed(no_letterhead) -> bool:
	"""Whether the print view asks for pre-printed paper: „No Letterhead“ chosen where the site has letter heads to
	choose from. The print view sends no_letterhead=1 also when its letter head is empty, as on a site without any
	(get_letterhead in frappe/printing/page/print/print.js); blank paper stays blank paper then."""
	return bool(cint(no_letterhead)) and bool(frappe.db.exists("Letter Head", {"disabled": 0}))


def briefbote_letter(doc, no_letterhead=0, lang: str | None = None) -> dict:
	"""The frame of a business letter: form, paper, return address, recipient, logo and footer, in the language lang
	where the document prints in a language of its own, else in the language of the print."""
	config = settings(doc.company)
	company = company_particulars(doc.company, config, document_day(doc), lang)
	form = din5008.form(config.letter_form)
	own_paper = config.stationery == BLANK_PAPER and not pre_printed(no_letterhead)
	address = recipient(doc, company.country, lang)
	footer = letter.foot_blocks(company, translator(lang)) if own_paper else []
	height = theme.logo_height(flt(config.get("logo_height")), form.letterhead_height, TOP_MARGIN)
	returned = letter.return_address(company) if cint(config.print_return_address) else None
	generator = frappe.form_dict.get("pdf_generator") or ""
	bottom = BOTTOM_MARGIN.get(generator, FOOTER_ZONE)
	request = getattr(frappe.local, "request", None)
	way = medium.medium(request.path if request else None)
	return {
		"form": form,
		"medium": way,
		"page_marks": medium.page_marks(way, generator),
		"top": TOP_MARGIN,
		"bottom": bottom,
		"foot_pixels": FOOT_PIXELS,
		"foot_zone": FOOTER_ZONE,
		"page_line_clearance": BOTTOM_MARGIN["chrome"],
		"own_paper": own_paper,
		"fold_marks": cint(config.print_fold_marks),
		"return_address": returned.lines if returned else (),
		"return_size": float(returned.size) if returned else 0,
		"recipient": address,
		"dense": letter.dense(address),
		"company": company,
		"logo": _logo(config.logo, height, doc.company) if own_paper else {},
		"logo_side": theme.logo_side(config.get("logo_position")),
		"accent": theme.colour(config.get("accent_color")),
		"accent_text": theme.text_colour(theme.colour(config.get("accent_color"))),
		"font_stack": theme.font_stack(config.get("font")),
		"fonts": font_faces() if theme.embeds(config.get("font")) else "",
		"footer": footer,
		"identity_findings": identity_findings(doc.company, company, document_day(doc), lang)
		if own_paper
		else [],
		"punch_mark": din5008.PUNCH_MARK,
		**status_marks(doc, lang),
	}


def identity_findings(
	company: str, particulars: letter.Company, day: date, lang: str | None = None
) -> list[str]:
	"""What the footer lacks of the identity of the company and why, for the first page: the missing source, else what
	ERP-Germany has but not on the day of the document."""
	if not company:
		return []
	if identity.finding():
		return [t(identity.finding(), lang)]
	return [t(text, lang).format(_date(day)) for text in identity.gaps(company, particulars)]


def names_tax_number(company: str, particulars: letter.Company, day: date, config) -> bool:
	"""Whether the first page already names a missing VAT ID and Steuernummer, so that an invoice names it once."""
	if config.stationery != BLANK_PAPER or not company:
		return False
	return bool(identity.finding()) or identity.NO_TAX_ID_ON_DAY in identity.gaps(company, particulars)


def document_status(doc) -> status.Status | None:
	"""The mark of a draft or a cancelled document (briefbote/layout/status.py)."""
	return status.of(bool(doc.meta.is_submittable), int(doc.docstatus or 0))


def status_marks(doc, lang: str | None = None) -> dict:
	"""What the frame of a letter prints for the state of the document: its mark across the page and in the page
	line, empty for a valid document."""
	found = document_status(doc)
	return {
		"status": found.name if found else "",
		"mark": t(found.mark, lang) if found else "",
		"status_label": t(found.label, lang) if found else "",
	}


def _date(value) -> str:
	return formatdate(value) if value else ""


def _description(row) -> str:
	text = strip_html(BREAKS.sub("\n", row.description or "")).strip()
	text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
	return "" if text == (row.item_name or "").strip() else text


def _service_text(dates: tuple[date, ...]) -> str:
	if len(dates) == 2:
		return t("{0} to {1}").format(_date(dates[0]), _date(dates[1]))
	return _date(dates[0])


def _delivery_dates(doc) -> list[date]:
	notes = sorted({row.delivery_note for row in doc.items if row.get("delivery_note")})
	if not notes:
		return []
	return [
		getdate(day)
		for day in frappe.get_all(
			"Delivery Note", filters={"name": ("in", notes)}, pluck="posting_date", order_by="posting_date"
		)
	]


def tax_case_of(doc) -> tuple[document.TaxCase, str]:
	"""The tax case of the sales tax template of the document and the reason of an exemption, which erpnext_germany
	fetches from the template onto the document (tax_exemption_reason)."""
	return (
		tax_cases.classification(tax_cases.SALES_TEMPLATE, doc.get("taxes_and_charges")),
		doc.get("tax_exemption_reason") or "",
	)


def status_day(doc, service_day: date | None = None):
	"""The day of the small-business status: the last day of the service the document states, else its own day."""
	return service_day or doc.get("posting_date") or doc.get("transaction_date")


def small_business(doc, service_day: date | None = None) -> bool | None:
	"""Whether the company of the document is a small business on its status_day, None where the app that gives the
	status knows none; a document without a day is refused by tax_cases.small_business."""
	return tax_cases.small_business(doc.company, status_day(doc, service_day))


def finding_texts(texts, day) -> list[str]:
	"""The findings of a document in its language, the unknown small-business status with its day and the app to
	maintain it in."""
	where = tax_cases.provider_name(tax_cases.small_business_provider() or "")
	return [
		t(text).format(_date(day), where) if text == completeness.SMALL_BUSINESS_UNKNOWN else t(text)
		for text in texts
	]


def exempt_without_reason(tax_case: document.TaxCase, reason: str) -> bool:
	"""Whether the document is exempt by the notice of its tax case but names no reason of the exemption."""
	return tax_case.notice_key is document.Notice.EXEMPT and not reason


def briefbote_invoice(doc) -> dict:
	"""What the print format Rechnung prints besides the frame of the letter."""
	config = settings(doc.company)
	original = _original(doc)
	kind = invoice_kind(doc, original)
	tax_case, reason = tax_case_of(doc)
	rates = position_rates(doc)
	label, dates = document.service(
		posting_date=getdate(doc.posting_date),
		from_date=getdate(doc.from_date) if doc.get("from_date") else None,
		to_date=getdate(doc.to_date) if doc.get("to_date") else None,
		item_periods=[
			(
				getdate(row.service_start_date) if row.get("service_start_date") else None,
				getdate(row.service_end_date) if row.get("service_end_date") else None,
			)
			for row in doc.items
		],
		delivery_dates=_delivery_dates(doc),
	)
	status = small_business(doc, dates[-1])
	is_small_business = bool(status)
	issuer = company_particulars(doc.company, config, document_day(doc))
	company_vat_id = issuer.vat_id
	both_ids = document.needs_both_vat_ids(tax_case, is_small_business)
	settled = (
		advances.settle(
			_total(doc),
			_payments(doc),
			dates[-1],
			document.charges_tax(tax_case, is_small_business)
			and any(flt(tax.tax_amount) for tax in doc.taxes),
		)
		if kind is document.Kind.INVOICE and dates
		else None
	)
	final = bool(settled and settled.final)
	title = t(settled.title if final else document.TITLES[kind])
	info = [(t("Invoice No.") if kind is document.Kind.INVOICE else t("Number"), doc.name)]
	info.append((t("Invoice Date") if kind is document.Kind.INVOICE else t("Date"), _date(doc.posting_date)))
	if original:
		info.append((t("Invoice"), t("{0} of {1}").format(doc.return_against, _date(original.posting_date))))
	if doc.customer != doc.customer_name:
		info.append((t("Customer No."), doc.customer))
	if doc.get("po_no"):
		order = doc.po_no if not doc.get("po_date") else t("{0} of {1}").format(doc.po_no, _date(doc.po_date))
		info.append((t("Your Order"), order))
	info.append((t(label), _service_text(dates)))
	if doc.get("tax_id") or both_ids:
		info.append((t("Your VAT ID"), doc.get("tax_id") or ""))
	if both_ids:
		info.append((t("Our VAT ID"), company_vat_id))
	if kind is document.Kind.INVOICE and doc.get("due_date"):
		info.append((t("Due Date"), _date(doc.due_date)))
	totals, bases_known = _totals(doc, kind, rates, final)
	positions = _positions(doc, rates)
	facts = completeness.Facts(
		credit=kind is document.Kind.CREDIT,
		small_amount=abs(flt(doc.grand_total)) <= completeness.SMALL_AMOUNT,
		recipient_address=_complete_address(doc.get("customer_address")),
		issuer_tax_id=bool(issuer.vat_id or issuer.tax_number)
		or names_tax_number(doc.company, issuer, document_day(doc), config),
		service_date=bool(dates),
		needs_both_vat_ids=both_ids,
		recipient_vat_id=bool(doc.get("tax_id")),
		own_vat_id=bool(company_vat_id),
		taxable=document.charges_tax(tax_case, is_small_business),
		charges_tax=any(flt(tax.tax_amount) for tax in doc.taxes),
		states_reason=bool(reason),
		exempt_without_reason=exempt_without_reason(tax_case, reason) and not is_small_business,
		small_business_unknown=status is None,
		bases_known=bases_known,
		asks_payment=_asks_payment(doc, kind) and payment_notice.asks_transfer(_instalments(doc)),
		bank_account=bool(config.bank_accounts),
		announces_debit=_asks_payment(doc, kind) and any(row.debited for row in _instalments(doc)),
		creditor_identifier=bool(receivables.creditor_identifier(doc.company)),
		mandate=bool(receivables.mandate(doc.get("sepa_mandate"))),
	)
	notices = [
		t(text).format(*values)
		for text, values in document.notices(kind, tax_case, is_small_business, reason)
	]
	if prints_consumer_default(doc, kind):
		notices.append(t(document.CONSUMER_DEFAULT))
	settlement = _settlement(doc, settled) if final else None
	return {
		"kind": kind.value,
		"title": title,
		"subject": _subject(doc, kind, title, original),
		"info": _filled(info),
		"findings": finding_texts(completeness.missing(facts), dates[-1])
		+ [t(advances.UNSPLIT).format(name) for name in (settled.unsplit if final else ())],
		"positions": positions,
		"show_rates": taxes.shows_rates(rates),
		"columns": position_columns(
			positions, totals + (settlement["after"] if settlement else []), taxes.shows_rates(rates)
		),
		"totals": totals,
		"settlement": settlement,
		"notices": notices,
		"payment": _payment(doc, kind, config, _due(doc, settled) if final else None),
		"terms": (doc.get("terms") or "") if kind is document.Kind.INVOICE else "",
	}


BODY_PT = Decimal("9.5")
HEAD_PT = Decimal(8)
TOTAL_PT = Decimal("10.5")
# The padding of a cell of a table of positions in millimetres, as style.html sets it: 1 mm on each side; 3 mm before
# an amount or a rate, so that figures that stand side by side keep apart; none at the edges of the text.
CELL_PADDING = Decimal(2)
FIGURE_PADDING = Decimal(4)
EDGE_PADDING = Decimal(1)
AMOUNT_PADDING = Decimal(3)


def position_columns(
	positions: list[dict], totals: list[tuple[str, str, str]], show_rates: bool, quantities: bool = True
) -> dict:
	"""The widths of the columns of the table of positions and of the totals below it in millimetres
	(briefbote/layout/columns.py): the figures as wide as they need, the description the rest; the totals from the
	column of the quantity to the right edge. Without quantities the table has no columns for quantity, unit and
	price."""
	head = {
		"number": "Pos.",
		**({"quantity": "Quantity", "unit": "Unit", "rate": "Unit Price"} if quantities else {}),
		**({"tax": "VAT"} if show_rates else {}),
		"amount": "Amount",
	}
	field = {"tax": "tax_rate"}
	cells = {
		key: [columns.Cell(t(label), HEAD_PT, True)]
		+ [columns.Cell(str(row[field.get(key, key)]), BODY_PT) for row in positions]
		for key, label in head.items()
	}
	cells["description"] = []
	padding = dict.fromkeys(head, CELL_PADDING) | {
		"number": EDGE_PADDING,
		"rate": FIGURE_PADDING,
		"tax": FIGURE_PADDING,
		"amount": AMOUNT_PADDING,
	}
	width = Decimal(din5008.TEXT_WIDTH)
	found = columns.widths(width, cells, padding, "description")
	start = found["number"] + found["description"]
	blank, label, amount = columns.totals(
		width,
		start,
		found["amount"],
		[
			columns.Cell(text, TOTAL_PT if style == "total" else BODY_PT, bool(style))
			for text, _amount, style in totals
		],
		[
			columns.Cell(value, TOTAL_PT if style == "total" else BODY_PT, bool(style))
			for _text, value, style in totals
		],
		CELL_PADDING,
		AMOUNT_PADDING,
	)
	found |= {"totals_blank": blank, "totals_label": label, "totals_amount": amount}
	return {key: float(value) for key, value in found.items()}


def _filled(info: list[tuple[str, str]]) -> list[tuple[str, str]]:
	"""The rows of the information block that have a value: a label never stands alone; a particular the law asks for
	is a finding instead (briefbote/invoice/completeness.py)."""
	return [(label, value) for label, value in info if value]


def _complete_address(name: str | None) -> bool:
	"""Whether the address has a street, a postcode or town, as the full address of § 14 Abs. 4 Satz 1 Nr. 1 UStG."""
	address = _address(name)
	return bool(address and address.address_line1 and (address.pincode or address.city))


def _subject(doc, kind: document.Kind, title: str, original) -> str:
	if original:
		return t("{0} {1} to Invoice {2} of {3}").format(
			title, doc.name, doc.return_against, _date(original.posting_date)
		)
	return f"{title} {doc.name}"


def tax_details(doc) -> list[taxes.Detail]:
	"""The tax details of the positions (Item Wise Tax Detail). A document ERPNext computes in memory and never saves,
	such as the copy of a Sales Order a Proforma Invoice prints, holds them only as the rows calculate_taxes_and_totals
	collects before saving (_item_wise_tax_details in erpnext/controllers/taxes_and_totals.py)."""
	saved = doc.get("item_wise_tax_details") or ()
	if saved:
		return [
			taxes.Detail(item=row.item_row, tax=row.tax_row, rate=Decimal(str(flt(row.rate))))
			for row in saved
		]
	return [
		taxes.Detail(item=row.item.name, tax=row.tax.name, rate=Decimal(str(flt(row.rate))))
		for row in doc.get("_item_wise_tax_details") or ()
	]


def position_rates(doc) -> dict[str, Decimal]:
	"""The tax rate of each position by its row name (briefbote/invoice/taxes.py)."""
	net_rates = [
		Decimal(str(flt(tax.rate)))
		for tax in doc.get("taxes") or ()
		if tax.charge_type == "On Net Total"
		and flt(tax.rate)
		and tax.get("add_deduct_tax", "Add") != "Deduct"
	]
	return taxes.position_rates(
		[row.name for row in doc.items],
		tax_details(doc),
		taxes.single_rate(net_rates) if net_rates else Decimal(0),
	)


def _positions(doc, rates: dict[str, Decimal]) -> list[dict]:
	return [
		{
			"number": row.idx,
			"name": row.item_name,
			"description": _description(row),
			"period": t("Service Period {0}").format(
				_service_text((getdate(row.service_start_date), getdate(row.service_end_date)))
			)
			if row.get("service_start_date") and row.get("service_end_date")
			else "",
			"quantity": row.get_formatted("qty", doc),
			"unit": t(row.uom or row.stock_uom or ""),
			"rate": row.get_formatted("rate", doc),
			"tax_rate": f"{taxes.percent(rates[row.name])} %" if row.name in rates else "",
			"amount": row.get_formatted("amount", doc),
		}
		for row in doc.items
	]


def _details(doc) -> list[taxes.Detail]:
	return tax_details(doc)


def _nets(doc) -> dict[str, Decimal]:
	return {row.name: Decimal(str(flt(row.net_amount or row.amount))) for row in doc.items}


def _tax_lines(doc, rows, rates: dict[str, Decimal]) -> tuple[list[tuple[str, str, str]], bool]:
	"""A line for each tax line of the document with its rate and base (§ 14 Abs. 4 Satz 1 Nr. 8 UStG), and whether
	every base could be known (briefbote/invoice/taxes.py). A tax line of another kind than On Net Total keeps its
	description; with positions at different rates its base is not known."""
	details, nets = _details(doc), _nets(doc)
	lines, known = [], True
	for tax in rows:
		found = (
			taxes.tax_base(
				tax.name,
				Decimal(str(flt(tax.rate))),
				Decimal(str(flt(tax.net_amount))),
				details,
				nets,
			)
			if tax.charge_type == "On Net Total"
			else None
		)
		if found:
			label = t("VAT {0} % on {1}").format(
				taxes.percent(found.rate),
				frappe.format(found.base, {"fieldtype": "Currency", "options": "currency"}, doc),
			)
		else:
			label = tax.description or tax.account_head
			known = known and tax.charge_type != "On Net Total" and not taxes.shows_rates(rates)
		lines.append((label, tax.get_formatted("tax_amount", doc), ""))
	return lines, known


def _totals(
	doc, kind: document.Kind, rates: dict[str, Decimal], final: bool = False
) -> tuple[list[tuple[str, str, str]], bool]:
	"""The lines of the totals: label, amount and style, „sum“ for a subtotal and „total“ for what the document
	comes to, and whether the base of every tax line is known. Each tax line names its rate and base; the positions
	without tax get a line of their own where the invoice also has taxed ones (§ 14 Abs. 4 Satz 1 Nr. 7 and 8
	UStG)."""
	lines = []
	if flt(doc.discount_amount):
		lines.append((t("Total of the Positions"), doc.get_formatted("total"), ""))
		lines.append((t("Discount"), doc.get_formatted("discount_amount"), ""))
	lines.append((t("Net Amount"), doc.get_formatted("net_total"), "sum"))
	untaxed = taxes.untaxed(_nets(doc), rates)
	taxed_lines = [tax for tax in doc.taxes if flt(tax.tax_amount)]
	if untaxed and taxed_lines:
		lines.append(
			(
				t("Consideration without VAT"),
				frappe.format(untaxed, {"fieldtype": "Currency", "options": "currency"}, doc),
				"",
			)
		)
	tax_lines, known = _tax_lines(doc, taxed_lines, rates)
	lines += tax_lines
	rounded = not cint(doc.disable_rounded_total) and flt(doc.rounding_adjustment)
	if rounded:
		lines.append((t("Rounding"), doc.get_formatted("rounding_adjustment"), ""))
	totals = {
		document.Kind.INVOICE: "Total Amount",
		document.Kind.CANCELLATION: "Cancelled Amount",
		document.Kind.CORRECTION: "Corrected Amount",
		document.Kind.CREDIT: "Credited Amount",
	}
	lines.append((t(totals[kind]), doc.get_formatted("rounded_total" if rounded else "grand_total"), "total"))
	if kind is document.Kind.INVOICE and flt(doc.total_advance) and not final:
		lines.append((t("Less Payments on Account"), doc.get_formatted("total_advance"), ""))
		lines.append((t("Amount Due"), doc.get_formatted("outstanding_amount"), "total"))
	return lines, known


CURRENCY = {"fieldtype": "Currency", "options": "currency"}
# The print format of the Anzahlungsrechnung, which a Proforma Invoice of ERPNext 16 names when it bills an advance.
ADVANCE_FORMAT = "Anzahlungsrechnung"


def _money(value: Decimal, doc) -> str:
	return frappe.format(value, CURRENCY, doc)


def _total(doc) -> Decimal:
	rounded = not cint(doc.disable_rounded_total) and flt(doc.rounding_adjustment)
	return Decimal(str(flt(doc.rounded_total if rounded else doc.grand_total)))


def _advance_invoice(payment: str, received: Decimal) -> tuple[str, date] | None:
	"""The Anzahlungsrechnung of a payment, where it can be found: the one issued Proforma Invoice printed with that
	format for an order the payment is booked against, with the amount the payment received. ERPNext keeps no link
	from the payment to the invoice (briefbote/invoice/advances.py)."""
	orders = frappe.get_all(
		"Payment Entry Reference",
		filters={"parent": payment, "parenttype": "Payment Entry", "reference_doctype": "Sales Order"},
		pluck="reference_name",
	)
	if not orders:
		return None
	candidates = frappe.get_all(
		"Proforma Invoice",
		filters={"sales_order": ("in", orders), "docstatus": 1, "print_format": ADVANCE_FORMAT},
		fields=["name", "proforma_date", "grand_total"],
	)
	return advances.match(
		received,
		[
			(row.name, getdate(row.proforma_date), Decimal(str(flt(row.grand_total))))
			for row in candidates
			if row.proforma_date
		],
	)


def _payment_of(row) -> advances.Payment | None:
	"""An allocated advance of the invoice (Sales Invoice Advance) with what its Payment Entry or Journal Entry
	knows: the day it was posted, what it credits the customer and its tax lines (Advance Taxes and Charges)."""
	allocated = Decimal(str(flt(row.allocated_amount)))
	if not allocated or row.reference_type not in ("Payment Entry", "Journal Entry"):
		return None
	if row.reference_type == "Journal Entry":
		posted = frappe.db.get_value("Journal Entry", row.reference_name, "posting_date")
		return advances.Payment(row.reference_name, getdate(posted), allocated, allocated) if posted else None
	entry = frappe.db.get_value(
		"Payment Entry", row.reference_name, ["posting_date", "paid_amount"], as_dict=True
	)
	if not entry:
		return None
	lines = frappe.get_all(
		"Advance Taxes and Charges",
		filters={"parent": row.reference_name, "parenttype": "Payment Entry"},
		fields=["charge_type", "rate", "tax_amount", "included_in_paid_amount", "add_deduct_tax"],
		order_by="idx",
	)
	found = tuple(
		advances.Tax(
			rate=Decimal(str(flt(line.rate))),
			amount=Decimal(str(flt(line.tax_amount))),
			on_paid_amount=line.charge_type == "On Paid Amount",
			included=bool(cint(line.included_in_paid_amount)),
			added=line.add_deduct_tax != "Deduct",
		)
		for line in lines
	)
	paid = Decimal(str(flt(entry.paid_amount)))
	included = sum((tax.amount if tax.added else -tax.amount for tax in found if tax.included), Decimal(0))
	return advances.Payment(
		row.reference_name,
		getdate(entry.posting_date),
		allocated,
		paid - included,
		found,
		_advance_invoice(row.reference_name, paid),
	)


def _payments(doc) -> list[advances.Payment]:
	return [payment for row in doc.get("advances") or () if (payment := _payment_of(row))]


def _settlement(doc, settled: advances.Settlement) -> dict:
	"""The deduction of the advances of a final invoice as its table prints it (UStAE 14.8 Abs. 7, Beispiel 1): each
	advance with its consideration, rate, tax and amount, their sum, the payments after the supply and the remainder."""

	def known(value: Decimal | None) -> str:
		return advances.UNKNOWN if value is None else _money(value, doc)

	rows = []
	for deduction in settled.advances:
		text, values = advances.label(deduction.payment)
		shown = [_date(value) if isinstance(value, date) else value for value in values]
		rows.append(
			{
				"label": t(text).format(*shown),
				# A browser breaks a line after a hyphen; the numbers and days of the advance stay whole.
				"label_html": html.escape(t(text)).format(
					*(f'<span class="bb-nowrap">{html.escape(value)}</span>' for value in shown)
				),
				"net": known(deduction.net),
				"rate": f"{taxes.percent(deduction.rate)} %"
				if deduction.rate is not None
				else advances.UNKNOWN,
				"tax": known(deduction.tax),
				"gross": _money(deduction.gross, doc),
			}
		)
	after = []
	if settled.later:
		after.append((t(advances.LATER), _money(settled.later, doc), ""))
	after.append((t(advances.REMAINDER), _money(settled.remainder, doc), "total"))
	head = {
		"net": t(advances.CONSIDERATION),
		"rate": t(advances.RATE),
		"tax": t(advances.VAT_AMOUNT),
		"gross": t(advances.GROSS),
	}
	total = {
		"label": t(advances.SUM),
		"net": known(settled.net),
		"rate": "",
		"tax": known(settled.tax),
		"gross": _money(settled.gross, doc),
	}
	return {
		"heading": t(advances.HEADING),
		"head": head,
		"rows": rows,
		"sum": total,
		"after": after,
		"columns": advance_columns(head, [*rows, total]),
	}


def advance_columns(head: dict[str, str], rows: list[dict]) -> dict:
	"""The widths of the table of advances in millimetres: the figures as wide as they need, the text the rest."""
	cells = {
		key: [columns.Cell(label, HEAD_PT, True)] + [columns.Cell(row[key], BODY_PT) for row in rows]
		for key, label in head.items()
	}
	padding = dict.fromkeys(head, FIGURE_PADDING) | {"gross": AMOUNT_PADDING}
	found = columns.widths(Decimal(din5008.TEXT_WIDTH), {**cells, "label": []}, padding, "label")
	return {key: float(value) for key, value in found.items()}


def _due(doc, settled: advances.Settlement) -> str:
	"""What a final invoice asks to be paid: the remainder after its advances, or less where ERPNext has the invoice
	paid further since. ERPNext allocates an advance without its tax (briefbote/invoice/advances.py), so its open
	amount can exceed the remainder by the tax of the advances."""
	return _money(min(settled.remainder, Decimal(str(flt(doc.outstanding_amount)))), doc)


def _asks_payment(doc, kind: document.Kind) -> bool:
	"""Whether an invoice asks to be paid: an open invoice that is not cancelled. A draft asks as the submitted
	invoice will, under its mark, so that the payment notice and what it lacks can be checked before submitting."""
	return (
		kind is document.Kind.INVOICE
		and flt(doc.outstanding_amount) > 0
		and status.shows_payment_notice(document_status(doc))
	)


def _schedule(doc) -> list:
	return [row for row in doc.get("payment_schedule") or () if flt(row.payment_amount)]


def _debited(row) -> bool:
	"""Whether Forderungsbote declares the mode of payment of the row collected by SEPA direct debit."""
	return receivables.is_direct_debit(row.get("mode_of_payment"))


def _instalments(doc, due: str | None = None) -> list[payment_notice.Instalment]:
	"""The instalments an invoice asks to be paid: one over the whole amount, or what remains after its advances
	(due), where the payment schedule has at most one row; else each row of the schedule."""
	schedule = _schedule(doc)
	if len(schedule) <= 1:
		return [
			payment_notice.Instalment(
				due or doc.get_formatted("outstanding_amount" if flt(doc.total_advance) else "grand_total"),
				_date(doc.due_date),
				bool(schedule) and _debited(schedule[0]),
			)
		]
	return [
		payment_notice.Instalment(
			row.get_formatted("payment_amount", doc), _date(row.due_date), _debited(row)
		)
		for row in schedule
	]


def _mandate(doc) -> payment_notice.Mandate | None:
	"""The mandate an announced debit names, with the creditor identifier of the company; none where either is
	missing, which is a finding instead (briefbote/invoice/completeness.py)."""
	identifier = receivables.creditor_identifier(doc.company)
	mandate = receivables.mandate(doc.get("sepa_mandate")) if identifier else None
	if not mandate:
		return None
	return payment_notice.Mandate(
		mandate.mandate_reference, identifier, mandate.scheme or sepa.CORE, sepa.masked_iban(mandate.iban)
	)


def _payment(doc, kind: document.Kind, config, due: str | None = None) -> list[str]:
	"""The request to pay an invoice to the account below and the announcement of the instalments the company collects
	by SEPA direct debit (briefbote/invoice/payment_notice.py), with their cash discounts; a draft prints them as the
	submitted invoice will, a cancelled invoice none. Without an account to pay to there is no request to transfer,
	which is a finding instead (briefbote/invoice/completeness.py). A final invoice asks for what remains after its advances (due)."""
	if not _asks_payment(doc, kind):
		return []
	account = bool(config.bank_accounts)
	instalments = _instalments(doc, due)
	lines = payment_notice.render(payment_notice.lines(instalments, account, _mandate(doc)), t)
	for row in _schedule(doc):
		if (account or _debited(row)) and flt(row.get("discount")) and row.get("discount_date"):
			if row.discount_type == "Percentage":
				discount = t("{0} % cash discount").format(
					frappe.format(row.discount, {"fieldtype": "Float", "precision": 2})
					.rstrip("0")
					.rstrip(",.")
				)
			else:
				discount = t("{0} cash discount").format(row.get_formatted("discount", doc))
			lines.append(t("{0} for payment by {1}.").format(discount, _date(row.discount_date)))
	return lines


def _original(doc):
	"""Day and total of the invoice a return corrects, where it names one."""
	if not (doc.get("is_return") and doc.get("return_against")):
		return None
	return frappe.db.get_value(
		"Sales Invoice", doc.return_against, ["posting_date", "grand_total"], as_dict=True
	)


def invoice_kind(doc, original=None) -> document.Kind:
	"""Invoice, cancellation, correction or commercial credit (briefbote/invoice/document.py)."""
	original = original or _original(doc)
	return document.kind_of(
		bool(doc.get("is_return")),
		doc.get("return_against") or "",
		Decimal(str(flt(doc.grand_total))),
		Decimal(str(flt(original.grand_total))) if original else None,
	)


def tells_consumer_default(doc, kind: document.Kind) -> bool:
	"""Whether a Sales Invoice points its customer to the default of § 286 Abs. 3 BGB (document.tells_default): a
	consumer (briefbote/briefbote/receivables.py) with an instalment to transfer himself. The print format Rechnung
	prints the notice by this, and Briefbote answers Forderungsbote by this whether the 30 days count against a
	consumer (briefbote/briefbote/dunning.py), so that no Dunning assumes a notice the invoice did not carry."""
	consumer = receivables.consumer(doc.customer)
	return document.tells_default(kind, consumer, payment_notice.asks_transfer(_instalments(doc)))


# Whether the printout of a submitted Sales Invoice carries the notice of § 286 Abs. 3 BGB, stored on submitting
# (briefbote/briefbote/dunning.py, fixtures/custom_field.json).
CONSUMER_NOTICE_FIELD = "briefbote_consumer_notice"


def prints_consumer_default(doc, kind: document.Kind) -> bool:
	"""Whether the printout carries the notice: a submitted or cancelled invoice prints what it stored on submitting,
	which is what Briefbote answers Forderungsbote, so that paper and answer never differ whatever changes later; a
	draft decides by the rule as it reads today (tells_consumer_default)."""
	if doc.docstatus:
		return bool(doc.get(CONSUMER_NOTICE_FIELD))
	return tells_consumer_default(doc, kind)


def purchase_case(doc) -> document.TaxCase:
	"""The tax case of the purchase tax template of the document."""
	return tax_cases.classification(tax_cases.PURCHASE_TEMPLATE, doc.get("taxes_and_charges"))


def _self_billing_totals(
	doc, kind: document.Kind, tax_case, rates
) -> tuple[list[tuple[str, str, str]], bool]:
	"""Net amount, the supplier's Umsatzsteuer by rate and base where the supply is taxable in Germany, and the total.
	A purchase tax template books the tax of § 13b UStG as added and deducted again; it is the company's tax, not the
	supplier's, and no line of the Gutschrift."""
	lines = [(t("Net Amount"), doc.get_formatted("net_total"), "sum")]
	total = doc.get_formatted("net_total")
	known = True
	if self_billing.charges_tax(tax_case):
		added = [tax for tax in doc.taxes if flt(tax.tax_amount) and tax.get("add_deduct_tax") != "Deduct"]
		tax_lines, known = _tax_lines(doc, added, rates)
		lines += tax_lines
		total = doc.get_formatted("grand_total")
	labels = {
		document.Kind.INVOICE: "Total Amount",
		document.Kind.CANCELLATION: "Cancelled Amount",
		document.Kind.CORRECTION: "Corrected Amount",
		document.Kind.CREDIT: "Corrected Amount",
	}
	lines.append((t(labels[kind]), total, "total"))
	return lines, known


def briefbote_self_billing(doc) -> dict:
	"""What the print format Gutschrift prints of a Purchase Invoice marked as self-billing (custom field
	self_billing): the document the company issues to its supplier (briefbote/invoice/self_billing.py)."""
	original = (
		frappe.db.get_value(
			"Purchase Invoice", doc.return_against, ["posting_date", "grand_total"], as_dict=True
		)
		if doc.is_return and doc.return_against
		else None
	)
	kind = document.kind_of(
		bool(doc.is_return),
		doc.return_against or "",
		Decimal(str(flt(doc.grand_total))),
		Decimal(str(flt(original.grand_total))) if original else None,
	)
	tax_case = purchase_case(doc)
	reason = tax_cases.purchase_reason(doc.get("taxes_and_charges"))
	rates = position_rates(doc) if self_billing.charges_tax(tax_case) else {}
	label, dates = document.service(
		posting_date=getdate(doc.posting_date),
		from_date=getdate(doc.from_date) if doc.get("from_date") else None,
		to_date=getdate(doc.to_date) if doc.get("to_date") else None,
	)
	supplier_tax_id = doc.get("tax_id") or frappe.get_cached_value("Supplier", doc.supplier, "tax_id") or ""
	title = t(self_billing.TITLES[kind])
	info = [(t("Number"), doc.name), (t("Date"), _date(doc.posting_date))]
	if original:
		info.append(
			(
				t("Self-Billing Invoice"),
				t("{0} of {1}").format(doc.return_against, _date(original.posting_date)),
			)
		)
	if doc.supplier != doc.supplier_name:
		info.append((t("Supplier No."), doc.supplier))
	info.append((t(label), _service_text(dates)))
	info.append((t(self_billing.tax_id_label(supplier_tax_id)), supplier_tax_id))
	totals, bases_known = _self_billing_totals(doc, kind, tax_case, rates)
	positions = _positions(doc, rates)
	marked = bool(cint(doc.get("self_billing")))
	facts = completeness.Facts(
		self_billing=True,
		credit=kind is document.Kind.CREDIT,
		small_amount=abs(flt(doc.grand_total)) <= completeness.SMALL_AMOUNT,
		recipient_address=_complete_address(doc.get("supplier_address")),
		issuer_tax_id=bool(supplier_tax_id),
		service_date=bool(dates),
		taxable=self_billing.charges_tax(tax_case),
		charges_tax=any(
			flt(tax.tax_amount) and tax.get("add_deduct_tax") != "Deduct" for tax in doc.get("taxes") or ()
		),
		bases_known=bases_known,
		exempt_without_reason=exempt_without_reason(tax_case, reason),
	)
	findings = completeness.missing(facts) if marked else [completeness.NOT_SELF_BILLING]
	notices = [t(text).format(*values) for text, values in self_billing.notices(tax_case, reason)]
	payment = []
	if (
		kind is document.Kind.INVOICE
		and flt(doc.outstanding_amount) > 0
		and status.asks_for_payment(document_status(doc))
	):
		payment.append(
			t("We will transfer {0} to your account by {1}.").format(
				doc.get_formatted("outstanding_amount"), _date(doc.due_date or doc.posting_date)
			)
		)
	return {
		"marked": marked,
		"findings": [t(text) for text in findings],
		"kind": kind.value,
		"title": title,
		"subject": t("{0} {1} to the Self-Billing Invoice {2} of {3}").format(
			title, doc.name, doc.return_against, _date(original.posting_date)
		)
		if original
		else f"{title} {doc.name}",
		"info": _filled(info),
		"positions": positions,
		"show_rates": taxes.shows_rates(rates),
		"columns": position_columns(positions, totals, taxes.shows_rates(rates)),
		"totals": totals,
		"notices": notices,
		"payment": payment,
		"terms": "",
	}


def briefbote_page_counter(title: str) -> str:
	"""The page line of a printout the browser prints itself, as CSS content with the counters of its pages."""
	return medium.page_counter(title, t("Page {0} of {1}"))
