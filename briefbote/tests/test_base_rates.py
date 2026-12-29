"""The base rates of the Einstellungen Geschäftspost on a site: the shipped rates a table lacks added on migrate, the
check that names a missing half-year and a retrieval that stopped succeeding, and the opt-in retrieval from the page
of the Deutsche Bundesbank, daily and by „Jetzt abrufen“, from its data interface and, for a half-year the series
lacks, its page. Both come from the copies in briefbote/dunning/tests/fixtures; nothing here goes to the network."""

from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime

from briefbote.briefbote import base_rates, setup
from briefbote.dunning import bundesbank, interest
from briefbote.dunning.interest import BaseRate
from briefbote.tests import print_documents as documents

SETTINGS = "Business Document Settings"
PAGE = (Path(bundesbank.__file__).parent / "tests" / "fixtures" / "bundesbank_basiszinssatz.html").read_text(
	encoding="utf-8"
)
SERIES_TEXT = (
	Path(bundesbank.__file__).parent / "tests" / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv"
).read_text(encoding="utf-8")
FETCH = "briefbote.briefbote.base_rates.fetch"
BOTH = [call(bundesbank.SERIES), call(bundesbank.PAGE)]
UNTIL_JULY_2026 = tuple(row for row in interest.PUBLISHED if row.valid_from <= date(2026, 7, 1))
TODAY = "2026-12-29"
# Formally valid in shape, wrong in its check digits: the settings refuse to save with it.
WRONG_CREDITOR_ID = "DE00ZZZ09999999999"
READER = "nur-lesen@beispiel.example"


@contextmanager
def frozen(day: str = TODAY):
	with (
		patch("briefbote.briefbote.setup.nowdate", return_value=day),
		patch("briefbote.briefbote.base_rates.nowdate", return_value=day),
	):
		yield


PAGE_BYTES = (PAGE.encode("utf-8"),)


def answers(series=SERIES_TEXT, page=PAGE):
	"""What fetch() returns for each source; an exception is raised instead."""

	def answer(source):
		found = {bundesbank.SERIES: series, bundesbank.PAGE: page}[source]
		if isinstance(found, Exception):
			raise found
		return found

	return answer


def response(status: int = 200, chunks=PAGE_BYTES) -> MagicMock:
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

	def messages(self) -> list[str]:
		with frozen():
			return [finding["message"] for finding in setup.check(self.company)]

	def errors(self, company: str | None = None) -> int:
		return frappe.db.count(
			"Error Log", {"reference_doctype": SETTINGS, "reference_name": company or self.company}
		)

	def break_creditor_identifier(self) -> None:
		"""A field of the settings that no longer validates, set past the validation and restored after the test,
		since the database keeps it for the tests that follow."""
		kept = frappe.db.get_value(SETTINGS, self.company, "creditor_identifier")
		frappe.db.set_value(
			SETTINGS, self.company, "creditor_identifier", WRONG_CREDITOR_ID, update_modified=False
		)
		self.addCleanup(
			frappe.db.set_value, SETTINGS, self.company, "creditor_identifier", kept, update_modified=False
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
		self.break_creditor_identifier()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(SETTINGS, self.company).save(ignore_permissions=True)
		base_rates.add_published()
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(
			frappe.db.get_value(SETTINGS, self.company, "creditor_identifier"), WRONG_CREDITOR_ID
		)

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
		self.assertIn(bundesbank.SOURCE, messages[0])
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
		self.break_creditor_identifier()
		frappe.db.set_value(
			SETTINGS, self.company, "modified", add_to_date(now_datetime(), days=-1), update_modified=False
		)
		before = self.modified()
		with frozen(), patch(FETCH, side_effect=answers()) as fetch:
			result = base_rates.fetch_now(self.company)
		self.assertEqual(fetch.call_args_list, BOTH)
		self.assertEqual(result["result"], bundesbank.Result.ADDED)
		self.assertIn("01.01.2027 (web page)", result["message"])
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		settings = frappe.get_doc(SETTINGS, self.company)
		self.assertEqual(
			settings.base_rate_source.splitlines(),
			[
				f"data interface: {bundesbank.SERIES_SOURCE}",
				f"web page: {bundesbank.SOURCE} (added 01.01.2027)",
			],
		)
		self.assertLess(now_datetime() - get_datetime(settings.base_rate_last_check), timedelta(minutes=5))
		self.assertEqual(settings.creditor_identifier, WRONG_CREDITOR_ID)
		self.assertGreater(self.modified(), before)

	def test_a_page_with_nothing_new_changes_no_row_and_not_modified_but_records_the_check(self):
		self.table(interest.PUBLISHED, base_rate_auto_update=1, base_rate_last_check=None)
		before = self.modified()
		with frozen(), patch(FETCH, side_effect=answers()):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.NOTHING_NEW)
		self.assertEqual(len(self.stored()), len(interest.PUBLISHED))
		self.assertIsNotNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(self.modified(), before)

	def test_a_page_that_contradicts_the_table_changes_nothing_and_goes_to_the_error_log(self):
		contradicted = (*UNTIL_JULY_2026[:-1], BaseRate(date(2026, 7, 1), Decimal("1.62")))
		self.table(contradicted, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), self.errors()
		with frozen(), patch(FETCH, side_effect=answers()):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.REFUSED)
		self.assertIn("01.07.2026", result["message"])
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(self.errors(), errors + 1)

	def test_an_unreadable_page_leaves_the_series_alone_to_add_its_rows(self):
		self.table(UNTIL_JULY_2026[:-1], base_rate_auto_update=1, base_rate_last_check=None)
		for page in (
			"<html><body>Wartungsarbeiten</body></html>",
			PAGE.replace("2,02 %", "2,02 %¹"),
			PAGE.replace("01.01.2027", "01.01.0000"),
			requests.ConnectTimeout("timed out"),
		):
			with self.subTest(page=str(page)[:40]), frozen(), patch(FETCH, side_effect=answers(page=page)):
				errors = frappe.db.count("Error Log")
				result = base_rates.fetch_now(self.company)
				self.assertEqual(result["result"], bundesbank.Result.ADDED)
				self.assertIn("01.07.2026 (data interface)", result["message"])
				self.assertIn("web page", result["message"])
				self.assertEqual(self.stored()[-1], (date(2026, 7, 1), Decimal("1.52")))
				self.assertEqual(frappe.db.count("Error Log"), errors + 1)
				self.table(UNTIL_JULY_2026[:-1], base_rate_auto_update=1, base_rate_last_check=None)

	def test_an_unreadable_series_leaves_the_page_alone_to_add_its_rows(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		for series in (
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,62;"),
			SERIES_TEXT.replace("BBKBAS2", "BBKBAS1", 1),
			requests.ConnectTimeout("timed out"),
		):
			with (
				self.subTest(series=str(series)[:40]),
				frozen(),
				patch(FETCH, side_effect=answers(series=series)) as fetch,
			):
				result = base_rates.fetch_now(self.company)
				self.assertEqual(fetch.call_args_list, BOTH)
				self.assertEqual(result["result"], bundesbank.Result.ADDED)
				self.assertIn("01.01.2027 (web page)", result["message"])
				self.assertIn("data interface", result["message"])
				self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
				self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)

	def test_sources_that_disagree_change_nothing(self):
		self.table(UNTIL_JULY_2026[:-1], base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), self.errors()
		with frozen(), patch(FETCH, side_effect=answers(page=PAGE.replace("3,62", "3,72"))):
			result = base_rates.fetch_now(self.company)
		self.assertEqual(result["result"], bundesbank.Result.REFUSED)
		self.assertIn("01.01.2024", result["message"])
		self.assertEqual(self.stored(), before)
		self.assertEqual(self.errors(), errors + 1)

	def test_a_rate_after_the_next_half_year_on_the_page_changes_nothing(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		before = self.stored()
		with frozen(), patch(FETCH, side_effect=answers(page=PAGE.replace("01.01.2027", "01.01.2072"))):
			self.assertEqual(base_rates.fetch_now(self.company)["result"], bundesbank.Result.REFUSED)
		self.assertEqual(self.stored(), before)

	def test_the_page_is_not_asked_where_the_series_carries_the_half_year(self):
		"""On 15.11.2026 the series carries the current half-year, and 1 January is more than four weeks away."""
		self.table(UNTIL_JULY_2026[:-1], base_rate_auto_update=1, base_rate_last_check=None)
		with frozen("2026-11-15"), patch(FETCH, side_effect=answers()) as fetch:
			result = base_rates.fetch_now(self.company)
		self.assertEqual(fetch.call_args_list, [call(bundesbank.SERIES)])
		self.assertEqual(result["result"], bundesbank.Result.ADDED)
		self.assertEqual(
			frappe.db.get_value(SETTINGS, self.company, "base_rate_source"),
			f"data interface: {bundesbank.SERIES_SOURCE} (added 01.07.2026)",
		)

	def test_a_run_with_neither_source_changes_nothing_and_goes_to_the_error_log(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=1, base_rate_last_check=None)
		before, errors = self.stored(), frappe.db.count("Error Log")
		timeout = requests.ConnectTimeout("timed out")
		with patch(FETCH, side_effect=answers(series=timeout, page=timeout)) as fetch:
			result = base_rates.fetch_now(self.company)
		self.assertEqual(fetch.call_args_list, BOTH)
		self.assertEqual(result["result"], base_rates.UNREACHABLE)
		self.assertEqual(self.stored(), before)
		self.assertIsNone(frappe.db.get_value(SETTINGS, self.company, "base_rate_last_check"))
		self.assertEqual(frappe.db.count("Error Log"), errors + 2)

	def test_fetch_now_refuses_where_the_retrieval_is_switched_off(self):
		self.table(UNTIL_JULY_2026, base_rate_auto_update=0)
		with patch(FETCH, side_effect=answers()) as fetch, self.assertRaises(frappe.ValidationError):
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
			patch(FETCH, side_effect=answers()) as fetch,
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
		with frozen(), patch(FETCH, side_effect=answers()) as fetch:
			base_rates.daily()
		self.assertEqual(fetch.call_args_list, BOTH)
		self.assertEqual(self.stored()[-1], (date(2027, 1, 1), Decimal("2.02")))
		self.assertEqual(len(self.stored(documents.SMALL_COMPANY)), other_rows)

	def test_the_daily_job_fetches_nothing_where_no_company_switched_it_on(self):
		frappe.db.set_value(SETTINGS, {"name": ("is", "set")}, "base_rate_auto_update", 0)
		with patch(FETCH, side_effect=answers()) as fetch:
			base_rates.daily()
		fetch.assert_not_called()

	def test_each_request_asks_only_for_its_source_follows_no_redirect_and_has_a_timeout(self):
		with patch("requests.get", return_value=response(chunks=(SERIES_TEXT.encode("utf-8"),))) as get:
			self.assertEqual(base_rates.fetch(bundesbank.SERIES), SERIES_TEXT.lstrip("\ufeff"))
		self.assertEqual(get.call_args.args, (bundesbank.SERIES_SOURCE,))
		with patch("requests.get", return_value=response()) as get:
			self.assertEqual(base_rates.fetch(bundesbank.PAGE), PAGE)
		get.assert_called_once()
		self.assertEqual(get.call_args.args, (bundesbank.SOURCE,))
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
			(response(chunks=(b"<html>", b"</html>")), [0, base_rates.DEADLINE + 1]),
		):
			with (
				self.subTest(status=found.status_code, clock=clock),
				patch("requests.get", return_value=found),
				patch("briefbote.briefbote.base_rates._seconds", side_effect=clock or [0] * 10),
				self.assertRaises(base_rates.FetchFailed),
			):
				base_rates.fetch(bundesbank.PAGE)
