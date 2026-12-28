"""A SEPA mandate a customer has given a company: what an invoice of the company to the customer names when it
announces a SEPA direct debit, and what its e-invoice carries (briefbote/briefbote/direct_debit.py)."""

import frappe
from frappe import _
from frappe.model.document import Document

from briefbote.invoice import sepa


class SEPAMandate(Document):
	def validate(self):
		self.mandate_reference = (self.mandate_reference or "").strip()
		self.validate_reference()
		self.validate_bank_account()
		self.validate_single_default()

	def others(self, **filters) -> str | None:
		return frappe.db.exists(
			"SEPA Mandate", {"company": self.company, "name": ("!=", self.name or ""), **filters}
		)

	def validate_reference(self):
		"""The rule of SEPA for a mandate reference (briefbote/invoice/sepa.py); banks compare references without
		regard to case, and the database compares them so too. A missing reference is left to the check of the
		mandatory fields, which Frappe runs after validate."""
		if not self.mandate_reference:
			return
		if not sepa.mandate_reference_valid(self.mandate_reference):
			frappe.throw(
				_(
					"The mandate reference {0} does not follow the rule of SEPA: at most 35 characters, letters, "
					"digits, spaces and / - ? : ( ) . , ' +, neither beginning nor ending with / and without //."
				).format(self.mandate_reference)
			)
		other = self.others(mandate_reference=self.mandate_reference)
		if other:
			frappe.throw(
				_("{0} already has the mandate reference {1}.").format(other, self.mandate_reference)
			)

	def validate_bank_account(self):
		"""The debited account is an account of the customer."""
		if not self.bank_account:
			return
		party = frappe.db.get_value("Bank Account", self.bank_account, ["party_type", "party"], as_dict=True)
		if not party or party.party_type != "Customer" or party.party != self.customer:
			frappe.throw(_("{0} is no bank account of {1}.").format(self.bank_account, self.customer))

	def validate_single_default(self):
		"""Of several enabled mandates of a customer for the company, an invoice that names none gets the default
		(briefbote/briefbote/direct_debit.py); two defaults would leave it to chance. The second is refused, as the
		settings refuse a row that is there twice."""
		if self.disabled or not self.is_default:
			return
		other = self.others(customer=self.customer, disabled=0, is_default=1)
		if other:
			frappe.throw(
				_("{0} already has the default mandate {1} for {2}; take the mark off it first.").format(
					self.customer, other, self.company
				)
			)
