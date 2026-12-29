"""The base rate from the data interface of the Deutsche Bundesbank, read from the copy of its time series in
fixtures/: what the parser takes from it and every rule that keeps the series from changing the table of a company
where it should not. Nothing here goes to the network, and no test depends on the date it runs on."""

import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from briefbote.dunning import bundesbank, interest
from briefbote.dunning.bundesbank import Result, Unreadable
from briefbote.dunning.interest import BaseRate

D = Decimal
TODAY = date(2026, 12, 29)
MINUS = chr(0x2212)
SERIES_TEXT = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv").read_text(
	encoding="utf-8"
)
SERIES_ROWS = bundesbank.parse_series(SERIES_TEXT)
HEAD_LINES = 9
# The series as it will read once it reaches January 2027.
JANUARY_2027 = "2027-01;2,02;\n"
FETCHED = bundesbank.parse_series(SERIES_TEXT + JANUARY_2027)
SECOND_HALF_2026 = re.compile(r"^2026-(07|08|09|10|11|12);1,52;.*\n", re.MULTILINE)
STORED = tuple(row for row in FETCHED if date(2023, 1, 1) <= row.valid_from <= date(2026, 7, 1))
WITHOUT_JULY_2026 = tuple(row for row in FETCHED if row.valid_from != date(2026, 7, 1))


def decide(stored, fetched, today=TODAY):
	return bundesbank.decide(stored, fetched, today)


class DecideTest(TestCase):
	def test_the_rate_of_a_new_half_year_is_appended(self):
		decision = decide(STORED, FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(decision.rows, (BaseRate(date(2027, 1, 1), D("2.02")),))

	def test_only_dates_after_the_newest_stored_one_are_appended(self):
		"""Older half-years of the series the table lacks are no business of the retrieval; the table of a company
		keeps what it was given."""
		self.assertEqual(decide(STORED[-2:], FETCHED).rows, (BaseRate(date(2027, 1, 1), D("2.02")),))

	def test_several_new_half_years_are_appended_in_their_order(self):
		decision = decide(STORED[:-2], FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(
			[row.valid_from for row in decision.rows], [date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)]
		)

	def test_a_table_that_holds_the_newest_rate_gets_nothing(self):
		decision = decide((*STORED, FETCHED[-1]), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))

	def test_an_empty_table_takes_every_half_year_of_the_series(self):
		decision = decide((), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.ADDED, FETCHED))

	def test_a_series_that_lacks_the_current_half_year_adds_nothing(self):
		"""The series carries a half-year only from its month on; until then a run adds nothing, and the check warns
		about the missing half-year."""
		on = date(2027, 1, 5)
		decision = decide(STORED, SERIES_ROWS, today=on)
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))
		self.assertEqual(interest.missing_half_year(STORED, on), date(2027, 1, 1))

	def test_a_rate_entered_by_hand_before_the_series_carries_it_is_nothing_new(self):
		"""Someone entered the announced rate before the series shows it; that is no reason for an entry in the Error
		Log, and once the series carries the same rate, still nothing new."""
		by_hand = (*STORED, BaseRate(date(2027, 1, 1), D("2.02")))
		self.assertEqual(decide(by_hand, SERIES_ROWS).result, Result.NOTHING_NEW)
		self.assertEqual(decide(by_hand, FETCHED).result, Result.NOTHING_NEW)

	def test_a_rate_entered_by_hand_that_the_series_contradicts_is_refused(self):
		by_hand = (*STORED, BaseRate(date(2027, 1, 1), D("2.12")))
		decision = decide(by_hand, FETCHED)
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.CONTRADICTS))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_a_stored_rate_the_series_contradicts_refuses_the_whole_retrieval(self):
		"""The table is never overwritten: where the series and the table disagree on a date, someone has to look."""
		stored = (*STORED[:-1], BaseRate(date(2026, 7, 1), D("1.62")))
		decision = decide(stored, FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(decision.reason, bundesbank.CONTRADICTS)
		self.assertEqual(decision.values, ((date(2026, 7, 1),),))

	def test_every_contradicted_date_is_named(self):
		stored = (BaseRate(date(2025, 1, 1), D("2.37")), BaseRate(date(2026, 1, 1), D("1.17")))
		self.assertEqual(decide(stored, FETCHED).values, ((date(2025, 1, 1), date(2026, 1, 1)),))

	def test_a_stored_date_the_series_does_not_hold_contradicts_nothing(self):
		stored = (BaseRate(date(2001, 7, 1), D("3.62")), *STORED)
		self.assertEqual(decide(stored, FETCHED).result, Result.ADDED)

	def test_rows_with_two_rates_for_one_date_are_refused(self):
		decision = decide(STORED, (*FETCHED, BaseRate(date(2027, 1, 1), D("2.12"))))
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.TWICE))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_fewer_rows_than_a_handful_are_refused(self):
		for count in range(bundesbank.MIN_ROWS):
			with self.subTest(count=count):
				decision = decide(STORED[:-1], FETCHED[len(FETCHED) - count :])
				self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
				self.assertEqual(decision.reason, bundesbank.TOO_FEW)
				self.assertEqual(decision.values, (count, bundesbank.MIN_ROWS))
		self.assertEqual(decide(STORED[:-1], FETCHED[-bundesbank.MIN_ROWS :]).result, Result.ADDED)

	def test_a_rate_valid_after_the_next_half_year_is_refused(self):
		"""An error such as 2072 would otherwise end every later warning about a missing half-year."""
		typo = bundesbank.parse_series(SERIES_TEXT + "2072-01;2,02;\n")
		decision = decide(STORED, typo)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.FUTURE, (date(2072, 1, 1), date(2027, 1, 1)))
		)
		early = decide(STORED, FETCHED, today=date(2026, 6, 30))
		self.assertEqual(
			(early.reason, early.values), (bundesbank.FUTURE, (date(2027, 1, 1), date(2026, 7, 1)))
		)
		self.assertEqual(decide(STORED, FETCHED, today=date(2026, 7, 1)).result, Result.ADDED)

	def test_a_half_year_missing_between_the_table_and_the_new_rows_is_refused(self):
		decision = decide(STORED[:-1], WITHOUT_JULY_2026)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.GAP, (date(2026, 1, 1), date(2027, 1, 1)))
		)
		from_series = bundesbank.parse_series(SECOND_HALF_2026.sub("", SERIES_TEXT) + JANUARY_2027)
		self.assertEqual(from_series, WITHOUT_JULY_2026)
		self.assertEqual(decide(STORED[:-1], from_series).reason, bundesbank.GAP)
		self.assertEqual(decide((), WITHOUT_JULY_2026).reason, bundesbank.GAP)

	def test_rows_older_than_the_table_by_more_than_one_half_year_are_refused(self):
		ahead = (*STORED, BaseRate(date(2027, 1, 1), D("2.02")), BaseRate(date(2027, 7, 1), D("2.02")))
		decision = decide(ahead, SERIES_ROWS, today=date(2027, 3, 1))
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.OLDER, (date(2026, 7, 1), date(2027, 7, 1)))
		)

	def test_the_parsed_copy_of_the_series_mutated_keeps_every_rule(self):
		"""The rules hold for what the parser reads from a changed series, not only for rows built by hand."""
		contradicting = bundesbank.parse_series(SERIES_TEXT.replace(";1,52;", ";1,62;"))
		self.assertEqual(decide(STORED, contradicting).reason, bundesbank.CONTRADICTS)
		self.assertEqual(decide(STORED, SERIES_ROWS).result, Result.NOTHING_NEW)


class RetrievalOverdueTest(TestCase):
	NOW = datetime(2027, 1, 20, 9, 0)
	LONG_AGO = datetime(2026, 1, 1)

	def test_a_retrieval_that_has_not_succeeded_for_more_than_a_week_is_overdue(self):
		self.assertTrue(
			bundesbank.retrieval_overdue(True, datetime(2027, 1, 13, 8, 59), self.LONG_AGO, self.NOW)
		)
		self.assertTrue(bundesbank.retrieval_overdue(True, None, self.LONG_AGO, self.NOW))
		self.assertTrue(bundesbank.retrieval_overdue(True, None, None, self.NOW))

	def test_a_retrieval_within_the_week_is_not(self):
		self.assertFalse(
			bundesbank.retrieval_overdue(True, datetime(2027, 1, 13, 9, 0), self.LONG_AGO, self.NOW)
		)
		self.assertFalse(bundesbank.retrieval_overdue(True, self.NOW, None, self.NOW))

	def test_the_week_counts_from_switching_on_where_that_is_later(self):
		"""Right after switching on, the first daily run has not had its chance yet."""
		yesterday = datetime(2027, 1, 19, 9, 0)
		self.assertFalse(bundesbank.retrieval_overdue(True, None, yesterday, self.NOW))
		self.assertFalse(bundesbank.retrieval_overdue(True, self.LONG_AGO, yesterday, self.NOW))

	def test_without_the_automatic_retrieval_nothing_is_overdue(self):
		self.assertFalse(bundesbank.retrieval_overdue(False, None, None, self.NOW))
		self.assertFalse(bundesbank.retrieval_overdue(False, self.LONG_AGO, self.LONG_AGO, self.NOW))


class TextsTest(TestCase):
	def test_the_warning_of_a_missing_half_year_names_half_year_newest_row_and_the_announcement(self):
		for placeholder in ("{0}", "{1}", "{2}"):
			with self.subTest(placeholder=placeholder):
				self.assertIn(placeholder, interest.MISSING_HALF_YEAR)

	def test_the_warning_names_the_page_on_which_the_bundesbank_announces_the_rate(self):
		self.assertEqual(
			bundesbank.ANNOUNCEMENT,
			"https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820",
		)

	def test_the_series_comes_from_the_documented_web_service(self):
		self.assertEqual(
			bundesbank.SERIES_SOURCE,
			"https://api.statistiken.bundesbank.de/rest/data/BBIN1/M.DE.BBK.BBKBAS2.EUR.ME?format=csv&lang=de",
		)

	def test_the_half_year_after_a_day(self):
		self.assertEqual(bundesbank.following(date(2026, 1, 1)), date(2026, 7, 1))
		self.assertEqual(bundesbank.following(date(2026, 7, 1)), date(2027, 1, 1))


class SeriesParseTest(TestCase):
	def refusal(self, text: str) -> Unreadable:
		with self.assertRaises(Unreadable) as raised:
			bundesbank.parse_series(text)
		return raised.exception

	def test_the_series_holds_every_half_year_from_january_2002_to_july_2026(self):
		self.assertEqual(len(SERIES_ROWS), 50)
		self.assertEqual(SERIES_ROWS[0], BaseRate(date(2002, 1, 1), D("2.57")))
		self.assertEqual(SERIES_ROWS[-1], BaseRate(date(2026, 7, 1), D("1.52")))
		self.assertTrue(
			all(row.valid_from.day == 1 and row.valid_from.month in (1, 7) for row in SERIES_ROWS)
		)

	def test_the_series_agrees_with_every_shipped_rate_but_the_newest(self):
		"""On 29.12.2026 the series ended with December 2026: the rate from 1 January 2027 was announced, but the
		series carried it only from its month on."""
		by_series = {row.valid_from: row.rate for row in SERIES_ROWS}
		for shipped in interest.PUBLISHED[:-1]:
			with self.subTest(valid_from=shipped.valid_from):
				self.assertEqual(by_series[shipped.valid_from], shipped.rate)
		self.assertNotIn(date(2027, 1, 1), by_series)

	def test_the_series_reads_with_windows_line_ends_and_any_minus_sign(self):
		self.assertEqual(bundesbank.parse_series(SERIES_TEXT.replace("\n", "\r\n")), SERIES_ROWS)
		self.assertEqual(bundesbank.parse_series(SERIES_TEXT.replace(";-0,", f";{MINUS}0,")), SERIES_ROWS)

	def test_an_answer_that_is_not_the_series_of_the_base_rate_is_refused(self):
		for text in (
			"",
			"<html><body>Wartungsarbeiten</body></html>",
			SERIES_TEXT.replace("BBIN1.M.DE.BBK.BBKBAS2.EUR.ME;", "BBIN1.M.DE.BBK.BBKBAS1.EUR.ME;", 1),
			SERIES_TEXT.replace("Basiszinssatz gemäß BGB", "Basiszinssatz gemäß DÜG", 1),
		):
			with self.subTest(text=text[:40]):
				self.assertEqual(self.refusal(text).reason, bundesbank.SERIES_FOREIGN)

	def test_a_value_that_is_no_base_rate_is_refused(self):
		for line, values in (
			("2026-12;n. v.;", ("2026-12", "n. v.")),
			("2026-12;;", ("2026-12", "")),
			("2026-12;1,52 %;", ("2026-12", "1,52 %")),
			("2026-13;1,52;", ("2026-13", "1,52")),
			("2001-12;3,62;", ("2001-12", "3,62")),
		):
			with self.subTest(line=line):
				refusal = self.refusal(SERIES_TEXT.replace("2026-12;1,52;", line))
				self.assertEqual((refusal.reason, refusal.values), (bundesbank.SERIES_UNREADABLE, values))

	def test_a_value_outside_the_plausible_band_is_refused(self):
		refusal = self.refusal(SERIES_TEXT.replace("2026-12;1,52;", "2026-12;15,52;"))
		self.assertEqual(refusal.reason, bundesbank.SERIES_IMPLAUSIBLE)
		self.assertEqual(refusal.values, (D("15.52"), "2026-12", D(-5), D(15)))

	def test_months_of_one_half_year_with_different_rates_are_refused(self):
		for text in (
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,62;"),
			SERIES_TEXT.replace("2026-12;1,52;", "2026-12;1,52;\n2026-12;1,62;"),
		):
			with self.subTest(text=text[-30:]):
				refusal = self.refusal(text)
				self.assertEqual(
					(refusal.reason, refusal.values), (bundesbank.SERIES_MONTHS_DIFFER, (date(2026, 7, 1),))
				)

	def test_a_half_year_without_its_first_month_is_refused(self):
		refusal = self.refusal(SERIES_TEXT.replace("2026-07;1,52;Bemerkung\n", ""))
		self.assertEqual((refusal.reason, refusal.values), (bundesbank.SERIES_NO_START, ("2026-08",)))

	def test_a_series_with_too_few_months_is_refused(self):
		lines = SERIES_TEXT.splitlines()
		months = [line for line in lines if re.match(r"\d{4}-\d{2};", line)]
		short = "\n".join(lines[:HEAD_LINES] + months[-(bundesbank.MIN_MONTHS - 1) :])
		refusal = self.refusal(short)
		self.assertEqual(
			(refusal.reason, refusal.values), (bundesbank.SERIES_TOO_FEW, (29, bundesbank.MIN_MONTHS))
		)
		enough = "\n".join(lines[:HEAD_LINES] + months[-36:])
		self.assertEqual(len(bundesbank.parse_series(enough)), 6)
