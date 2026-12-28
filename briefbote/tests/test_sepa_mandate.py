"""The SEPA mandates of the customers and the creditor identifier of the Einstellungen Geschäftspost on a site: what
they accept, and who may read a mandate."""

import frappe
from frappe.tests import IntegrationTestCase

from briefbote.invoice import sepa
from briefbote.tests import print_documents as documents
from briefbote.tests import sepa_mandates as mandates
from briefbote.tests import users

SETTINGS = "Business Document Settings"
OTHER_CUSTOMER = "Beispiel Bau GmbH"


class SepaMandateTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def setUp(self):
		mandates.remove_mandates()
		self.addCleanup(mandates.remove_mandates)

	def test_a_mandate_keeps_company_customer_reference_scheme_and_the_iban_of_its_account(self):
		account = mandates.customer_bank_account()
		saved = mandates.mandate(bank_account=account, scheme=sepa.B2B).insert()
		self.assertEqual(
			(saved.company, saved.customer, saved.mandate_reference, saved.scheme, saved.iban),
			(documents.COMPANY, mandates.CUSTOMER, mandates.REFERENCE, sepa.B2B, mandates.CUSTOMER_IBAN),
		)

	def test_the_scheme_is_core_unless_chosen(self):
		mandate = mandates.mandate()
		mandate.scheme = None
		self.assertEqual(mandate.insert().scheme, sepa.CORE)

	def test_company_customer_and_reference_are_required(self):
		for field in ("company", "customer", "mandate_reference"):
			with self.subTest(field=field):
				mandate = mandates.mandate()
				mandate.set(field, None)
				self.assertRaises(frappe.MandatoryError, mandate.insert)

	def test_a_reference_outside_the_rule_of_sepa_is_refused(self):
		for reference in ("X" * 36, "MDT_1", "/MDT1", "MDT//1"):
			with self.subTest(reference=reference):
				self.assertRaises(frappe.ValidationError, mandates.mandate(reference).insert)

	def test_a_reference_is_unique_per_company(self):
		mandates.mandate().insert()
		self.assertRaises(
			frappe.ValidationError, mandates.mandate(customer=OTHER_CUSTOMER, disabled=1).insert
		)
		self.assertRaises(
			frappe.ValidationError,
			mandates.mandate(mandates.REFERENCE.lower(), customer=OTHER_CUSTOMER).insert,
		)
		mandates.mandate(company=documents.LONG_COMPANY).insert()

	def test_a_customer_may_give_a_company_several_enabled_mandates(self):
		"""One per contract or per account, a core and a B2B mandate side by side."""
		mandates.mandate().insert()
		mandates.mandate("MDT-2026-0002", scheme=sepa.B2B).insert()
		mandates.mandate("MDT-2026-0003").insert()
		self.assertEqual(
			frappe.db.count(
				mandates.DOCTYPE,
				{"company": documents.COMPANY, "customer": mandates.CUSTOMER, "disabled": 0},
			),
			3,
		)

	def test_a_customer_has_at_most_one_default_among_the_enabled_mandates_of_a_company(self):
		mandates.mandate(is_default=1).insert()
		self.assertRaises(frappe.ValidationError, mandates.mandate("MDT-2026-0002", is_default=1).insert)
		mandates.mandate("MDT-2026-0003", is_default=1, disabled=1).insert()
		mandates.mandate("MDT-2026-0004", is_default=1, company=documents.LONG_COMPANY).insert()
		mandates.mandate("MDT-2026-0005", is_default=1, customer=OTHER_CUSTOMER).insert()

	def test_enabling_a_second_default_is_refused(self):
		mandates.mandate(is_default=1).insert()
		second = mandates.mandate("MDT-2026-0002", is_default=1, disabled=1).insert()
		second.disabled = 0
		self.assertRaises(frappe.ValidationError, second.save)

	def test_the_default_moves_when_the_first_gives_it_up(self):
		first = mandates.mandate(is_default=1).insert()
		first.is_default = 0
		first.save()
		mandates.mandate("MDT-2026-0002", is_default=1).insert()

	def test_the_account_must_be_one_of_the_customer(self):
		other = mandates.customer_bank_account(OTHER_CUSTOMER, "DE75512108001245126199")
		self.assertRaises(frappe.ValidationError, mandates.mandate(bank_account=other).insert)
		company_account = frappe.db.get_value(
			"Bank Account", {"company": documents.COMPANY, "is_company_account": 1}
		)
		self.assertRaises(frappe.ValidationError, mandates.mandate(bank_account=company_account).insert)

	def test_a_user_limited_to_one_company_reads_only_its_mandates(self):
		own = mandates.mandate().insert()
		other = mandates.mandate(company=documents.LONG_COMPANY).insert()
		user = users.restricted_to(documents.COMPANY)
		self.assertTrue(frappe.has_permission(mandates.DOCTYPE, "read", doc=own, user=user))
		self.assertFalse(frappe.has_permission(mandates.DOCTYPE, "read", doc=other, user=user))


class CreditorIdentifierSettingTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()

	def setUp(self):
		before = frappe.db.get_value(SETTINGS, documents.COMPANY, "creditor_identifier")
		self.addCleanup(frappe.db.set_value, SETTINGS, documents.COMPANY, "creditor_identifier", before)

	def save(self, value: str | None):
		settings = frappe.get_doc(SETTINGS, documents.COMPANY)
		settings.creditor_identifier = value
		settings.save()
		return settings

	def test_a_valid_identifier_is_kept_without_spaces_in_capitals(self):
		self.assertEqual(
			self.save("de98 zzz0 9999 9999 99").creditor_identifier, mandates.CREDITOR_IDENTIFIER
		)

	def test_an_identifier_with_wrong_check_digits_is_refused(self):
		self.assertRaises(frappe.ValidationError, self.save, "DE97ZZZ09999999999")

	def test_no_identifier_is_allowed(self):
		self.assertFalse(self.save(None).creditor_identifier)
