"""The SEPA direct debit in the e-invoice of an invoice the company collects as a whole: the hook that eu_einvoice
calls after building its document (after_einvoice_generation), first on a document of drafthorse, the library of
eu_einvoice, where the site has it, then through eu_einvoice itself, validated by its own rules. CI runs the module
again after installing eu_einvoice; without it the tests that need it skip."""

import unittest
from xml.etree import ElementTree

import frappe

from briefbote.briefbote import direct_debit
from briefbote.invoice import sepa
from briefbote.tests import print_documents as documents
from briefbote.tests import sepa_mandates as mandates
from briefbote.tests.test_direct_debit_printing import DEBIT, IDENTIFIER_SETTING, DirectDebitCase

RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"
COMPANY_IBAN = "DE02120300000000202051"


def drafthorse_document(payee_iban: str = COMPANY_IBAN):
	"""A document as eu_einvoice writes it for an invoice of two instalments: a transfer to the account of the
	company (BG-16, BG-17) and a term for each instalment (BT-20)."""
	from drafthorse.models.document import Document
	from drafthorse.models.payment import PaymentMeans, PaymentTerms

	document = Document()
	means = PaymentMeans()
	means.type_code = "58"
	means.payee_account.iban = payee_iban
	means.payee_account.account_name = documents.COMPANY
	means.payee_institution.bic = "BSPLDEB1XXX"
	document.trade.settlement.payment_means.add(means)
	for _ in range(2):
		document.trade.settlement.terms.add(PaymentTerms())
	return document


def settlement_xml(document) -> ElementTree.Element:
	return ElementTree.fromstring(ElementTree.tostring(document.trade.settlement.to_etree()))


class EInvoiceDebitCase(DirectDebitCase):
	def setUp(self):
		mandates.remove_mandates()
		self.addCleanup(mandates.remove_mandates)
		self.set_setting(DEBIT)
		self.set_setting(mandates.CREDITOR_IDENTIFIER, field=IDENTIFIER_SETTING)
		self.account = mandates.customer_bank_account()
		self.mandate = mandates.mandate(bank_account=self.account).insert()

	def invoice(self, template: str | None, name: str | None = None):
		"""The invoice naming the mandate of the test, where there is one."""
		doc = super().invoice(template) if name is None else super().invoice(template, name)
		doc.sepa_mandate = self.mandate.name if self.mandate else None
		return doc


class DrafthorseDebitTest(EInvoiceDebitCase):
	@classmethod
	def setUpClass(cls):
		try:
			import drafthorse  # noqa: F401
		except ImportError:
			raise unittest.SkipTest("drafthorse comes with eu_einvoice, which this bench lacks") from None
		super().setUpClass()

	def written(self, template: str | None):
		document = drafthorse_document()
		direct_debit.write_einvoice_debit(self.invoice(template), "after_einvoice_generation", document)
		return settlement_xml(document)

	def test_a_debited_invoice_carries_code_59_mandate_identifier_and_the_debited_account(self):
		settlement = self.written("Muster Lastschrift in Raten")
		self.assertEqual(settlement.findtext(f"{RAM}CreditorReferenceID"), mandates.CREDITOR_IDENTIFIER)
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), mandates.CUSTOMER_IBAN
		)
		self.assertIsNone(means.find(f"{RAM}PayeePartyCreditorFinancialAccount"))
		self.assertIsNone(means.find(f"{RAM}PayeeSpecifiedCreditorFinancialInstitution"))
		self.assertEqual(
			[
				term.findtext(f"{RAM}DirectDebitMandateID")
				for term in settlement.findall(f"{RAM}SpecifiedTradePaymentTerms")
			],
			[mandates.REFERENCE, mandates.REFERENCE],
		)

	def test_a_mixed_schedule_stays_as_eu_einvoice_wrote_it(self):
		self.assert_untouched(self.written("Muster gemischt"))

	def test_without_identifier_nothing_is_written(self):
		self.set_setting(None, field=IDENTIFIER_SETTING)
		self.assert_untouched(self.written("Muster Lastschrift"))

	def test_an_invoice_that_names_no_mandate_is_left_alone(self):
		self.mandate = None
		self.assert_untouched(self.written("Muster Lastschrift"))

	def test_the_e_invoice_carries_the_mandate_the_invoice_names(self):
		self.mandate = mandates.mandate("MDT-2026-0002", scheme=sepa.B2B).insert()
		settlement = self.written("Muster Lastschrift")
		self.assertEqual(settlement.findtext(f".//{RAM}DirectDebitMandateID"), "MDT-2026-0002")
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertIsNone(means.find(f"{RAM}PayerPartyDebtorFinancialAccount"))

	def test_without_the_setting_nothing_is_written(self):
		self.set_setting(None)
		self.assert_untouched(self.written("Muster Lastschrift"))

	def assert_untouched(self, settlement: ElementTree.Element):
		self.assertIsNone(settlement.find(f"{RAM}CreditorReferenceID"))
		(means,) = settlement.findall(f"{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "58")
		self.assertEqual(means.findtext(f"{RAM}PayeePartyCreditorFinancialAccount/{RAM}IBANID"), COMPANY_IBAN)
		self.assertIsNone(settlement.find(f".//{RAM}DirectDebitMandateID"))


class EuEInvoiceDebitTest(EInvoiceDebitCase):
	"""The XML eu_einvoice generates for a debited invoice, with the hook of Briefbote in its place."""

	@classmethod
	def setUpClass(cls):
		if "eu_einvoice" not in frappe.get_installed_apps():
			raise unittest.SkipTest(
				"eu_einvoice is not installed; CI runs this module again after installing it"
			)
		super().setUpClass()

	def xml(self, template: str, profile: str) -> str:
		from eu_einvoice.european_e_invoice.einvoice import get_einvoice

		invoice = self.invoice(template)
		# The documents of the proof are written without the VAT ID of the company, which an invoice carries as
		# company_tax_id and eu_einvoice reads as the VAT identifier of the seller (BT-31).
		invoice.company_tax_id = frappe.get_cached_value("Company", invoice.company, "tax_id")
		invoice.einvoice_profile = profile
		return get_einvoice(invoice).decode()

	def errors(self, xml: str, profile: str) -> list[str]:
		from eu_einvoice.schematron import get_validation_errors
		from eu_einvoice.utils import EInvoiceProfile

		errors, _warnings = get_validation_errors(xml, EInvoiceProfile(profile))
		return errors

	def test_the_e_invoice_of_a_debited_invoice_carries_the_debit_and_passes_en_16931(self):
		xml = self.xml("Muster Lastschrift", "EN 16931")
		root = ElementTree.fromstring(xml)
		self.assertEqual(root.findtext(f".//{RAM}CreditorReferenceID"), mandates.CREDITOR_IDENTIFIER)
		(means,) = root.findall(f".//{RAM}SpecifiedTradeSettlementPaymentMeans")
		self.assertEqual(means.findtext(f"{RAM}TypeCode"), "59")
		self.assertEqual(
			means.findtext(f"{RAM}PayerPartyDebtorFinancialAccount/{RAM}IBANID"), mandates.CUSTOMER_IBAN
		)
		self.assertIsNone(means.find(f"{RAM}PayeePartyCreditorFinancialAccount"))
		self.assertEqual(root.findtext(f".//{RAM}DirectDebitMandateID"), mandates.REFERENCE)
		self.assertEqual(self.errors(xml, "EN 16931"), [])

	def test_the_xrechnung_of_a_debited_invoice_meets_the_national_rules_of_the_direct_debit(self):
		"""BR-DE-25-a/b, BR-DE-30 and BR-DE-31: a SEPA direct debit carries creditor identifier and debited account
		and no credit transfer."""
		xml = self.xml("Muster Lastschrift", "XRECHNUNG")
		self.assertEqual(
			[error for error in self.errors(xml, "XRECHNUNG") if any(rule in error for rule in DEBIT_RULES)],
			[],
		)

	def test_the_e_invoice_follows_the_mandate_the_invoice_names(self):
		mandates.mandate("MDT-2026-0002", is_default=1).insert()
		root = ElementTree.fromstring(self.xml("Muster Lastschrift", "EN 16931"))
		self.assertEqual(root.findtext(f".//{RAM}DirectDebitMandateID"), mandates.REFERENCE)

	def test_a_mixed_schedule_carries_no_debit(self):
		"""For more than one instalment eu_einvoice writes partial amounts, which only the profile EXTENDED has."""
		root = ElementTree.fromstring(self.xml("Muster gemischt", "EXTENDED"))
		self.assertIsNone(root.find(f".//{RAM}DirectDebitMandateID"))
		self.assertIsNone(root.find(f".//{RAM}CreditorReferenceID"))


DEBIT_RULES = ("BR-DE-25", "BR-DE-30", "BR-DE-31")


class DirectDebitHookTest(unittest.TestCase):
	def test_briefbote_hooks_the_debit_into_the_e_invoice_of_a_sales_invoice(self):
		from briefbote import hooks

		self.assertEqual(
			hooks.doc_events["Sales Invoice"]["after_einvoice_generation"],
			"briefbote.briefbote.direct_debit.write_einvoice_debit",
		)

	def test_briefbote_does_not_ask_for_eu_einvoice(self):
		from briefbote import hooks

		self.assertEqual(hooks.required_apps, ["frappe/erpnext"])
