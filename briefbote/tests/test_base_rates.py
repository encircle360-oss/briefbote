"""The base rates of the Einstellungen Geschäftspost on a site: the shipped rates a table lacks added on migrate, the
check that names a missing half-year and a retrieval that stopped succeeding, and the opt-in retrieval from the page
of the Deutsche Bundesbank, daily and by „Jetzt abrufen“. The page comes from the copy in
briefbote/dunning/tests/fixtures; nothing here goes to the network."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, getdate, now_datetime

from briefbote.briefbote import base_rates, setup
from briefbote.dunning import bundesbank, interest
from briefbote.dunning.interest import BaseRate
from briefbote.tests import print_documents as documents

SETTINGS = "Business Document Settings"
PAGE = (Path(bundesbank.__file__).parent / "tests" / "fixtures" / "bundesbank_basiszinssatz.html").read_text(
	encoding="utf-8"
)
FETCH = "briefbote.briefbote.base_rates.fetch"
UNTIL_JULY_2026 = tuple(row for row in interest.PUBLISHED if row.valid_from <= date(2026, 7, 1))


class BaseRatesTest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		documents.run()
		cls.company = documents.LONG_COMPANY

	def table(self, rows, **fields) -> None:
		"""The table of the company with these rows, the retrieval off and never run unless the fields say otherwise."""
		settings = frappe.get_doc(SETTINGS, self.company)
		settings.set("base_rates", [{"valid_from": row.valid_from, "rate": row.rate} for row in rows])
		settings.update({"base_rate_auto_update": 0, "base_rate_last_check": None, **fields})
		settings.save(ignore_permissions=True)

	def stored(self) -> list[tuple[date, Decimal]]:
		rows = frappe.get_doc(SETTINGS, self.company).base_rates
		return sorted((getdate(row.valid_from), Decimal(str(row.rate))) for row in rows)

	def messages(self) -> list[str]:
		return [finding["message"] for finding in setup.check(self.company)]

	def errors(self) -> int:
		return frappe.db.count("Error Log", {"reference_doctype": SETTINGS, "reference_name": self.company})

	def test_migrate_adds_the_shipped_rates_a_table_lacks_and_keeps_every_row_it_holds(self):
		kept = BaseRate(date(2026, 7, 1), Decimal("1.62"))
		self.table((*UNTIL_JULY_2026[:-1], kept))
		base_rates.add_published()
		self.assertEqual(
			self.stored(),
			sorted(
				[(row.valid_from, row.rate) for row in UNTIL_JULY_2026[:-1]]
				+ [(kept.valid_from, kept.rate)]
				+ [(date(2027, 1, 1), Decimal("2.02"))]
			),
		)
		base_rates.add_published()
		self.assertEqual(len(self.stored()), len(interest.PUBLISHED))

	def test_the_check_names_the_half_year_a_table_lacks_and_where_the_rate_is_published(self):
		self.table(tuple(row for row in interest.PUBLISHED if row.valid_from <= date(2025, 7, 1)))
		messages = [message for message in self.messages() if "half-year" in message]
		self.assertEqual(len(messages), 1, self.messages())
		self.assertIn(bundesbank.SOURCE, messages[0])
		self.assertFalse(any("covers" in message for message in self.messages()))

	def test_the_check_says_nothing_of_the_base_rate_where_the_table_is_current(self):
		self.table(interest.PUBLISHED)
		self.assertFalse(any("base rate" in message.lower() for message in self.messages()), self.messages())

	def test_the_check_warns_where_the_switched_on_retrieval_has_not_succeeded_for_a_week(self):
		self.table(
			interest.PUBLISHED,
			base_rate_auto_update=1,
			base_rate_last_check=add_to_date(now_datetime(), days=-8),
		)
		self.assertTrue(any("no retrieval has succeeded since" in message for message in self.messages()))
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		self.assertTrue(any("no retrieval has succeeded yet" in message for message in self.messages()))
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=now_datetime())
		self.assertFalse(any("no retrieval has succeeded" in message for message in self.messages()))
		self.table(interest.PUBLISHED, base_rate_auto_update=0, base_rate_last_check=None)
		self.assertFalse(any("no retrieval has succeeded" in message for message in self.messages()))

	def test_the_retrieval_is_off_by_default(self):
		self.assertEqual(frappe.new_doc(SETTINGS).base_rate_auto_update, 0)

	def test_fetch_now_appends_the_new_half_year_and_records_the_check(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		with patch(FETCH, return_value=PAGE) as fetch:
			result = base_rates.fetch_now(self.company)
		fetch.assert_called_once_with()
		self.assertEqual(result["result"], bundesbank.Result.ADDED)
		self.assertIn("01.01.2027", result["message"])
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		settings = frappe.get_doc(SETTINGS, self.company)
		self.assertEqual(settings.base_rate_source, bundesbank.SOURCE)
		self.assertLess(now_datetime() - settings.base_rate_last_check, timedelta(minutes=5))

	def test_a_page_with_nothing_new_changes_no_row_but_records_the_check(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		with patch(FETCH, return_value=PAGE):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.NOTHING_NEW)
		self.assertEqual(len(self.stored()), len(interest.PUBLISHED))
		self.assertIsNotNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))

	def test_a_page_that_contradicts_the_table_changes_nothing_and_goes_to_the_error_log(self):
		contradicted = (*UNTIL_JULY_2026[:-1], BaseRate(date(2026, 7, 1), Decimal("1.62")))
		self.table(contradicted, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), self.errors()
		with patch(FETCH, return_value=PAGE):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.REFUSED)
		self.assertIn("01.07.2026", result["message"])
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(self.errors(), errors + 1)

	def test_an_implausible_page_changes_nothing(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		before = self.stored()
		with patch(FETCH, return_value="<html><body>Wartungsarbeiten</body></html>"):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.REFUSED)
		self.assertEqual(self.stored(), before)

	def test_a_network_error_changes_nothing_and_goes_to_the_error_log(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), frappe.db.count("Error Log")
		with patch(FETCH, side_effect=requests.ConnectTimeout("timed out")):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], base_rates.UNREACHABLE)
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(frappe.db.count("Error Log"), errors + 1)

	def test_fetch_now_refuses_where_the_retrieval_is_switched_off(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=0)
		with patch(FETCH, return_value=PAGE) as fetch, self.assertRaises(frappe.ValidationError):
			base_rates.fetch_now(self.company)
		fetch.assert_not_called()

	def test_the_daily_job_fetches_once_and_updates_only_the_companies_that_switched_it_on(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		frappe.db.set_value(SETTINGS, {"name": ("!=", self.company)}, "base_rate_auto_update", 0)
		other = frappe.get_doc(SETTINGS, documents.SMALL_COMPANY)
		other_rows = len(other.base_rates)
		with patch(FETCH, return_value=PAGE) as fetch:
			base_rates.daily()
		fetch.assert_called_once_with()
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(len(frappe.get_doc(SETTINGS, documents.SMALL_COMPANY).base_rates), other_rows)

	def test_the_daily_job_fetches_nothing_where_no_company_switched_it_on(self):
		frappe.db.set_value(SETTINGS, {"name": ("is", "set")}, "base_rate_auto_update", 0)
		with patch(FETCH, return_value=PAGE) as fetch:
			base_rates.daily()
		fetch.assert_not_called()

	def test_the_request_has_a_timeout_and_asks_only_for_the_page(self):
		response = requests.Response()
		response.status_code, response._content = 200, PAGE.encode("utf-8")
		with patch("requests.get", return_value=response) as get:
			self.assertEqual(base_rates.fetch(), PAGE)
		get.assert_called_once()
		self.assertEqual(get.call_args.args, (bundesbank.SOURCE,))
		self.assertEqual(get.call_args.kwargs["timeout"], base_rates.TIMEOUT)
		self.assertNotIn("params", get.call_args.kwargs)
		self.assertNotIn("data", get.call_args.kwargs)
