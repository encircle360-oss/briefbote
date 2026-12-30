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

SAVEPOINT = "briefbote_handover_test"


class HandoverTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		make_payment_terms()

	def setUp(self):
		"""What the test writes is rolled back when it ends; the documents of the class stay."""
		frappe.db.savepoint(SAVEPOINT)
		self.addCleanup(frappe.db.rollback, save_point=SAVEPOINT)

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
		with patch.object(handover.frappe, "log_error") as log:
			handover.execute()
		self.assertEqual(
			frappe.db.get_value("Company", documents.COMPANY, mandates.CREDITOR_FIELD),
			mandates.CREDITOR_IDENTIFIER,
		)
		(logged,) = log.call_args_list
		self.assertIn("DE98ZZZ09999999999", logged.kwargs["message"])
		self.assertIn("DE29ZZZ00000000001", logged.kwargs["message"])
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

	def test_a_company_whose_invoices_use_the_marked_mode_without_having_named_it_is_reported(self):
		"""Direct debit becomes one mark for the whole site: the long company now announces a debit."""
		doc = frappe.get_doc("Sales Invoice", "HB-2026-0001")
		frappe.get_doc(
			{
				"doctype": "Payment Schedule",
				"name": "HB-2026-0001-handover-test",
				"parent": doc.name,
				"parenttype": "Sales Invoice",
				"parentfield": "payment_schedule",
				"idx": 9,
				"due_date": doc.due_date,
				"invoice_portion": 100,
				"payment_amount": doc.grand_total,
				"mode_of_payment": DEBIT,
			}
		).db_insert()
		self.settings([{"company": documents.COMPANY, "direct_debit_mode_of_payment": DEBIT}])
		notes = [note for note in handover.copy_settings() if documents.LONG_COMPANY in note]
		self.assertEqual(len(notes), 1)
		self.assertIn(DEBIT, notes[0])
		self.assertIn("mode of payment of its own", notes[0])

	def template(self, name: str) -> str:
		"""A payment terms template with one term in the mode of payment the settings name for direct debit."""
		frappe.get_doc({"doctype": "Payment Terms Template", "name": name, "template_name": name}).db_insert()
		frappe.get_doc(
			{
				"doctype": "Payment Terms Template Detail",
				"name": f"{name}-1",
				"parent": name,
				"parenttype": "Payment Terms Template",
				"parentfield": "terms",
				"idx": 1,
				"invoice_portion": 100,
				"due_date_based_on": "Day(s) after invoice date",
				"credit_days": 14,
				"mode_of_payment": DEBIT,
			}
		).db_insert()
		return name

	def shared(self) -> list[str]:
		self.settings([{"company": documents.COMPANY, "direct_debit_mode_of_payment": DEBIT}])
		return handover.copy_settings()

	def test_a_company_whose_default_payment_terms_use_the_marked_mode_is_reported(self):
		template = self.template("Übergabe Lastschrift Unternehmen")
		frappe.db.set_value("Company", documents.LONG_COMPANY, "payment_terms", template)
		found = self.shared()
		self.assertEqual(len([note for note in found if documents.LONG_COMPANY in note]), 1)
		self.assertNotIn(template, " ".join(found))

	def test_a_company_with_a_customer_whose_default_payment_terms_use_the_marked_mode_is_reported(self):
		template = self.template("Übergabe Lastschrift Kunde")
		customer = documents.CUSTOMERS["inland"].name
		frappe.db.set_value("Customer", customer, "payment_terms", template)
		frappe.get_doc(
			{
				"doctype": "Party Account",
				"name": "handover-test-party-account",
				"parent": customer,
				"parenttype": "Customer",
				"parentfield": "accounts",
				"idx": 9,
				"company": documents.LONG_COMPANY,
			}
		).db_insert()
		notes = [note for note in self.shared() if documents.LONG_COMPANY in note]
		self.assertEqual(len(notes), 1)

	def test_a_template_with_the_marked_mode_that_no_company_ties_is_named(self):
		template = self.template("Übergabe Lastschrift lose")
		notes = [note for note in self.shared() if template in note]
		self.assertEqual(len(notes), 1)
		self.assertIn("belongs to no company", notes[0])

	def test_an_installed_forderungsbote_that_is_too_old_stops_the_migration_with_what_to_update(self):
		self.settings([])
		with (
			patch.object(handover.receivables, "state", return_value=handover.owner.TOO_OLD),
			self.assertRaises(frappe.ValidationError) as raised,
		):
			handover.execute()
		self.assertIn("Update Forderungsbote first", str(raised.exception))
