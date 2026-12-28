import frappe
from frappe import _
from frappe.model.document import Document

from briefbote.dunning import interest
from briefbote.invoice import sepa


def seed_base_rates(settings) -> None:
	"""The base rates the Bundesbank has published, for settings that have none; the company confirms each new one."""
	if not settings.get("base_rates"):
		for row in interest.PUBLISHED:
			settings.append("base_rates", {"valid_from": row.valid_from, "rate": row.rate})


class BusinessDocumentSettings(Document):
	def before_insert(self):
		seed_base_rates(self)

	def validate(self):
		self.validate_bank_accounts()
		self.validate_tax_cases()
		self.validate_dunning()
		self.validate_creditor_identifier()

	def validate_creditor_identifier(self):
		"""Structure and check digits of a SEPA creditor identifier (briefbote/invoice/sepa.py)."""
		if not self.creditor_identifier:
			return
		self.creditor_identifier = sepa.normalized_creditor_identifier(self.creditor_identifier)
		if not sepa.creditor_identifier_valid(self.creditor_identifier):
			frappe.throw(
				_(
					"{0} is no valid SEPA creditor identifier: its structure or its check digits are wrong."
				).format(self.creditor_identifier)
			)

	def validate_dunning(self):
		for table, field in (("base_rates", "valid_from"), ("dunning_levels", "level")):
			seen = set()
			for row in self.get(table):
				if row.get(field) in seen:
					frappe.throw(_("Row {0}: {1} is there twice.").format(row.idx, row.get(field)))
				seen.add(row.get(field))

	def validate_bank_accounts(self):
		"""The footer and the payment request print only accounts of the company itself."""
		for row in self.bank_accounts:
			account = frappe.db.get_value(
				"Bank Account", row.bank_account, ["company", "is_company_account"], as_dict=True
			)
			if not account or not account.is_company_account or account.company != self.company:
				frappe.throw(
					_("Row {0}: {1} is no bank account of {2}.").format(
						row.idx, row.bank_account, self.company
					)
				)

	def validate_tax_cases(self):
		seen = set()
		for row in self.tax_cases:
			if row.taxes_and_charges in seen:
				frappe.throw(_("Row {0}: {1} has a tax case already.").format(row.idx, row.taxes_and_charges))
			seen.add(row.taxes_and_charges)
			self.validate_template_company(row, "Sales Taxes and Charges Template", row.taxes_and_charges)
		for row in self.purchase_tax_cases:
			self.validate_template_company(
				row, "Purchase Taxes and Charges Template", row.purchase_taxes_and_charges
			)

	def validate_template_company(self, row, doctype: str, template: str):
		"""The printouts read the tax case of a template only for documents of the company itself."""
		if frappe.db.get_value(doctype, template, "company") != self.company:
			frappe.throw(_("Row {0}: {1} is no template of {2}.").format(row.idx, template, self.company))
