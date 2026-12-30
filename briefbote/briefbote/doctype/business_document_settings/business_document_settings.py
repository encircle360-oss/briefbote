import frappe
from frappe import _
from frappe.model.document import Document


class BusinessDocumentSettings(Document):
	def validate(self):
		self.validate_bank_accounts()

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
