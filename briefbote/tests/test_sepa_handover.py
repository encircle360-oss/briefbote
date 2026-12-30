"""The patch that hands SEPA direct debit to Forderungsbote (briefbote/patches/hand_sepa_mandates_to_forderungsbote.py)
on a site with Forderungsbote installed, as CI has it. The settings of an earlier Briefbote are given to the patch as
the rows it reads, since this site never had their columns; the site without Forderungsbote is simulated. The upgrade
of a site from the earlier Briefbote with real mandates is proven by CI (briefbote/tests/upgrade_receivables.py)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from briefbote.patches import hand_sepa_mandates_to_forderungsbote as handover
from briefbote.tests import print_documents as documents
from briefbote.tests import sepa_mandates as mandates
from briefbote.tests.test_direct_debit_printing import DEBIT, make_payment_terms


class HandoverTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		make_payment_terms()

	def setUp(self):
		self.addCleanup(frappe.db.rollback)

	def settings(self, rows: dict):
		"""The patch reads these rows of the settings of an earlier Briefbote, by the columns it asks for."""

		def read(*columns):
			return [tuple(row.get(column) for column in columns) for row in rows]

		reading = patch.object(handover, "_settings_rows", side_effect=read)
		reading.start()
		self.addCleanup(reading.stop)

	def without_forderungsbote(self):
		apps = [app for app in frappe.get_installed_apps() if app != handover.APP]
		absent = patch.object(handover.frappe, "get_installed_apps", return_value=apps)
		absent.start()
		self.addCleanup(absent.stop)

	def test_the_doctype_and_the_field_of_the_invoice_go_to_the_module_of_forderungsbote(self):
		self.settings([])
		frappe.db.set_value("DocType", handover.DOCTYPE, "module", "Briefbote", update_modified=False)
		frappe.db.set_value("Custom Field", handover.FIELD, "module", "Briefbote", update_modified=False)
		handover.execute()
		self.assertEqual(frappe.db.get_value("DocType", handover.DOCTYPE, "module"), handover.MODULE)
		self.assertEqual(frappe.db.get_value("Custom Field", handover.FIELD, "module"), handover.MODULE)

	def test_the_settings_go_where_forderungsbote_keeps_them_and_what_it_holds_stays(self):
		mandates.set_direct_debit(DEBIT, False)
		mandates.set_creditor_identifier(documents.COMPANY, None)
		mandates.set_creditor_identifier(documents.LONG_COMPANY, "DE98ZZZ09999999999")
		self.settings(
			[
				{
					"company": documents.COMPANY,
					"creditor_identifier": mandates.CREDITOR_IDENTIFIER,
					"direct_debit_mode_of_payment": DEBIT,
				},
				{"company": documents.LONG_COMPANY, "creditor_identifier": "DE29ZZZ00000000001"},
				{"company": "Gibt es nicht GmbH", "direct_debit_mode_of_payment": "Gibt es nicht"},
			]
		)
		handover.execute()
		self.assertEqual(
			frappe.db.get_value("Company", documents.COMPANY, mandates.CREDITOR_FIELD),
			mandates.CREDITOR_IDENTIFIER,
		)
		self.assertEqual(
			frappe.db.get_value("Company", documents.LONG_COMPANY, mandates.CREDITOR_FIELD),
			"DE98ZZZ09999999999",
		)
		self.assertEqual(frappe.db.get_value("Mode of Payment", DEBIT, mandates.DIRECT_DEBIT_FIELD), 1)

	def test_without_forderungsbote_a_site_with_mandates_must_install_it_first(self):
		self.settings([])
		mandates.mandate().insert()
		self.without_forderungsbote()
		with self.assertRaises(frappe.ValidationError) as raised:
			handover.execute()
		self.assertIn("install-app forderungsbote", str(raised.exception))
		self.assertTrue(frappe.db.exists("Custom Field", handover.FIELD))

	def test_without_forderungsbote_a_site_with_direct_debit_settings_must_install_it_first(self):
		self.settings([{"company": documents.COMPANY, "direct_debit_mode_of_payment": DEBIT}])
		mandates.remove_mandates()
		self.without_forderungsbote()
		with self.assertRaises(frappe.ValidationError):
			handover.execute()

	def test_without_forderungsbote_and_without_anything_of_direct_debit_the_field_of_the_invoice_goes(self):
		self.settings([{"company": documents.COMPANY}])
		mandates.remove_mandates()
		self.without_forderungsbote()
		with patch.object(handover.frappe, "delete_doc") as delete:
			handover.execute()
		delete.assert_called_once_with("Custom Field", handover.FIELD, ignore_permissions=True, force=True)
