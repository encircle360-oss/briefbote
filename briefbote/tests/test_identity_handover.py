"""The hand-over of the particulars the Einstellungen Geschäftspost kept to ERP-Germany
(briefbote/briefbote/identity_handover.py), on a site with ERP-Germany as CI has it. The columns of the earlier
settings are made for the test as the earlier Briefbote had them; Frappe keeps them on a site that had them. The upgrade
from the released Briefbote itself is proven by CI (briefbote/tests/upgrade_identity.py)."""

from datetime import date
from unittest import SkipTest
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from briefbote.briefbote import identity
from briefbote.briefbote import identity_handover as handover
from briefbote.tests import print_documents as documents

SAVEPOINT = "briefbote_identity_handover_test"
TABLE = f"tab{handover.SETTINGS}"
# A Steuernummer in the 13-digit form, which names its Bundesland itself; invented.
ELSTER_NUMBER = "1121012345678"


class IdentityHandoverTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		frappe.flags.briefbote_identity = None
		if not identity.installed():
			raise SkipTest("ERP-Germany does not keep the identity on this site")
		columns = frappe.db.get_table_columns(handover.SETTINGS)
		for column in handover.OLD_FIELDS:
			if column not in columns:
				kind = "text" if column in ("managing_directors", "executive_board") else "varchar(140)"
				frappe.db.sql_ddl(f"alter table `{TABLE}` add column `{column}` {kind}")
		frappe.client_cache.delete_value(f"table_columns::{TABLE}")
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the columns stand under the class

	def setUp(self):
		frappe.db.savepoint(SAVEPOINT)
		self.addCleanup(frappe.db.rollback, save_point=SAVEPOINT)
		self.addCleanup(frappe.clear_document_cache, "Company", documents.COMPANY)
		frappe.db.delete("DefaultValue", {"parent": handover.MARKER_PARENT})

	def empty(self, company: str = documents.COMPANY) -> None:
		"""The company without the identity the hand-over fills."""
		frappe.db.set_value(
			"Company",
			company,
			{"registered_office": "", "register_type": "", "register_number": "", "register_court": ""},
		)
		frappe.db.delete("Company Officer", {"parent": company})
		frappe.db.delete("Company Tax Registration", {"parent": company})
		frappe.clear_document_cache("Company", company)

	def old(self, **values) -> frappe._dict:
		"""The earlier settings of the company with the values, written to their columns."""
		row = dict.fromkeys(handover.OLD_FIELDS, "") | values
		frappe.db.set_value(handover.SETTINGS, documents.COMPANY, row, update_modified=False)
		return frappe._dict(row, name=documents.COMPANY)

	def particulars(self) -> dict:
		frappe.clear_document_cache("Company", documents.COMPANY)
		doc = frappe.get_doc("Company", documents.COMPANY)
		return {
			"registered_office": doc.registered_office,
			"register": (doc.register_type, doc.register_number),
			"officers": [(row.officer_name, row.role, str(row.from_date)) for row in doc.officers],
			"tax_numbers": [
				(row.number, row.scope) for row in doc.tax_registrations if row.kind == "Tax Number"
			],
		}

	def test_the_particulars_go_to_the_empty_fields_of_erp_germany(self):
		self.empty()
		old = self.old(
			registered_office="Musterstadt",
			register_court="Amtsgericht Musterstadt",
			register_number="HRB 99999",
			tax_number=ELSTER_NUMBER,
			managing_directors="Erika Mustermann\nMax Mustermann",
		)
		notes = handover.hand_over(documents.COMPANY, old)
		first = str(handover.first_day(documents.COMPANY)[0])
		found = self.particulars()
		self.assertEqual(found["registered_office"], "Musterstadt")
		self.assertEqual(found["register"], ("HRB", "99999"))
		self.assertEqual(
			found["officers"],
			[
				("Erika Mustermann", "Managing Director", first),
				("Max Mustermann", "Managing Director", first),
			],
		)
		self.assertEqual(found["tax_numbers"], [(ELSTER_NUMBER, "All Taxes")])
		if identity.marks_derived_days("officers"):
			doc = frappe.get_doc("Company", documents.COMPANY)
			self.assertTrue(all(row.first_day_derived for row in [*doc.officers, *doc.tax_registrations]))
		self.assertEqual(len([note for note in notes if "valid from" in note]), 2)

	def test_a_second_run_changes_nothing(self):
		self.empty()
		old = self.old(registered_office="Musterstadt", managing_directors="Erika Mustermann")
		handover.hand_over(documents.COMPANY, old)
		before = self.particulars()
		self.assertEqual(handover.hand_over(documents.COMPANY, old), [])
		self.assertEqual(self.particulars(), before)

	def test_a_field_that_holds_another_value_keeps_it_and_the_difference_is_named(self):
		old = self.old(registered_office="Anderstadt", managing_directors="Jemand Anders")
		before = self.particulars()
		notes = handover.hand_over(documents.COMPANY, old)
		self.assertEqual(self.particulars(), before)
		self.assertEqual(len(notes), 2)
		self.assertTrue(all("Check which one is right" in note for note in notes))
		self.assertFalse(any("Anderstadt" in note or "Jemand" in note for note in notes))

	def test_a_register_number_without_a_register_type_is_named_not_guessed(self):
		self.empty()
		notes = handover.hand_over(documents.COMPANY, self.old(register_number="99999"))
		self.assertEqual(self.particulars()["register"], ("", ""))
		self.assertIn("begins with no register type", notes[0])

	def test_a_steuernummer_erp_germany_refuses_is_named_without_its_value_and_the_others_go_over(self):
		"""A Steuernummer in the form of a notice needs its Bundesland, which the settings never had."""
		self.empty()
		notes = handover.hand_over(
			documents.COMPANY, self.old(registered_office="Musterstadt", tax_number="12/345/67890")
		)
		found = self.particulars()
		self.assertEqual(found["registered_office"], "Musterstadt")
		self.assertEqual(found["tax_numbers"], [])
		self.assertTrue(any("check refuses the Steuernummer" in note for note in notes), notes)
		self.assertFalse(any("12/345/67890" in note or "Musterstadt" in note for note in notes), notes)

	def test_the_move_runs_as_a_patch_after_the_model_sync(self):
		from pathlib import Path

		patches = (Path(handover.__file__).parents[1] / "patches.txt").read_text(encoding="utf-8")
		self.assertIn(
			"briefbote.patches.hand_particulars_to_erp_germany", patches.split("[post_model_sync]")[1]
		)

	def test_an_executive_board_keeps_its_chair(self):
		self.empty()
		handover.hand_over(
			documents.COMPANY, self.old(executive_board="Erika Mustermann (Vorsitzende)\nMax Mustermann")
		)
		roles = [(name, role) for name, role, _day in self.particulars()["officers"]]
		self.assertEqual(
			roles,
			[("Erika Mustermann", "Executive Board Chair"), ("Max Mustermann", "Executive Board Member")],
		)

	def test_without_erp_germany_keeping_the_identity_nothing_happens(self):
		with (
			patch.object(handover.identity, "installed", return_value=False),
			patch.object(handover, "hand_over") as hand_over,
		):
			handover.execute()
		hand_over.assert_not_called()

	def test_the_notes_go_to_the_error_log_once(self):
		with patch.object(handover.frappe, "log_error") as log:
			handover.report(["eins"])
		log.assert_called_once()

	def test_a_particular_deleted_in_erp_germany_does_not_come_back(self):
		self.empty()
		old = self.old(managing_directors="Erika Mustermann", tax_number=ELSTER_NUMBER)
		handover.hand_over(documents.COMPANY, old)
		self.empty()
		self.assertEqual(handover.hand_over(documents.COMPANY, old), [])
		found = self.particulars()
		self.assertEqual((found["officers"], found["tax_numbers"]), ([], []))

	def test_a_particular_changed_in_erp_germany_is_named_once(self):
		old = self.old(registered_office="Anderstadt")
		self.assertEqual(len(handover.hand_over(documents.COMPANY, old)), 1)
		self.assertEqual(handover.hand_over(documents.COMPANY, old), [])

	def test_the_first_day_is_the_date_of_establishment_else_the_year_of_the_earliest_document(self):
		day, source = handover.first_day(documents.COMPANY)
		self.assertEqual((day.month, day.day, source), (1, 1, handover.EARLIEST))
		frappe.db.set_value("Company", documents.COMPANY, "date_of_establishment", "2019-03-15")
		self.assertEqual(handover.first_day(documents.COMPANY), (date(2019, 3, 15), handover.ESTABLISHED))

	def test_without_a_document_the_first_day_is_the_year_the_company_was_created(self):
		created = frappe.db.get_value("Company", documents.COMPANY, "creation")
		with patch.object(handover, "DATED_DOCUMENTS", ()):
			self.assertEqual(
				handover.first_day(documents.COMPANY), (date(created.year, 1, 1), handover.CREATED)
			)

	def test_the_patch_steps_aside_while_steuerbote_has_yet_to_move_its_own(self):
		apps = [*frappe.get_installed_apps(), handover.STEUERBOTE]
		with (
			patch.object(handover.frappe, "get_installed_apps", return_value=apps),
			patch.object(handover, "hand_over") as hand_over,
		):
			handover.execute(step_aside=True)
			hand_over.assert_not_called()
			frappe.get_doc({"doctype": "Patch Log", "patch": handover.STEUERBOTE_PATCH}).insert(
				ignore_permissions=True
			)
			handover.execute(step_aside=True)
		hand_over.assert_called()

	def test_after_the_migrate_the_hand_over_takes_what_steuerbote_left_empty(self):
		apps = [*frappe.get_installed_apps(), handover.STEUERBOTE]
		with (
			patch.object(handover.frappe, "get_installed_apps", return_value=apps),
			patch.object(handover, "hand_over", return_value=[]) as hand_over,
		):
			handover.execute()
		hand_over.assert_called()

	def test_a_company_without_a_tax_regime_for_today_is_named(self):
		with (
			patch.object(handover, "hand_over", return_value=[]),
			patch.object(handover.identity, "small_business", return_value=None),
			patch.object(handover, "report") as report,
		):
			handover.execute()
		notes = report.call_args.args[0]
		self.assertTrue(
			any(note.startswith(f"{documents.COMPANY}: ERP-Germany knows no tax regime") for note in notes)
		)

	def test_the_note_on_the_tax_regime_needs_no_earlier_settings(self):
		"""A site that never had the earlier settings, or whose columns are gone, still hears of every company."""
		with (
			patch.object(handover, "old_settings", return_value=[]),
			patch.object(handover.identity, "small_business", return_value=None),
			patch.object(handover, "report") as report,
		):
			handover.execute()
		notes = report.call_args.args[0]
		for company in frappe.get_all("Company", pluck="name"):
			with self.subTest(company=company):
				self.assertTrue(
					any(note.startswith(f"{company}: ERP-Germany knows no tax regime") for note in notes)
				)

	def test_one_refused_particular_does_not_keep_the_others_back(self):
		from frappe.model.document import Document

		save = Document.save

		def refusing(doc, *args, **kwargs):
			if doc.doctype == "Company" and doc.get("registered_office") == "Kaputtstadt":
				raise frappe.ValidationError("Kaputtstadt ist kein Sitz")
			return save(doc, *args, **kwargs)

		self.empty()
		with (
			patch.object(Document, "save", autospec=True, side_effect=refusing),
			patch.object(handover.frappe, "log_error") as log,
		):
			notes = handover.hand_over(
				documents.COMPANY,
				self.old(registered_office="Kaputtstadt", managing_directors="Erika Mustermann"),
			)
		found = self.particulars()
		self.assertEqual(found["registered_office"], "")
		self.assertEqual([name for name, _role, _day in found["officers"]], ["Erika Mustermann"])
		self.assertTrue(any("refuses the registered office" in note for note in notes))
		self.assertFalse(any("Kaputtstadt" in note for note in notes))
		self.assertIn("Kaputtstadt ist kein Sitz", log.call_args.kwargs["message"])
		self.assertEqual(handover.hand_over(documents.COMPANY, self.old(registered_office="Kaputtstadt")), [])

	def test_the_records_of_the_hand_over_reach_no_desk_user(self):
		"""Frappe sends the defaults of __default and of the user to every desk session; the records are under neither."""
		self.empty()
		handover.hand_over(documents.COMPANY, self.old(registered_office="Musterstadt"))
		self.assertTrue(handover.handed_over(documents.COMPANY, "registered_office"))
		frappe.clear_cache()
		self.assertFalse(
			[key for key in frappe.defaults.get_defaults() if key.startswith("briefbote_identity")]
		)
		self.assertFalse(
			[
				key
				for key in frappe.defaults.get_defaults_for("Administrator")
				if key.startswith("briefbote_identity")
			]
		)
		handover.forget()
		self.assertFalse(handover.handed_over(documents.COMPANY, "registered_office"))

	def test_a_steuernummer_left_behind_shows_in_the_check_with_its_value(self):
		from briefbote.briefbote import setup

		self.empty()
		handover.hand_over(documents.COMPANY, self.old(tax_number="12/345/67890"))
		messages = [row["message"] for row in setup.check(documents.COMPANY)]
		self.assertTrue(any("12/345/67890" in message for message in messages), messages)
