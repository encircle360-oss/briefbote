"""A desk user limited to one company of the site by a User Permission on Company, as a site with several companies
sets one up, for the tests of what such a user may read. The name is invented."""

import hashlib

import frappe

ROLES = ("Accounts Manager", "Accounts User")


def restricted_to(company: str) -> str:
	"""The user that may read only this company, created on the first call."""
	email = f"buchhaltung-{hashlib.sha256(company.encode()).hexdigest()[:8]}@beispiel.example"
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Buchhaltung",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in ROLES],
			}
		)
		user.insert(ignore_permissions=True)
	if not frappe.db.exists("User Permission", {"user": email, "allow": "Company", "for_value": company}):
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": email,
				"allow": "Company",
				"for_value": company,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
	return email
