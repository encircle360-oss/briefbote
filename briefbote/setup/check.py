"""What a company lacks for its printouts, for the whitelisted check of the Einstellungen Geschäftspost
(briefbote/briefbote/setup.py): the settings themselves, the particulars a business letter and an invoice must carry
(§ 14 Abs. 4 Satz 1 Nr. 1 and 2 UStG, § 35a GmbHG and its siblings, docs/geschaeftsbrief.md), a bank account for the
payment request, a logo, a font of the company or an image of its letter paper that cannot be used, and the tax
templates without a tax case. What the app cannot see, it says: the content of a letter paper image.

An error makes printouts that lack a mandatory particular; a warning, printouts that lack what most companies need or
must state by their legal form, which the check cannot know; a note, something to look at.
"""

from dataclasses import dataclass

from briefbote.layout import font, paper

ERROR = "error"
WARNING = "warning"
INFO = "info"

NO_SETTINGS = (
	"{0} has no Einstellungen Geschäftspost; its printouts use the defaults and lack its particulars."
)
NO_ADDRESS = "The company has no address for the return address and the footer."
NO_TAX_ID = "The company has neither a VAT ID nor a tax number, one of which every invoice must state."
NO_REGISTERED_OFFICE = "The registered office is missing."
NO_REGISTER = "Register court and register number are missing."
NO_MANAGEMENT = "Neither managing directors nor an executive board are named."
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
FONT_NO_FILE = "The company font is chosen, but “{0}” holds no file; the printouts use Inter."
FONT_TOO_LARGE = (
	"The file in “{0}” is larger than 1 MB, more than a printout can carry; the printouts use Inter."
)
FONT_NO_FONT = (
	"The file in “{0}” is no TrueType or OpenType font (.ttf, .otf); web fonts (WOFF) and collections are not read. "
	"The printouts use Inter."
)
FONT_LACKS = "The font in “{0}” lacks characters the printouts need: {1} The printouts use Inter."
FONT_DIGITS = (
	"The digits of the font in “{0}” differ in width: amounts end at the same edge, but their digits do not stand one "
	"under the other. Use a cut of the font whose digits are tabular by default."
)
FONT_RESTRICTED = (
	"The font in “{0}” says that it must not be embedded (OS/2 fsType), and every PDF embeds it. Check the licence "
	"of the font."
)
PAPER_NO_FILE = "The letter paper image is chosen, but “{0}” holds no file."
PAPER_TOO_LARGE = (
	"The file in “{0}” is larger than 512 kB, more than every page of a printout can carry; the printouts do not "
	"use it."
)
PAPER_NO_IMAGE = (
	"The file in “{0}” is no PNG, JPEG or SVG with a size of its own; the printouts do not use it."
)
PAPER_LOADS = (
	"The SVG in “{0}” refers to other files or carries a script, and a printout loads nothing; the printouts do not "
	"use it. Export it with its images embedded and its text converted to paths."
)
PAPER_BLANK = (
	"Without an image for the first page the printouts print the letterhead and the footer of the app, as on blank "
	"paper."
)
PAPER_PROPORTIONS = (
	"The image in “{0}” does not have the proportions of an A4 sheet (210 mm by 297 mm); the printouts stretch it to "
	"the sheet."
)
PAPER_FOOTER_ON = (
	"The printouts paint the letter paper image behind every page and print the footer of the app on it. The app "
	"cannot see what the image shows: where the image carries the particulars of the company itself, switch off "
	"“{0}”."
)
PAPER_FOOTER_OFF = (
	"“{0}” is switched off: the letter paper image has to show the particulars a business letter must state by law. "
	"The app cannot see what the image shows; check a printout."
)
PAPER_PROBLEMS = {
	paper.NO_FILE: PAPER_NO_FILE,
	paper.TOO_LARGE: PAPER_TOO_LARGE,
	paper.NO_IMAGE: PAPER_NO_IMAGE,
	paper.LOADS: PAPER_LOADS,
}
FONT_PROBLEMS = {
	font.NO_FILE: FONT_NO_FILE,
	font.TOO_LARGE: FONT_TOO_LARGE,
	font.NO_FONT: FONT_NO_FONT,
	font.LACKS: FONT_LACKS,
}
UNMAPPED_SALES = "The sales tax template {0} has no tax case; its invoices print as taxable in Germany."
UNMAPPED_PURCHASE = (
	"The purchase tax template {0} has no tax case; its Gutschriften print as taxable in Germany."
)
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
	FONT_NO_FILE,
	FONT_TOO_LARGE,
	FONT_NO_FONT,
	FONT_LACKS,
	FONT_DIGITS,
	FONT_RESTRICTED,
	PAPER_NO_FILE,
	PAPER_TOO_LARGE,
	PAPER_NO_IMAGE,
	PAPER_LOADS,
	PAPER_BLANK,
	PAPER_PROPORTIONS,
	PAPER_FOOTER_ON,
	PAPER_FOOTER_OFF,
	UNMAPPED_SALES,
	UNMAPPED_PURCHASE,
	ADVANCE_INVOICES,
)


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
	logo_readable: bool = True
	return_address_fits: bool = True
	# Each block of the footer that needs more than four lines: its name, its lines and the language of the printouts.
	foot_overflows: tuple[tuple[str, str, str], ...] = ()
	advance_invoices: bool = False
	# The files of the font of the company, regular then bold, each under the label of its field in the words of the
	# user and as briefbote/layout/font.py judges it; none where another font is chosen.
	font_files: tuple[tuple[str, font.Judged], ...] = ()
	# The images of the letter paper, that of the first page and that of the following pages, each under the label of
	# its field and as briefbote/layout/paper.py judges it; none where the paper is blank or pre-printed.
	paper_images: tuple[tuple[str, paper.Judged], ...] = ()
	# Whether the app prints its footer on the letter paper image, and the label of the setting that says so.
	paper_footer: bool = True
	paper_footer_label: str = ""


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
	# The app prints its letterhead on blank paper and where the image of the first page cannot be used; its footer
	# there and on a letter paper image, unless the settings switch it off.
	image = bool(company.paper_images) and company.paper_images[0][1].usable
	letterhead = company.blank_paper or (bool(company.paper_images) and not image)
	footer = letterhead or (image and company.paper_footer)
	if footer:
		if not company.registered_office:
			found.append(Finding(WARNING, NO_REGISTERED_OFFICE, ()))
		if not company.register:
			found.append(Finding(WARNING, NO_REGISTER, ()))
		if not company.management:
			found.append(Finding(WARNING, NO_MANAGEMENT, ()))
	if not company.bank_accounts:
		found.append(Finding(WARNING, NO_BANK, ()))
	if letterhead and not company.logo:
		found.append(Finding(INFO, NO_LOGO, ()))
	if letterhead and company.logo and not company.logo_readable:
		found.append(Finding(WARNING, LOGO_UNREADABLE, ()))
	if not company.return_address_fits:
		found.append(Finding(WARNING, RETURN_ADDRESS_TOO_LONG, ()))
	if footer:
		found += [Finding(WARNING, FOOT_TOO_LONG, overflow) for overflow in company.foot_overflows]
	found += _paper(company, image)
	found += _font(company.font_files)
	found += [Finding(WARNING, UNMAPPED_SALES, (name,)) for name in company.unmapped_sales]
	found += [Finding(INFO, UNMAPPED_PURCHASE, (name,)) for name in company.unmapped_purchase]
	if company.advance_invoices:
		found.append(Finding(INFO, ADVANCE_INVOICES, ()))
	return found


def _font(files: tuple[tuple[str, font.Judged], ...]) -> list[Finding]:
	"""What keeps the printouts from the font of the company, file by file; for a font they use, digits of different
	widths, which no PDF generator replaces alike (docs/architektur.md), and a file that forbids embedding."""
	unusable = [
		Finding(
			WARNING,
			FONT_PROBLEMS[judged.problem],
			(label, " ".join(judged.font.missing)) if judged.problem == font.LACKS else (label,),
		)
		for label, judged in files
		if not judged.usable
	]
	if unusable:
		return unusable
	found = [Finding(WARNING, FONT_DIGITS, (label,)) for label, judged in files if not judged.font.tabular]
	return found + [
		Finding(WARNING, FONT_RESTRICTED, (label,)) for label, judged in files if judged.font.restricted
	]


def _paper(company: Company, image: bool) -> list[Finding]:
	"""The image of the letter paper that cannot be used, file by file, one image for every page being none; an
	image the printouts stretch; and what no check can see: whether the image and the footer of the app go together."""
	found = [
		Finding(WARNING, PAPER_PROBLEMS[judged.problem], (label,))
		for index, (label, judged) in enumerate(company.paper_images)
		if not judged.usable and (index == 0 or (image and judged.problem != paper.NO_FILE))
	]
	if not company.paper_images:
		return found
	if not image:
		return [*found, Finding(WARNING, PAPER_BLANK, ())]
	found += [
		Finding(WARNING, PAPER_PROPORTIONS, (label,))
		for label, judged in company.paper_images
		if judged.usable and not judged.fits
	]
	if company.paper_footer:
		return [*found, Finding(INFO, PAPER_FOOTER_ON, (company.paper_footer_label,))]
	return [*found, Finding(WARNING, PAPER_FOOTER_OFF, (company.paper_footer_label,))]
