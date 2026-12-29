"""The base rate from the page of the Deutsche Bundesbank, read from the copy of its table in fixtures/: what the
parser takes from it and every rule that keeps a fetched page from changing the table of a company where it should
not. Nothing here goes to the network."""

import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from briefbote.dunning import bundesbank, interest
from briefbote.dunning.bundesbank import Result, Unreadable
from briefbote.dunning.interest import BaseRate

D = Decimal
PAGE = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz.html").read_text(encoding="utf-8")
NEWEST_ROW = """<tr><td><p class="align--center">2,02 %</p></td><td><p class="align--center">01.01.2027</p></td></tr>"""
JULY_2026_ROW = re.compile(r"<tr><td><p[^>]*>1,52\s*%</p></td><td><p[^>]*>01\.07\.2026</p></td></tr>")
TODAY = date(2026, 12, 29)
MINUS = chr(0x2212)


def page_with(rows: str, heading: str = "gültig ab") -> str:
	return f"<table><tbody><tr><td>aktueller Stand</td><td>{heading}</td></tr>{rows}</tbody></table>"


def row(rate: str, valid_from: str) -> str:
	return f"<tr><td><p>{rate}</p></td><td><p>{valid_from}</p></td></tr>"


FETCHED = bundesbank.parse(PAGE)
BY_DATE = {row.valid_from: row.rate for row in FETCHED}


class ParseTest(TestCase):
	def refusal(self, page: str) -> Unreadable:
		with self.assertRaises(Unreadable) as raised:
			bundesbank.parse(page)
		return raised.exception

	def test_the_page_holds_every_half_year_from_july_2002_to_january_2027(self):
		self.assertEqual(len(FETCHED), 50)
		self.assertEqual(FETCHED[0], BaseRate(date(2002, 7, 1), D("2.47")))
		self.assertEqual(FETCHED[-1], BaseRate(date(2027, 1, 1), D("2.02")))

	def test_the_newest_rows_of_the_page_are_those_the_bundesbank_published(self):
		self.assertEqual(
			FETCHED[-5:],
			(
				BaseRate(date(2025, 1, 1), D("2.27")),
				BaseRate(date(2025, 7, 1), D("1.27")),
				BaseRate(date(2026, 1, 1), D("1.27")),
				BaseRate(date(2026, 7, 1), D("1.52")),
				BaseRate(date(2027, 1, 1), D("2.02")),
			),
		)

	def test_the_page_agrees_with_every_rate_the_app_ships(self):
		for shipped in interest.PUBLISHED:
			with self.subTest(valid_from=shipped.valid_from):
				self.assertEqual(BY_DATE[shipped.valid_from], shipped.rate)

	def test_a_negative_rate_reads_with_the_minus_sign_of_the_page(self):
		"""The page writes U+2212, a word joiner and a narrow no-break space before the digits."""
		self.assertEqual(BY_DATE[date(2022, 7, 1)], D("-0.88"))
		self.assertEqual(BY_DATE[date(2013, 1, 1)], D("-0.13"))
		self.assertEqual(bundesbank.parse(PAGE.replace(MINUS, "-")), FETCHED)

	def test_a_rate_reads_with_a_comma_or_a_point_and_any_minus_sign(self):
		for text, rate in (
			("2,02 %", D("2.02")),
			("2.02 %", D("2.02")),
			("2,02%", D("2.02")),
			("-0,88 %", D("-0.88")),
			(f"{MINUS} 0,88 %", D("-0.88")),
			(f"{chr(0x2013)} 0,88 %", D("-0.88")),
			(f"{chr(0x2012)} 0,88 %", D("-0.88")),
			(f"{chr(0xFE63)} 0,88 %", D("-0.88")),
			(f"{chr(0xFF0D)}0,88{chr(0xA0)}%", D("-0.88")),
			("+1,5 %", D("1.5")),
			("0 %", D("0")),
		):
			with self.subTest(text=text):
				self.assertEqual(
					bundesbank.parse(page_with(row(text, "01.07.2026"))), (BaseRate(date(2026, 7, 1), rate),)
				)

	def test_a_row_whose_rate_is_no_decimal_in_percent_refuses_the_page(self):
		"""A footnote or a changed notation must not let the row drop out unnoticed."""
		for text in (
			"",
			"2,02",
			"n. v.",
			"2,02,1 %",
			"1e2 %",
			"--1 %",
			"2, %",
			",5 %",
			"2,02 ‰",
			"2,02 %¹",
			"2,02 %*",
		):
			with self.subTest(text=text):
				refusal = self.refusal(page_with(row(text, "01.07.2026")))
				self.assertEqual(refusal.reason, bundesbank.UNREADABLE_ROW)
				self.assertIn("01.07.2026", refusal.values[0])

	def test_a_row_whose_date_is_no_first_of_january_or_july_from_2002_refuses_the_page(self):
		for text in (
			"02.01.2027",
			"01.02.2027",
			"01.06.2027",
			"31.12.2026",
			"1.1.2027",
			"2027-01-01",
			"30.02.2027",
			"01.01.0000",
			"01.07.1999",
			"01.01.2027¹",
			"",
		):
			with self.subTest(text=text):
				self.assertEqual(
					self.refusal(page_with(row("2,02 %", text))).reason, bundesbank.UNREADABLE_ROW
				)

	def test_the_year_zero_refuses_the_copy_of_the_page_instead_of_failing(self):
		self.assertEqual(
			self.refusal(PAGE.replace("01.01.2027", "01.01.0000")).reason, bundesbank.UNREADABLE_ROW
		)

	def test_a_row_with_more_or_fewer_cells_than_rate_and_date_refuses_the_page(self):
		for rows in (
			"<tr><td>2,02 %</td></tr>",
			"<tr><td>2,02 %</td><td>01.01.2027</td><td>1,52 %</td></tr>",
			"<tr><td>01.01.2027</td><td>01.07.2026</td></tr>",
		):
			with self.subTest(rows=rows):
				self.assertEqual(self.refusal(page_with(rows)).reason, bundesbank.UNREADABLE_ROW)

	def test_the_cells_may_stand_in_either_order(self):
		self.assertEqual(
			bundesbank.parse(page_with("<tr><th>01.01.2027</th><td>2,02 %</td></tr>")),
			(BaseRate(date(2027, 1, 1), D("2.02")),),
		)

	def test_a_rate_outside_the_plausible_band_refuses_the_page(self):
		for text in ("15,01 %", "-5,01 %", "202 %"):
			with self.subTest(text=text):
				refusal = self.refusal(page_with(row(text, "01.01.2027")))
				self.assertEqual(refusal.reason, bundesbank.IMPLAUSIBLE_RATE)
				self.assertEqual(refusal.values[1:], (date(2027, 1, 1), D(-5), D(15)))
		for text in ("15 %", "-5 %"):
			with self.subTest(text=text):
				self.assertEqual(len(bundesbank.parse(page_with(row(text, "01.01.2027")))), 1)
		self.assertEqual(self.refusal(PAGE.replace("2,02 %", "20,2 %")).reason, bundesbank.IMPLAUSIBLE_RATE)

	def test_only_a_table_with_the_column_gueltig_ab_is_read(self):
		for page in (
			"",
			"<html><body>Wartungsarbeiten</body></html>",
			"<p>2,02 %</p><p>01.01.2027</p>",
			page_with(row("2,02 %", "01.01.2027"), heading="Datum"),
			page_with(""),
			PAGE[: PAGE.find("<table")],
		):
			with self.subTest(page=page[:60]):
				self.assertEqual(self.refusal(page).reason, bundesbank.NO_TABLE)

	def test_another_table_of_the_page_adds_no_row(self):
		"""A second table without the column, such as a forecast, is no source of base rates."""
		other = (
			"<table><tr><td>Prognose</td><td>ab</td></tr><tr><td>7,02 %</td><td>01.07.2027</td></tr></table>"
		)
		self.assertEqual(bundesbank.parse(other + PAGE + other), FETCHED)

	def test_two_tables_with_the_column_refuse_the_page(self):
		refusal = self.refusal(PAGE + page_with(row("7,02 %", "01.07.2027")))
		self.assertEqual((refusal.reason, refusal.values), (bundesbank.SEVERAL_TABLES, (2,)))

	def test_a_table_nested_in_a_cell_keeps_its_rows(self):
		nested = f"<table><tr><td>{page_with(row('2,02 %', '01.01.2027'))}</td></tr></table>"
		self.assertEqual(bundesbank.parse(nested), (BaseRate(date(2027, 1, 1), D("2.02")),))

	def test_the_same_row_twice_reads_once(self):
		self.assertEqual(
			bundesbank.parse(page_with(row("2,02 %", "01.01.2027") * 2)),
			(BaseRate(date(2027, 1, 1), D("2.02")),),
		)

	def test_two_rates_for_one_date_both_stay_for_the_decision(self):
		self.assertEqual(
			bundesbank.parse(page_with(row("2,02 %", "01.01.2027") + row("2,12 %", "01.01.2027"))),
			(BaseRate(date(2027, 1, 1), D("2.02")), BaseRate(date(2027, 1, 1), D("2.12"))),
		)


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
		"""Older rows of the page the table lacks are no business of the retrieval; the table of a company keeps what
		it was given."""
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

	def test_an_empty_table_takes_every_rate_of_the_page(self):
		decision = decide((), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.ADDED, FETCHED))

	def test_a_stored_rate_the_page_contradicts_refuses_the_whole_retrieval(self):
		"""The table is never overwritten: where the page and the table disagree on a date, someone has to look."""
		stored = (*STORED[:-1], BaseRate(date(2026, 7, 1), D("1.62")))
		decision = decide(stored, FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(decision.reason, bundesbank.CONTRADICTS)
		self.assertEqual(decision.values, ((date(2026, 7, 1),),))

	def test_every_contradicted_date_is_named(self):
		stored = (BaseRate(date(2025, 1, 1), D("2.37")), BaseRate(date(2026, 1, 1), D("1.17")))
		self.assertEqual(decide(stored, FETCHED).values, ((date(2025, 1, 1), date(2026, 1, 1)),))

	def test_a_stored_date_the_page_does_not_hold_contradicts_nothing(self):
		stored = (BaseRate(date(2001, 7, 1), D("3.62")), *STORED)
		self.assertEqual(decide(stored, FETCHED).result, Result.ADDED)

	def test_a_page_with_two_rates_for_one_date_is_refused(self):
		decision = decide(STORED, (*FETCHED, BaseRate(date(2027, 1, 1), D("2.12"))))
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.TWICE))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_a_page_with_fewer_rows_than_a_handful_is_refused(self):
		for count in range(bundesbank.MIN_ROWS):
			with self.subTest(count=count):
				decision = decide(STORED[:-1], FETCHED[len(FETCHED) - count :])
				self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
				self.assertEqual(decision.reason, bundesbank.TOO_FEW)
				self.assertEqual(decision.values, (count, bundesbank.MIN_ROWS))
		self.assertEqual(decide(STORED[:-1], FETCHED[-bundesbank.MIN_ROWS :]).result, Result.ADDED)

	def test_a_rate_valid_after_the_next_half_year_is_refused(self):
		"""A typo such as 2072 would otherwise end every later warning about a missing half-year."""
		typo = bundesbank.parse(PAGE.replace("01.01.2027", "01.01.2072"))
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
		from_page = bundesbank.parse(JULY_2026_ROW.sub("", PAGE))
		self.assertEqual(from_page, WITHOUT_JULY_2026)
		self.assertEqual(decide(STORED[:-1], from_page).reason, bundesbank.GAP)
		self.assertEqual(decide((), WITHOUT_JULY_2026).reason, bundesbank.GAP)

	def test_a_page_that_lacks_only_the_next_half_year_entered_by_hand_is_nothing_new(self):
		"""Someone entered the rate before the page shows it; that is no reason for an entry in the Error Log."""
		by_hand = (*STORED, BaseRate(date(2027, 1, 1), D("2.02")))
		decision = decide(by_hand, FETCHED[:-1])
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))

	def test_a_page_older_than_the_table_by_more_than_one_half_year_is_refused(self):
		ahead = (*STORED, BaseRate(date(2027, 1, 1), D("2.02")), BaseRate(date(2027, 7, 1), D("2.02")))
		decision = decide(ahead, FETCHED[:-1], today=date(2027, 3, 1))
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(
			(decision.reason, decision.values), (bundesbank.OLDER, (date(2026, 7, 1), date(2027, 7, 1)))
		)

	def test_the_parsed_copy_of_the_page_mutated_keeps_every_rule(self):
		"""The rules hold for what the parser reads from a changed page, not only for rows built by hand."""
		contradicting = bundesbank.parse(PAGE.replace("1,52", "1,62"))
		self.assertEqual(decide(STORED, contradicting).reason, bundesbank.CONTRADICTS)
		without_newest = PAGE.replace(NEWEST_ROW, "")
		self.assertNotEqual(without_newest, PAGE)
		self.assertEqual(decide(STORED, bundesbank.parse(without_newest)).result, Result.NOTHING_NEW)
		self.assertEqual(
			decide((*STORED, FETCHED[-1]), bundesbank.parse(without_newest)).result, Result.NOTHING_NEW
		)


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
	def test_the_warning_of_a_missing_half_year_names_half_year_newest_row_and_the_page(self):
		for placeholder in ("{0}", "{1}", "{2}"):
			with self.subTest(placeholder=placeholder):
				self.assertIn(placeholder, interest.MISSING_HALF_YEAR)

	def test_the_source_is_the_page_of_the_bundesbank_on_the_base_rate(self):
		self.assertEqual(
			bundesbank.SOURCE,
			"https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820",
		)

	def test_the_half_year_after_a_day(self):
		self.assertEqual(bundesbank.following(date(2026, 1, 1)), date(2026, 7, 1))
		self.assertEqual(bundesbank.following(date(2026, 7, 1)), date(2027, 1, 1))


SERIES_TEXT = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz_zeitreihe.csv").read_text(
	encoding="utf-8"
)
SERIES_ROWS = bundesbank.parse_series(SERIES_TEXT)
HEAD_LINES = 9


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

	def test_the_series_agrees_with_the_page_and_with_every_shipped_rate(self):
		by_series = {row.valid_from: row.rate for row in SERIES_ROWS}
		common = sorted(set(by_series) & set(BY_DATE))
		self.assertEqual(len(common), 49)
		self.assertEqual([by_series[day] for day in common], [BY_DATE[day] for day in common])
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


class PageNeededTest(TestCase):
	"""The page is asked only for a half-year the series does not carry yet: the current one, and in the last four
	weeks before 1 January or 1 July the coming one."""

	def test_the_page_is_asked_where_the_series_lacks_the_current_half_year(self):
		self.assertTrue(bundesbank.page_needed(date(2026, 7, 1), date(2027, 1, 5)))
		self.assertTrue(bundesbank.page_needed(None, date(2026, 9, 1)))
		self.assertFalse(bundesbank.page_needed(date(2027, 1, 1), date(2027, 1, 5)))

	def test_in_the_last_four_weeks_before_a_half_year_the_page_is_asked_for_it(self):
		self.assertTrue(bundesbank.page_needed(date(2026, 7, 1), date(2026, 12, 29)))
		self.assertTrue(bundesbank.page_needed(date(2026, 7, 1), date(2026, 12, 4)))
		self.assertFalse(bundesbank.page_needed(date(2026, 7, 1), date(2026, 12, 3)))
		self.assertFalse(bundesbank.page_needed(date(2027, 1, 1), date(2026, 12, 29)))
		self.assertTrue(bundesbank.page_needed(date(2026, 1, 1), date(2026, 6, 15)))


class CombineTest(TestCase):
	def test_the_page_adds_only_the_half_years_after_the_newest_of_the_series(self):
		combined = bundesbank.combine(SERIES_ROWS, FETCHED)
		self.assertEqual(combined.reason, "")
		self.assertEqual(combined.rows, (*SERIES_ROWS, BaseRate(date(2027, 1, 1), D("2.02"))))
		self.assertEqual(combined.origin[date(2027, 1, 1)], bundesbank.PAGE)
		self.assertEqual(combined.origin[date(2026, 7, 1)], bundesbank.SERIES)
		self.assertEqual(set(combined.origin.values()), {bundesbank.SERIES, bundesbank.PAGE})

	def test_an_older_half_year_only_the_page_names_is_not_taken(self):
		series = (BaseRate(date(2026, 1, 1), D("1.27")), BaseRate(date(2026, 7, 1), D("1.52")))
		page = (BaseRate(date(2025, 7, 1), D("1.27")), *series, BaseRate(date(2027, 1, 1), D("2.02")))
		self.assertEqual(
			[row.valid_from for row in bundesbank.combine(series, page).rows],
			[date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)],
		)

	def test_sources_that_name_different_rates_for_a_half_year_are_refused(self):
		combined = bundesbank.combine(SERIES_ROWS, bundesbank.parse(PAGE.replace("1,52", "1,62")))
		self.assertEqual(
			(combined.reason, combined.values), (bundesbank.SOURCES_DISAGREE, ((date(2026, 7, 1),),))
		)
		self.assertEqual(combined.rows, ())
		older = bundesbank.combine(SERIES_ROWS, bundesbank.parse(PAGE.replace("3,62", "3,72")))
		self.assertEqual(older.values, ((date(2024, 1, 1),),))

	def test_each_source_alone_gives_its_own_rows(self):
		alone = bundesbank.combine(SERIES_ROWS, None)
		self.assertEqual((alone.rows, set(alone.origin.values())), (SERIES_ROWS, {bundesbank.SERIES}))
		page = bundesbank.combine(None, FETCHED)
		self.assertEqual((page.rows, set(page.origin.values())), (FETCHED, {bundesbank.PAGE}))

	def test_the_combined_rows_keep_every_rule_against_the_table(self):
		combined = bundesbank.combine(SERIES_ROWS, FETCHED)
		decision = decide(STORED, combined.rows)
		self.assertEqual(decision.rows, (BaseRate(date(2027, 1, 1), D("2.02")),))
		self.assertEqual(
			decide(STORED, bundesbank.combine(SERIES_ROWS, None).rows).result, Result.NOTHING_NEW
		)

	def test_the_series_comes_from_the_documented_web_service(self):
		self.assertEqual(
			bundesbank.SERIES_SOURCE,
			"https://api.statistiken.bundesbank.de/rest/data/BBIN1/M.DE.BBK.BBKBAS2.EUR.ME?format=csv&lang=de",
		)
