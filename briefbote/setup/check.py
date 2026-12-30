"""What a company lacks for its printouts, for the whitelisted check of the Einstellungen Geschäftspost
(briefbote/briefbote/setup.py): the settings themselves, the particulars a business letter and an invoice must carry
(§ 14 Abs. 4 Satz 1 Nr. 1 and 2 UStG, § 35a GmbHG and its siblings, docs/geschaeftsbrief.md), a bank account for the
payment request, a logo, the tax templates without the tax case Steuerbote gives them, whether Forderungsbote is there
for what only it keeps, and the Dunning Types whose letters claim nothing.

An error makes printouts that lack a mandatory particular; a warning, printouts that lack what most companies need or
must state by their legal form, which the check cannot know; a note, something to look at.
"""

from dataclasses import dataclass

from briefbote.setup import identity_source, owner

ERROR = "error"
WARNING = "warning"
INFO = "info"

NO_SETTINGS = (
	"{0} has no Business Document Settings; its printouts use the defaults and lack its particulars."
)
NO_ADDRESS = "The company has no address for the return address and the footer."
NO_TAX_ID = "The company has neither a VAT ID nor a tax number valid today, one of which every invoice must state; maintain it on the tab Legal and Tax of the company."
NO_REGISTERED_OFFICE = "The registered office is missing on the tab Legal and Tax of the company."
NO_REGISTER = "Register court and register number are missing on the tab Legal and Tax of the company."
NO_MANAGEMENT = "No managing director, executive board or personally liable partner is in office today on the tab Legal and Tax of the company."
LEFT_REGISTERED_OFFICE = "The earlier Business Document Settings hold the registered office {0}, which is not in ERP-Germany; enter it on the tab Legal and Tax of the company. Where ERP-Germany refused it, the Error Log says why."
LEFT_REGISTER = "The earlier Business Document Settings hold the register {0}, which is not in ERP-Germany; enter register court, type and number on the tab Legal and Tax of the company. Where ERP-Germany refused it, the Error Log says why."
LEFT_MANAGEMENT = "The earlier Business Document Settings name the management {0}, which is not in ERP-Germany; enter it with its term of office on the tab Legal and Tax of the company. Where ERP-Germany refused it, the Error Log says why."
LEFT_TAX_NUMBER = "The earlier Business Document Settings hold the Steuernummer {0}, which did not go over to ERP-Germany, since it needs its Bundesland; enter it with its Bundesland on the tab Legal and Tax of the company."
IDENTITY_ABSENT = "ERP-Germany, which keeps the legal and tax identity of the company, is not installed: printouts lack the registered office, the management and the Steuernummer and carry a finding, and every invoice carries the finding that the small-business status is unknown. Install ERP-Germany and maintain the tab Legal and Tax of the company."
IDENTITY_TOO_OLD = "The installed ERP-Germany does not keep the legal and tax identity yet (it does not describe interface 1 of it): printouts lack the registered office, the management and the Steuernummer and carry a finding, and every invoice carries the finding that the small-business status is unknown. Update ERP-Germany."
IDENTITY_NOT_SET_UP = "ERP-Germany has not set up the legal and tax identity on the company yet: printouts lack the registered office, the management and the Steuernummer and carry a finding. Run bench migrate."
NO_BANK = "No bank account is chosen; invoices and dunning letters cannot say where to pay and print a finding instead of the request."
NO_LOGO = "No logo is chosen; the letterhead shows the name of the company."
LOGO_UNREADABLE = "The logo cannot be read or has no size of its own; upload it as PNG, JPEG or SVG with a viewBox or width and height."
RETURN_ADDRESS_TOO_LONG = (
	"Name and address of the company do not fit the return address above the address field even in two lines at 6 pt; "
	"shorten the street or switch the return address off."
)
FOOT_TOO_LONG = (
	"The block “{0}” of the footer needs {1} lines in {2} printouts instead of four; its last line runs into the gap "
	"above the page line. Shorten the bank name, the register court or the names of the management."
)
UNMAPPED_SALES = "The sales tax template {0} has no tax case in Steuerbote; its invoices print the tax they book and no notice of a tax case."
UNMAPPED_PURCHASE = "The purchase tax template {0} has no tax case in Steuerbote; its Gutschriften print the tax they book and no notice of a tax case."
NO_CLASSIFICATION = "Steuerbote, which gives the tax templates their tax case, is not installed: invoices and Gutschriften print the tax they book and no notice of a tax case."
CLASSIFICATION_FIELDS_MISSING = "Steuerbote is installed, but the tax templates lack its fields steuerbote_tax_case, steuerbote_vat_category and steuerbote_tax_notice, so no document prints the notice of its tax case; run bench migrate."
SMALL_BUSINESS_UNKNOWN = "The small-business status of the company is unknown for today, {0}: maintain it in {1}. Until then every invoice, quotation, order confirmation, proforma invoice and delivery note with prices of such a day prints as a regular taxpayer's and carries a finding."
RECEIVABLES_TOO_OLD = "Forderungsbote is installed but too old for Briefbote: it does not describe interface 1 with the functions Briefbote reads. Update Forderungsbote; until then every invoice prints as without it."
NO_RECEIVABLES = "Forderungsbote, which keeps the SEPA mandates, the creditor identifier and the modes of payment collected by SEPA direct debit and computes the charges of a Dunning by its level, is not installed: every invoice asks for a transfer, none announces a SEPA direct debit, and a dunning letter that carries interest or a fee prints a finding instead of the claim."
LEVEL_WITHOUT_TEXT = "The level {0} has no Dunning Letter Text, so its dunning letters print a finding instead of the request to pay."
TYPE_WITHOUT_LEVEL = "The Dunning Type {0} is no level of Forderungsbote: its dunning letters ask for payment, but one that carries interest or a fee prints a finding instead, since no rule of default computed them."
# docs/anzahlungsrechnung.md: ERPNext 16 books the VAT of an advance twice, and the advance invoice is a PDF only.
ADVANCE_INVOICES = (
	"Proforma Invoices are switched on in the Selling Settings and the print format Anzahlungsrechnung is there. Read "
	"the warnings on the page Anzahlungsrechnung of the documentation before issuing advance invoices: ERPNext books "
	"the VAT of an advance twice until a correction is booked, and the advance invoice is no e-invoice."
)
TEXTS = (
	NO_SETTINGS,
	NO_ADDRESS,
	NO_TAX_ID,
	NO_REGISTERED_OFFICE,
	NO_REGISTER,
	NO_MANAGEMENT,
	NO_BANK,
	NO_LOGO,
	LOGO_UNREADABLE,
	RETURN_ADDRESS_TOO_LONG,
	FOOT_TOO_LONG,
	UNMAPPED_SALES,
	UNMAPPED_PURCHASE,
	NO_CLASSIFICATION,
	CLASSIFICATION_FIELDS_MISSING,
	IDENTITY_ABSENT,
	IDENTITY_TOO_OLD,
	LEFT_TAX_NUMBER,
	LEFT_REGISTERED_OFFICE,
	LEFT_REGISTER,
	LEFT_MANAGEMENT,
	IDENTITY_NOT_SET_UP,
	SMALL_BUSINESS_UNKNOWN,
	NO_RECEIVABLES,
	RECEIVABLES_TOO_OLD,
	LEVEL_WITHOUT_TEXT,
	TYPE_WITHOUT_LEVEL,
	ADVANCE_INVOICES,
)


IDENTITY_FINDINGS = {
	identity_source.ABSENT: IDENTITY_ABSENT,
	identity_source.TOO_OLD: IDENTITY_TOO_OLD,
	identity_source.NOT_SET_UP: IDENTITY_NOT_SET_UP,
}

# Whether the tax templates carry the classification of Steuerbote, or why not.
AVAILABLE = "available"
APP_MISSING = "app missing"
FIELDS_MISSING = "fields missing"


@dataclass(frozen=True, slots=True)
class Company:
	name: str
	has_settings: bool
	blank_paper: bool = True
	logo: bool = False
	address: bool = False
	registered_office: bool = False
	register: bool = False
	management: bool = False
	vat_id: bool = False
	tax_number: bool = False
	bank_accounts: int = 0
	unmapped_sales: tuple[str, ...] = ()
	unmapped_purchase: tuple[str, ...] = ()
	classification: str = AVAILABLE
	# Whether ERP-Germany keeps the legal and tax identity Briefbote reads (briefbote/setup/identity_source.py).
	identity: str = identity_source.READY
	# A Steuernummer of the earlier settings that ERP-Germany does not hold yet.
	left_tax_number: str = ""
	# The other particulars of the earlier settings ERP-Germany does not hold yet: text of the finding and value.
	left_particulars: tuple[tuple[str, str], ...] = ()
	# The day and the app of a small-business status that is unknown for today; empty where it is known.
	small_business_unknown: tuple[str, ...] = ()
	logo_readable: bool = True
	return_address_fits: bool = True
	# Each block of the footer that needs more than four lines: its name, its lines and the language of the printouts.
	foot_overflows: tuple[tuple[str, str, str], ...] = ()
	advance_invoices: bool = False
	# Whether Forderungsbote is installed and speaks the interface Briefbote reads (briefbote/setup/owner.py), and
	# the Dunning Types of the company whose letters claim nothing.
	receivables: str = owner.READY
	levels_without_text: tuple[str, ...] = ()
	types_without_level: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Finding:
	level: str
	text: str
	values: tuple[str, ...]


def findings(company: Company) -> list[Finding]:
	if not company.has_settings:
		return [Finding(ERROR, NO_SETTINGS, (company.name,))]
	found = []
	if not company.address:
		found.append(Finding(ERROR, NO_ADDRESS, ()))
	if not (company.vat_id or company.tax_number):
		found.append(Finding(ERROR, NO_TAX_ID, ()))
	if company.identity != identity_source.READY:
		found.append(Finding(ERROR, IDENTITY_FINDINGS[company.identity], ()))
	elif company.blank_paper:
		if not company.registered_office:
			found.append(Finding(WARNING, NO_REGISTERED_OFFICE, ()))
		if not company.register:
			found.append(Finding(WARNING, NO_REGISTER, ()))
		if not company.management:
			found.append(Finding(WARNING, NO_MANAGEMENT, ()))
	if company.left_tax_number:
		found.append(Finding(WARNING, LEFT_TAX_NUMBER, (company.left_tax_number,)))
	found += [Finding(WARNING, text, (value,)) for text, value in company.left_particulars]
	if not company.bank_accounts:
		found.append(Finding(WARNING, NO_BANK, ()))
	if company.blank_paper and not company.logo:
		found.append(Finding(INFO, NO_LOGO, ()))
	if company.blank_paper and company.logo and not company.logo_readable:
		found.append(Finding(WARNING, LOGO_UNREADABLE, ()))
	if not company.return_address_fits:
		found.append(Finding(WARNING, RETURN_ADDRESS_TOO_LONG, ()))
	if company.blank_paper:
		found += [Finding(WARNING, FOOT_TOO_LONG, overflow) for overflow in company.foot_overflows]
	if company.small_business_unknown:
		found.append(Finding(WARNING, SMALL_BUSINESS_UNKNOWN, company.small_business_unknown))
	if company.classification == APP_MISSING:
		found.append(Finding(WARNING, NO_CLASSIFICATION, ()))
	elif company.classification == FIELDS_MISSING:
		found.append(Finding(ERROR, CLASSIFICATION_FIELDS_MISSING, ()))
	else:
		found += [Finding(WARNING, UNMAPPED_SALES, (name,)) for name in company.unmapped_sales]
		found += [Finding(INFO, UNMAPPED_PURCHASE, (name,)) for name in company.unmapped_purchase]
	if company.receivables == owner.ABSENT:
		found.append(Finding(INFO, NO_RECEIVABLES, ()))
	elif company.receivables == owner.TOO_OLD:
		found.append(Finding(ERROR, RECEIVABLES_TOO_OLD, ()))
	found += [Finding(WARNING, LEVEL_WITHOUT_TEXT, (name,)) for name in company.levels_without_text]
	found += [Finding(INFO, TYPE_WITHOUT_LEVEL, (name,)) for name in company.types_without_level]
	if company.advance_invoices:
		found.append(Finding(INFO, ADVANCE_INVOICES, ()))
	return found
