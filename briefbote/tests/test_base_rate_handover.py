"""The patch that hands the base rates of the earlier settings to Forderungsbote
(briefbote/patches/hand_base_rates_to_forderungsbote.py), on a site with Forderungsbote as CI has it. The table of the
earlier settings is made for the test as the earlier Briefbote had it, so the class commits and cleans up. The upgrade
from the earlier Briefbote itself is proven by CI (briefbote/tests/upgrade_receivables.py)."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from briefbote.patches import hand_base_rates_to_forderungsbote as handover

TABLE = f"tab{handover.TABLE}"
ROWS = (
	# Published and held by the series: stays as the series has it.
	("Beispiel GmbH", date(2026, 7, 1), 9.99),
	# Entered by hand for a half-year before the base rate of § 247 BGB existed, which no preset can hold, the same in
	# two companies: added.
	("Beispiel GmbH", date(1997, 1, 1), 2.52),
	("Kleinbetrieb Beispiel", date(1997, 1, 1), 2.52),
	# Two companies disagree: left out.
	("Beispiel GmbH", date(1997, 7, 1), 2.77),
	("Kleinbetrieb Beispiel", date(1997, 7, 1), 2.78),
	# No 1 January or 1 July, and outside the band: left out.
	("Beispiel GmbH", date(1996, 3, 1), 2.0),
	("Beispiel GmbH", date(1996, 1, 1), 25.0),
)
ADDED = date(1997, 1, 1)


class BaseRateHandoverTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.series = frappe.get_attr("forderungsbote.api.GERMAN_BASE_RATE")
		frappe.db.sql_ddl(
			f"create table if not exists `{TABLE}` "
			"(name varchar(140) primary key, parent varchar(140), valid_from date, rate decimal(21,9))"
		)
		table = frappe.qb.DocType(handover.TABLE)
		for index, (parent, day, rate) in enumerate(ROWS):
			frappe.qb.into(table).columns("name", "parent", "valid_from", "rate").insert(
				f"rate-{index}", parent, day, rate
			).run()
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the table stands under the class

	@classmethod
	def tearDownClass(cls):
		frappe.db.sql_ddl(f"drop table if exists `{TABLE}`")
		frappe.db.delete(
			"Reference Interest Rate Value",
			{"parent": cls.series, "valid_from": ("in", [ADDED, date(1997, 7, 1), date(1996, 3, 1)])},
		)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the table stands under the class
		super().tearDownClass()

	def values(self) -> dict:
		return {
			row.valid_from: row.rate
			for row in frappe.get_all(
				"Reference Interest Rate Value",
				filters={"parent": self.series},
				fields=["valid_from", "rate"],
			)
		}

	def test_a_rate_entered_by_hand_goes_to_the_series_and_nothing_it_holds_changes(self):
		before = self.values()
		with patch.object(handover.frappe, "log_error") as log:
			handover.execute()
		after = self.values()
		message = log.call_args.kwargs["message"]
		for words in ("1997-07-01", "1996-03-01", "25", "1 January or 1 July", "different base rates"):
			with self.subTest(logged=words):
				self.assertIn(words, message)
		self.assertEqual(after[ADDED], 2.52)
		self.assertEqual(after[date(2026, 7, 1)], before[date(2026, 7, 1)])
		for day in (date(1997, 7, 1), date(1996, 3, 1), date(1996, 1, 1)):
			with self.subTest(day=day):
				self.assertNotIn(day, after)
		with patch.object(handover.frappe, "log_error"):
			handover.execute()
		self.assertEqual(self.values(), after)

	def test_automatic_fetching_of_the_earlier_settings_switches_on_the_retrieval_of_the_series(self):
		frappe.db.set_value("Reference Interest Rate", self.series, "automatic_retrieval", 0)
		self.addCleanup(frappe.db.set_value, "Reference Interest Rate", self.series, "automatic_retrieval", 0)
		with patch.object(handover.frappe, "log_error"):
			with patch.object(handover, "fetched_automatically", return_value=False):
				handover.execute()
			self.assertFalse(
				frappe.db.get_value("Reference Interest Rate", self.series, "automatic_retrieval")
			)
			with patch.object(handover, "fetched_automatically", return_value=True):
				handover.execute()
		self.assertTrue(frappe.db.get_value("Reference Interest Rate", self.series, "automatic_retrieval"))

	def test_the_earlier_settings_tell_whether_a_company_fetched_the_base_rate_automatically(self):
		if handover.AUTOMATIC in frappe.db.get_table_columns(handover.SETTINGS):
			self.skipTest("the site still has the column of the earlier settings")
		self.assertFalse(handover.fetched_automatically())

	def test_without_forderungsbote_nothing_happens(self):
		with (
			patch.object(handover.receivables, "installed", return_value=False),
			patch.object(handover.frappe, "get_doc") as get_doc,
		):
			handover.execute()
		get_doc.assert_not_called()
