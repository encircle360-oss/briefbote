"""The base rates of the Einstellungen Geschäftspost on a site: the shipped rates a table lacks added on migrate, the
check that names a missing half-year and a retrieval that stopped succeeding, and the opt-in retrieval from the data
interface of the Deutsche Bundesbank, daily and by „Jetzt abrufen“. The series comes from the copy in
briefbote/dunning/tests/fixtures, the date is fixed where a rule depends on it; nothing here goes to the network."""

from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime

from briefbote.briefbote import base_rates, setup
from briefbote.dunning import bundesbank, interest
from briefbote.dunning.interest import BaseRate
from briefbote.tests import print_documents as documents

SETTINGS = "Business Document Settings"
SERIES_TEXT = (
	Path(bundesbank.__file__).parent / "tests" / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv"
).read_text(encoding="utf-8")
# The series as it will read once it reaches January 2027.
NEXT_SERIES = SERIES_TEXT + "2027-01;2,02;\n"
FETCH = "briefbote.briefbote.base_rates.fetch"
UNTIL_JULY_2026 = tuple(row for row in interest.PUBLISHED if row.valid_from <= date(2026, 7, 1))
TODAY = "2026-12-29"
# Formally valid in shape, wrong in its check digits: the settings refuse to save with it.
# A level number no settings use, for the rows that break the validation of a table.
BROKEN_LEVEL = 99
READER = "nur-lesen@beispiel.example"


@contextmanager
def frozen(day: str = TODAY):
	with (
		patch("briefbote.briefbote.setup.nowdate", return_value=day),
		patch("briefbote.briefbote.base_rates.nowdate", return_value=day),
	):
		yield


SERIES_BYTES = (SERIES_TEXT.encode("utf-8"),)


def response(status: int = 200, chunks=SERIES_BYTES) -> MagicMock:
	found = MagicMock()
	found.status_code = status
	found.iter_content.return_value = iter(chunks)
	found.__enter__.return_value = found
	return found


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

	def stored(self, company: str | None = None) -> list[tuple[date, Decimal]]:
		rows = frappe.get_doc(SETTINGS, company or self.company).base_rates
		return sorted((getdate(row.valid_from), Decimal(str(row.rate))) for row in rows)

	def modified(self):
		return get_datetime(frappe.db.get_value(SETTINGS, self.company, "modified"))

	def messages(self, day: str = TODAY) -> list[str]:
		with frozen(day):
			return [finding["message"] for finding in setup.check(self.company)]

	def errors(self, company: str | None = None) -> int:
		return frappe.db.count(
			"Error Log", {"reference_doctype": SETTINGS, "reference_name": company or self.company}
		)

	def break_settings(self) -> None:
		"""A table of the settings that no longer validates, one dunning level twice, written past the validation and
		removed after the test, since the database keeps it for the tests that follow."""
		for index in (1, 2):
			frappe.get_doc(
				{
					"doctype": "Business Document Dunning Level",
					"name": f"{self.company}-{BROKEN_LEVEL}-{index}",
					"parent": self.company,
					"parenttype": SETTINGS,
					"parentfield": "dunning_levels",
					"idx": 90 + index,
					"level": BROKEN_LEVEL,
				}
			).db_insert()
		self.addCleanup(
			frappe.db.delete,
			"Business Document Dunning Level",
			{"parent": self.company, "level": BROKEN_LEVEL},
		)

	def broken_rows(self) -> int:
		return frappe.db.count(
			"Business Document Dunning Level", {"parent": self.company, "level": BROKEN_LEVEL}
		)

	def switched_on_days_ago(self, days: int) -> None:
		moment = add_to_date(now_datetime(), days=-days)
		frappe.db.set_value(
			"Version",
			{"ref_doctype": SETTINGS, "docname": self.company},
			"creation",
			moment,
			update_modified=False,
		)
		frappe.db.set_value(SETTINGS, self.company, "creation", moment, update_modified=False)

	def test_migrate_adds_the_shipped_rates_a_table_lacks_and_keeps_every_row_it_holds(self):
		kept = BaseRate(date(2026, 7, 1), Decimal("1.62"))
		self.table((*UNTIL_JULY_2026[:-1], kept))
		base_rates.add_published()
		self.assertEqual(
			self.stored(),
			sorted(
				[(row.valid_from, row.rate) for row in UNTIL_JULY_2026[:-1]]
				+ [(kept.valid_from, kept.rate), (date(2027, 1, 1), Decimal("2.02"))]
			),
		)
		base_rates.add_published()
		self.assertEqual(len(self.stored()), len(interest.PUBLISHED))
		idx = [row.idx for row in frappe.get_doc(SETTINGS, self.company).base_rates]
		self.assertEqual(sorted(idx), list(range(1, len(idx) + 1)))

	def test_migrate_adds_the_rates_although_another_field_of_the_settings_does_not_validate(self):
		self.table(UNTIL_JULY_2026)
		self.break_settings()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(SETTINGS, self.company).save(ignore_permissions=True)
		base_rates.add_published()
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(self.broken_rows(), 2)

	def test_migrate_carries_on_after_the_settings_of_one_company_fail(self):
		self.table(UNTIL_JULY_2026)
		real, errors = base_rates._add_published, self.errors(documents.SMALL_COMPANY)

		def failing_for_one(company):
			if company == documents.SMALL_COMPANY:
				raise frappe.ValidationError("broken")
			real(company)

		with patch.object(base_rates, "_add_published", side_effect=failing_for_one):
			base_rates.add_published()
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(self.errors(documents.SMALL_COMPANY), errors + 1)

	def test_the_check_names_the_half_year_a_table_lacks_and_where_the_rate_is_published(self):
		self.table(tuple(row for row in interest.PUBLISHED if row.valid_from <= date(2025, 7, 1)))
		messages = [message for message in self.messages() if "half-year" in message]
		self.assertEqual(len(messages), 1, self.messages())
		self.assertIn(bundesbank.ANNOUNCEMENT, messages[0])
		self.assertIn("01.07.2026", messages[0])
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
		self.switched_on_days_ago(30)
		self.assertTrue(any("no retrieval has succeeded since" in message for message in self.messages()))
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=now_datetime())
		self.assertFalse(any("no retrieval has succeeded" in message for message in self.messages()))
		self.table(interest.PUBLISHED, base_rate_auto_update=0, base_rate_last_check=None)
		self.assertFalse(any("no retrieval has succeeded" in message for message in self.messages()))

	def test_the_check_warns_where_no_retrieval_succeeded_a_week_after_switching_on(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		self.switched_on_days_ago(8)
		self.assertTrue(
			any("since it was switched on" in message for message in self.messages()), self.messages()
		)

	def test_the_check_gives_the_first_daily_run_its_chance_after_switching_on(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=0)
		frappe.db.set_value(SETTINGS, self.company, "creation", now_datetime(), update_modified=False)
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		self.assertFalse(
			any("no retrieval has succeeded" in message for message in self.messages()), self.messages()
		)

	def test_the_retrieval_is_off_by_default(self):
		self.assertEqual(frappe.new_doc(SETTINGS).base_rate_auto_update, 0)

	def test_fetch_now_appends_the_new_half_year_records_the_check_and_moves_modified(self):
		"""modified moves, so that a form opened before reports the change instead of saving its older table."""
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		self.break_settings()
		frappe.db.set_value(
			SETTINGS, self.company, "modified", add_to_date(now_datetime(), days=-1), update_modified=False
		)
		before = self.modified()
		with frozen(), patch(FETCH, return_value=NEXT_SERIES) as fetch:
			result = base_rates.fetch_now(self.company)
		fetch.assert_called_once_with()
		self.assertEqual(result["result"], bundesbank.Result.ADDED)
		self.assertIn("01.01.2027", result["message"])
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		settings = frappe.get_doc(SETTINGS, self.company)
		self.assertEqual(settings.base_rate_source, bundesbank.SERIES_SOURCE)
		self.assertLess(now_datetime() - get_datetime(settings.base_rate_last_check), timedelta(minutes=5))
		self.assertEqual(self.broken_rows(), 2)
		self.assertGreater(self.modified(), before)

	def test_a_series_with_nothing_new_changes_no_row_and_not_modified_but_records_the_check(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		before = self.modified()
		with frozen(), patch(FETCH, return_value=NEXT_SERIES):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.NOTHING_NEW)
		self.assertEqual(len(self.stored()), len(interest.PUBLISHED))
		self.assertIsNotNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(self.modified(), before)

	def test_a_series_that_lacks_the_current_half_year_adds_nothing_and_counts_as_a_check(self):
		"""On 05.01.2027 the series may still end with December 2026: nothing is added, the check counts as
		successful, so no warning about the retrieval, but the warning about the missing half-year stays."""
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		self.switched_on_days_ago(30)
		with frozen("2027-01-05"), patch(FETCH, return_value=SERIES_TEXT):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.NOTHING_NEW)
		self.assertEqual(self.stored()[-1], (date(2026, 7, 1), Decimal("1.52")))
		self.assertIsNotNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		messages = self.messages(day="2027-01-05")
		self.assertTrue(any("half-year from 01.01.2027" in message for message in messages), messages)
		self.assertFalse(any("no retrieval has succeeded" in message for message in messages), messages)

	def test_a_rate_entered_by_hand_before_the_series_carries_it_is_nothing_new(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		errors = self.errors()
		with frozen("2027-01-05"), patch(FETCH, return_value=SERIES_TEXT):
			self.assertEqual(base_rates.fetch_now(self.company)["result"], bundesbank.Result.NOTHING_NEW)
		with frozen("2027-01-05"), patch(FETCH, return_value=NEXT_SERIES):
			self.assertEqual(base_rates.fetch_now(self.company)["result"], bundesbank.Result.NOTHING_NEW)
		self.assertEqual(self.errors(), errors)

	def test_a_series_that_contradicts_the_table_changes_nothing_and_goes_to_the_error_log(self):
		contradicted = (*UNTIL_JULY_2026[:-1], BaseRate(date(2026, 7, 1), Decimal("1.62")))
		self.table(contradicted, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), self.errors()
		with frozen(), patch(FETCH, return_value=NEXT_SERIES):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.REFUSED)
		self.assertIn("01.07.2026", result["message"])
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(self.errors(), errors + 1)

	def test_an_unreadable_or_implausible_series_changes_nothing_and_goes_to_the_error_log(self):
		self.table(UNTIL_JULY_2026[:-1], base_rate_auto_update=1, base_rate_last_check=None)
		before = self.stored()
		for series in (
			"<html><body>Wartungsarbeiten</body></html>",
			SERIES_TEXT.replace("BBKBAS2", "BBKBAS1", 1),
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,62;"),
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;n. v.;"),
			NEXT_SERIES.replace("2027-01;2,02;", "2072-01;2,02;"),
		):
			with self.subTest(series=series[-40:]), frozen(), patch(FETCH, return_value=series):
				errors = frappe.db.count("Error Log")
				self.assertEqual(base_rates.fetch_now(self.company)["result"], bundesbank.Result.REFUSED)
				self.assertEqual(self.stored(), before)
				self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
				self.assertEqual(frappe.db.count("Error Log"), errors + 1)

	def test_a_network_error_changes_nothing_and_goes_to_the_error_log(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), frappe.db.count("Error Log")
		with patch(FETCH, side_effect=requests.ConnectTimeout("timed out")) as fetch:
			result = base_rates.fetch_now(self.company)
		fetch.assert_called_once_with()
		self.assertEqual(result["result"], base_rates.UNREACHABLE)
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(frappe.db.count("Error Log"), errors + 1)

	def test_fetch_now_refuses_where_the_retrieval_is_switched_off(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=0)
		with patch(FETCH, return_value=NEXT_SERIES) as fetch, self.assertRaises(frappe.ValidationError):
			base_rates.fetch_now(self.company)
		fetch.assert_not_called()

	def test_fetch_now_refuses_a_user_who_may_not_change_the_settings(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1)
		if not frappe.db.exists("User", READER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": READER,
					"first_name": "Lesen",
					"send_welcome_email": 0,
					"roles": [{"role": "Accounts User"}],
				}
			).insert(ignore_permissions=True)
		with (
			patch(FETCH, return_value=NEXT_SERIES) as fetch,
			self.set_user(READER),
			self.assertRaises(frappe.PermissionError),
		):
			base_rates.fetch_now(self.company)
		fetch.assert_not_called()
		self.assertEqual(self.stored()[-1][0], date(2026, 7, 1))

	def test_the_daily_job_fetches_once_and_updates_only_the_companies_that_switched_it_on(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		frappe.db.set_value(SETTINGS, {"name": ("!=", self.company)}, "base_rate_auto_update", 0)
		other_rows = len(self.stored(documents.SMALL_COMPANY))
		with frozen(), patch(FETCH, return_value=NEXT_SERIES) as fetch:
			base_rates.daily()
		fetch.assert_called_once_with()
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(len(self.stored(documents.SMALL_COMPANY)), other_rows)

	def test_the_daily_job_fetches_nothing_where_no_company_switched_it_on(self):
		frappe.db.set_value(SETTINGS, {"name": ("is", "set")}, "base_rate_auto_update", 0)
		with patch(FETCH, return_value=NEXT_SERIES) as fetch:
			base_rates.daily()
		fetch.assert_not_called()

	def test_the_request_asks_only_for_the_series_follows_no_redirect_and_has_a_timeout(self):
		with patch("requests.get", return_value=response()) as get:
			self.assertEqual(base_rates.fetch(), SERIES_TEXT.lstrip("\ufeff"))
		get.assert_called_once()
		self.assertEqual(get.call_args.args, (bundesbank.SERIES_SOURCE,))
		self.assertEqual(get.call_args.kwargs["timeout"], base_rates.TIMEOUT)
		self.assertIs(get.call_args.kwargs["allow_redirects"], False)
		self.assertIs(get.call_args.kwargs["stream"], True)
		self.assertNotIn("params", get.call_args.kwargs)
		self.assertNotIn("data", get.call_args.kwargs)

	def test_a_redirect_an_oversized_or_a_slow_body_is_given_up(self):
		big = b"x" * (base_rates.MAX_BYTES // 2 + 1)
		for found, clock in (
			(response(status=301, chunks=()), None),
			(response(status=500, chunks=()), None),
			(response(chunks=(big, big)), None),
			(response(chunks=(b"2026-12", b";1,52;")), [0, base_rates.DEADLINE + 1]),
		):
			with (
				self.subTest(status=found.status_code, clock=clock),
				patch("requests.get", return_value=found),
				patch("briefbote.briefbote.base_rates._seconds", side_effect=clock or [0] * 10),
				self.assertRaises(base_rates.FetchFailed),
			):
				base_rates.fetch()
