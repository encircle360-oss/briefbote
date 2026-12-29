"""What an outgoing invoice says beyond its positions: which kind of document it is, which notices its tax case needs
and when the service was rendered. The tax case is not Briefbote's: Steuerbote classifies each tax template and
stores the VAT category and the key of the notice on it, which Briefbote reads by name (briefbote/briefbote/tax_cases.py). The texts are the English source; the print format gives them in the language of
the document (briefbote/translations/de.csv). docs/rechnung.md names each source and what it says.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class Kind(StrEnum):
	"""The kinds of document a Sales Invoice prints as.

	A return against an invoice corrects that invoice by a document that refers to it specifically and unambiguously
	(§ 31 Abs. 5 UStDV, UStAE 14.11 Abs. 1): a cancellation where it reverses the whole invoice, a correction
	otherwise. A return without an invoice is a commercial credit, such as a bonus or a goodwill reduction of the
	price. None of them is a Gutschrift in the sense of § 14 Abs. 2 Satz 5 UStG, which only the recipient of a supply
	issues (UStAE 14.3 Abs. 2 Satz 5), so none is titled with that word alone.
	"""

	INVOICE = "invoice"
	CANCELLATION = "cancellation"
	CORRECTION = "correction"
	CREDIT = "credit"


TITLES = {
	Kind.INVOICE: "Invoice",
	Kind.CANCELLATION: "Cancellation Invoice",
	Kind.CORRECTION: "Invoice Correction",
	Kind.CREDIT: "Commercial Credit Note",
}

# Amounts that differ by less than this are the same, as the rounding of ERPNext leaves them.
CENT = Decimal("0.005")


def kind_of(
	is_return: bool, return_against: str, grand_total: Decimal, original_total: Decimal | None
) -> Kind:
	if not is_return:
		return Kind.INVOICE
	if not return_against:
		return Kind.CREDIT
	if original_total is not None and abs(original_total + grand_total) < CENT:
		return Kind.CANCELLATION
	return Kind.CORRECTION


class Notice(StrEnum):
	"""The keys of the legal notices that the classification of a tax template gives (steuerbote_tax_notice, from the
	catalogue of tax cases of Steuerbote); the wording of each is Briefbote's."""

	SMALL_BUSINESS = "small-business"
	REVERSE_CHARGE = "reverse-charge"
	INTRA_COMMUNITY_SUPPLY = "intra-community-supply"
	EXPORT = "export"
	EU_SERVICE = "eu-service"
	NON_EU_SERVICE = "non-eu-service"
	EXEMPT = "exempt"


# The VAT categories of EN 16931 (UNTDID 5305) under which the supplier charges German tax on the document: the
# standard rates and the zero rate of § 12 Abs. 3 UStG, whose rate the invoice prints.
TAXED_CATEGORIES = frozenset({"S", "Z"})


@dataclass(frozen=True, slots=True)
class TaxCase:
	"""The tax case of a document as the classification of its tax template gives it: the VAT category of EN 16931
	(steuerbote_vat_category) and the key of the notice (steuerbote_tax_notice). A template without classification,
	or a site without the app that classifies, gives UNCLASSIFIED: the document prints the tax it books and no notice
	of a tax case."""

	category: str = ""
	notice: str = ""

	@property
	def notice_key(self) -> Notice | None:
		"""The notice, None for no key or one Briefbote has no wording for."""
		return Notice(self.notice) if self.notice in _KEYS else None


_KEYS = frozenset(notice.value for notice in Notice)
UNCLASSIFIED = TaxCase()


# § 4 Nr. 1 Buchst. b, § 6a UStG; the notice of § 14 Abs. 4 Satz 1 Nr. 8 UStG, UStAE 14a.1 Abs. 4.
INTRA_COMMUNITY_SUPPLY = (
	"Tax-exempt intra-Community supply (Section 4 No. 1(b) in conjunction with Section 6a UStG)."
)
# § 14a Abs. 1 UStG: „Steuerschuldnerschaft des Leistungsempfängers“, or „Reverse charge“ of Art. 226 Nr. 11a of the
# VAT Directive (UStAE 14a.1 Abs. 2 Satz 3, Abs. 6 Satz 2).
EU_SERVICE = "Reverse charge: the recipient of the service is liable for the tax. The service is not taxable in Germany (Section 3a(2) UStG)."
# § 13b Abs. 2, 5, § 14a Abs. 5 UStG; without the notice the recipient still owes the tax, a tax shown is owed by the
# supplier under § 14c Abs. 1 UStG (UStAE 13b.14 Abs. 1).
REVERSE_CHARGE = "Reverse charge: the recipient of the service is liable for the tax (Section 13b UStG)."
# § 4 Nr. 1 Buchst. a, § 6 UStG; the notice of § 14 Abs. 4 Satz 1 Nr. 8 UStG, UStAE 14.5 Abs. 20.
EXPORT = "Tax-exempt export delivery (Section 4 No. 1(a) in conjunction with Section 6 UStG)."
# No law asks for a notice where the place of the service lies outside the EU (UStAE 14.1 Abs. 20); the notice says
# why the invoice shows no tax, and calls the service not taxable, never tax-exempt.
NON_EU_SERVICE = "Not taxable in Germany: the place of the service lies outside the EU (Section 3a(2) UStG)."
# § 14 Abs. 4 Satz 1 Nr. 8 UStG: a notice that an exemption applies; its reason in plain words (UStAE 14.5 Abs. 20).
EXEMPT = "Tax-exempt supply: {0}"
# § 19 Abs. 1 UStG, § 34a Satz 1 Nr. 5 UStDV, UStAE 14.7a Abs. 1.
SMALL_BUSINESS = "No VAT is charged: tax exemption for small businesses under Section 19 UStG."
# UStAE 14c.1 Abs. 3 Satz 4: the word alone does not make a commercial credit a Gutschrift of § 14 Abs. 2 Satz 5 UStG;
# the notice says what it is.
COMMERCIAL_CREDIT = "This credit note reduces the consideration for earlier supplies or services (Section 17 UStG). It is not a self-billing invoice under Section 14(2) sentence 5 UStG."

_CASE_NOTICES = {
	Notice.INTRA_COMMUNITY_SUPPLY: INTRA_COMMUNITY_SUPPLY,
	Notice.EU_SERVICE: EU_SERVICE,
	Notice.REVERSE_CHARGE: REVERSE_CHARGE,
	Notice.EXPORT: EXPORT,
	Notice.NON_EU_SERVICE: NON_EU_SERVICE,
}


def needs_both_vat_ids(tax_case: TaxCase, small_business: bool) -> bool:
	"""§ 14a Abs. 1 Satz 3 and Abs. 3 Satz 2 UStG; § 19 Abs. 1 Satz 2 UStG lifts both for a small business."""
	return not small_business and tax_case.notice_key in {Notice.INTRA_COMMUNITY_SUPPLY, Notice.EU_SERVICE}


def charges_tax(tax_case: TaxCase, small_business: bool) -> bool:
	"""Whether the document shows German tax: not for a small business, and only in a taxed category or without
	classification."""
	return not small_business and (not tax_case.category or tax_case.category in TAXED_CATEGORIES)


type Text = tuple[str, tuple[str, ...]]


def notices(
	kind: Kind, tax_case: TaxCase, small_business: bool = False, exemption_reason: str = ""
) -> list[Text]:
	"""The notices of the invoice, each a text with the values it names."""
	found: list[Text] = [(COMMERCIAL_CREDIT, ())] if kind is Kind.CREDIT else []
	key = tax_case.notice_key
	if small_business or key is Notice.SMALL_BUSINESS:
		return [*found, (SMALL_BUSINESS, ())]
	if key is Notice.EXEMPT:
		return [*found, (EXEMPT, (exemption_reason,))] if exemption_reason else found
	if key in _CASE_NOTICES:
		found.append((_CASE_NOTICES[key], ()))
	return found


SERVICE_PERIOD = "Service Period"
SERVICE_DATE = "Service Date"
DELIVERY_DATE = "Delivery Date"
DELIVERY_PERIOD = "Delivery Period"


def service(
	posting_date: date,
	from_date: date | None = None,
	to_date: date | None = None,
	item_periods: list[tuple[date | None, date | None]] | tuple = (),
	delivery_dates: list[date] | tuple = (),
) -> tuple[str, tuple[date, ...]]:
	"""The time of the supply or service (§ 14 Abs. 4 Satz 1 Nr. 6 UStG), always as a date or a period: the period
	of the invoice, else the span of the periods of its items, else the day or days of its deliveries, else the day of
	the invoice. UStAE 14.5 Abs. 16 asks for the date even where it is the day of the invoice."""
	if from_date and to_date:
		return SERVICE_PERIOD, (from_date, to_date)
	periods = [(start, end) for start, end in item_periods if start and end]
	if periods:
		return SERVICE_PERIOD, (min(start for start, _ in periods), max(end for _, end in periods))
	days = sorted(set(delivery_dates))
	if len(days) == 1:
		return DELIVERY_DATE, (days[0],)
	if days:
		return DELIVERY_PERIOD, (days[0], days[-1])
	return SERVICE_DATE, (posting_date,)


# § 286 Abs. 3 Satz 1 BGB: a debtor of a payment defaults 30 days after the due date and the receipt of the invoice,
# a consumer only where the invoice points this out.
CONSUMER_DEFAULT = "If you do not pay within 30 days of the due date and receipt of this invoice, you will be in default without a reminder (Section 286(3) BGB)."


def tells_default(kind: Kind, consumer: bool, transfers: bool) -> bool:
	"""Whether an invoice points a consumer to CONSUMER_DEFAULT: only where he has an instalment to transfer himself.
	§ 286 Abs. 3 BGB addresses a payment the debtor has to make; an instalment collected by SEPA direct debit is
	collected by the creditor, so an invoice collected entirely so asks for no payment of the consumer's own."""
	return kind is Kind.INVOICE and consumer and transfers
