"""The entry of Briefbote on the rail of ERPNext on a site that bench migrate brings to the current dock."""

import frappe
from frappe.modules.import_file import import_file_by_path
from frappe.tests import IntegrationTestCase

DOCK = "briefbote"
SHELL = "Briefbote"
# The rail of ERPNext names the entry of Briefbote after the app, not after its workspace.
RAIL_ENTRY = "Briefbote"
# The dock as sites installed it before the entry carried the name of the app.
EARLIER_DOCK = {"modified": "2026-11-25 12:00:00.000000", "title": "Geschäftspost"}


class EarlierDockTest(IntegrationTestCase):
	"""bench migrate imports a standard file only when its modified is later than that of the record
	(import_file_by_path), so a site installed with an earlier dock keeps it until the file says it is newer."""

	def test_migrate_renames_the_entry_of_a_site_installed_with_the_label_geschaeftspost(self):
		(row,) = frappe.get_doc("Dock", DOCK).items
		frappe.db.set_value("Dock Item", row.name, "title", EARLIER_DOCK["title"], update_modified=False)
		frappe.db.set_value("Dock", DOCK, "modified", EARLIER_DOCK["modified"], update_modified=False)

		import_file_by_path(
			frappe.get_app_path("briefbote", "dock", DOCK, f"{DOCK}.json"), ignore_version=True
		)

		entries = [(row.link_type, row.link_to, row.title) for row in frappe.get_doc("Dock", DOCK).items]
		self.assertEqual(entries, [("Sidebar", SHELL, RAIL_ENTRY)])
		self.assertEqual(
			frappe.get_all("Dock", filters={"app": "briefbote", "standard": 1}, pluck="name"), [DOCK]
		)
