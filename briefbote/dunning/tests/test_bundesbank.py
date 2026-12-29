"""The base rate from the page of the Deutsche Bundesbank, read from the copy of its table in fixtures/: what the
parser takes from it and every rule that keeps a fetched page from changing the table of a company where it should
not. Nothing here goes to the network."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from briefbote.dunning import bundesbank, interest
from briefbote.dunning.bundesbank import Result
from briefbote.dunning.interest import BaseRate

D = Decimal
PAGE = (Path(__file__).parent / "fixtures" / "bundesbank_basiszinssatz.html").read_text(encoding="utf-8")
NEWEST_ROWS = """<tr><td><p class="align--center">2,02 %</p></td><td><p class="align--center">01.01.2027</p></td></tr>"""


def page_with(rows: str) -> str:
	return f"<table><tbody><tr><td>aktueller Stand</td><td>gültig ab</td></tr>{rows}</tbody></table>"


def row(rate: str, valid_from: str) -> str:
	return f"<tr><td><p>{rate}</p></td><td><p>{valid_from}</p></td></tr>"


FETCHED = bundesbank.parse(PAGE)
MINUS = chr(0x2212)
BY_DATE = {row.valid_from: row.rate for row in FETCHED}


class ParseTest(TestCase):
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

	def test_a_row_whose_rate_is_no_decimal_in_percent_is_left_out(self):
		for text in ("", "2,02", "n. v.", "2,02,1 %", "1e2 %", "--1 %", "2, %", ",5 %", "2,02 ‰"):
			with self.subTest(text=text):
				self.assertEqual(bundesbank.parse(page_with(row(text, "01.07.2026"))), ())

	def test_only_a_first_of_january_or_july_is_a_date_of_the_base_rate(self):
		for text in (
			"02.01.2027",
			"01.02.2027",
			"01.06.2027",
			"31.12.2026",
			"1.1.2027",
			"2027-01-01",
			"30.02.2027",
			"",
		):
			with self.subTest(text=text):
				self.assertEqual(bundesbank.parse(page_with(row("2,02 %", text))), ())
		self.assertEqual(
			bundesbank.parse(page_with(row("2,02 %", "01.01.2027")))[0].valid_from, date(2027, 1, 1)
		)

	def test_a_row_with_more_or_fewer_cells_than_rate_and_date_is_left_out(self):
		self.assertEqual(bundesbank.parse(page_with("<tr><td>2,02 %</td></tr>")), ())
		self.assertEqual(
			bundesbank.parse(page_with("<tr><td>2,02 %</td><td>01.01.2027</td><td>1,52 %</td></tr>")), ()
		)
		self.assertEqual(bundesbank.parse(page_with("<tr><td>01.01.2027</td><td>01.07.2026</td></tr>")), ())

	def test_the_cells_may_stand_in_either_order(self):
		self.assertEqual(
			bundesbank.parse(page_with("<tr><th>01.01.2027</th><td>2,02 %</td></tr>")),
			(BaseRate(date(2027, 1, 1), D("2.02")),),
		)

	def test_text_outside_a_cell_of_a_row_is_no_rate(self):
		self.assertEqual(bundesbank.parse("<p>2,02 %</p><p>01.01.2027</p>"), ())
		self.assertEqual(bundesbank.parse(""), ())
		self.assertEqual(bundesbank.parse("<html><body>Wartungsarbeiten</body></html>"), ())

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


class DecideTest(TestCase):
	def test_the_rate_of_a_new_half_year_is_appended(self):
		decision = bundesbank.decide(STORED, FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(decision.rows, (BaseRate(date(2027, 1, 1), D("2.02")),))

	def test_only_dates_after_the_newest_stored_one_are_appended(self):
		"""Older rows of the page the table lacks are no business of the retrieval; the table of a company keeps what
		it was given."""
		decision = bundesbank.decide(STORED[-2:], FETCHED)
		self.assertEqual(decision.rows, (BaseRate(date(2027, 1, 1), D("2.02")),))

	def test_several_new_half_years_are_appended_in_their_order(self):
		decision = bundesbank.decide(STORED[:-2], FETCHED)
		self.assertEqual(decision.result, Result.ADDED)
		self.assertEqual(
			[row.valid_from for row in decision.rows], [date(2026, 1, 1), date(2026, 7, 1), date(2027, 1, 1)]
		)

	def test_a_table_that_holds_the_newest_rate_gets_nothing(self):
		decision = bundesbank.decide((*STORED, FETCHED[-1]), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.NOTHING_NEW, ()))

	def test_an_empty_table_takes_every_rate_of_the_page(self):
		decision = bundesbank.decide((), FETCHED)
		self.assertEqual((decision.result, decision.rows), (Result.ADDED, FETCHED))

	def test_a_stored_rate_the_page_contradicts_refuses_the_whole_retrieval(self):
		"""The table is never overwritten: where the page and the table disagree on a date, someone has to look."""
		stored = (*STORED[:-1], BaseRate(date(2026, 7, 1), D("1.62")))
		decision = bundesbank.decide(stored, FETCHED)
		self.assertEqual(decision.result, Result.REFUSED)
		self.assertEqual(decision.rows, ())
		self.assertEqual(decision.reason, bundesbank.CONTRADICTS)
		self.assertEqual(decision.values, ((date(2026, 7, 1),),))

	def test_every_contradicted_date_is_named(self):
		stored = (BaseRate(date(2025, 1, 1), D("2.37")), BaseRate(date(2026, 1, 1), D("1.17")))
		decision = bundesbank.decide(stored, FETCHED)
		self.assertEqual(decision.values, ((date(2025, 1, 1), date(2026, 1, 1)),))

	def test_a_stored_date_the_page_does_not_hold_contradicts_nothing(self):
		stored = (*STORED, BaseRate(date(2001, 7, 1), D("3.62")))
		self.assertEqual(bundesbank.decide(stored, FETCHED).result, Result.ADDED)

	def test_a_page_with_two_rates_for_one_date_is_refused(self):
		fetched = (*FETCHED, BaseRate(date(2027, 1, 1), D("2.12")))
		decision = bundesbank.decide(STORED, fetched)
		self.assertEqual((decision.result, decision.reason), (Result.REFUSED, bundesbank.TWICE))
		self.assertEqual(decision.values, ((date(2027, 1, 1),),))

	def test_a_page_with_fewer_rows_than_a_handful_is_refused(self):
		for count in range(bundesbank.MIN_ROWS):
			with self.subTest(count=count):
				decision = bundesbank.decide(STORED[:-1], FETCHED[len(FETCHED) - count :])
				self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
				self.assertEqual(decision.reason, bundesbank.TOO_FEW)
				self.assertEqual(decision.values, (count, bundesbank.MIN_ROWS))
		self.assertEqual(bundesbank.decide(STORED[:-1], FETCHED[-bundesbank.MIN_ROWS :]).result, Result.ADDED)

	def test_a_page_whose_newest_row_is_older_than_the_newest_stored_one_is_refused(self):
		decision = bundesbank.decide((*STORED, FETCHED[-1]), FETCHED[:-1])
		self.assertEqual((decision.result, decision.rows), (Result.REFUSED, ()))
		self.assertEqual(decision.reason, bundesbank.OLDER)
		self.assertEqual(decision.values, (date(2026, 7, 1), date(2027, 1, 1)))

	def test_the_parsed_copy_of_the_page_mutated_keeps_every_rule(self):
		"""The rules hold for what the parser reads from a changed page, not only for rows built by hand."""
		contradicting = PAGE.replace("1,52", "1,62")
		self.assertEqual(bundesbank.decide(STORED, bundesbank.parse(contradicting)).result, Result.REFUSED)
		without_newest = PAGE.replace(NEWEST_ROWS, "")
		self.assertNotEqual(without_newest, PAGE)
		self.assertEqual(
			bundesbank.decide(STORED, bundesbank.parse(without_newest)).result, Result.NOTHING_NEW
		)
		self.assertEqual(
			bundesbank.decide((*STORED, FETCHED[-1]), bundesbank.parse(without_newest)).reason,
			bundesbank.OLDER,
		)
		misdated = PAGE.replace("01.01.2027", "02.01.2027")
		self.assertEqual(bundesbank.decide(STORED, bundesbank.parse(misdated)).result, Result.NOTHING_NEW)
		hyphen = PAGE.replace(MINUS, "-")
		self.assertEqual(bundesbank.parse(hyphen), FETCHED)
		self.assertEqual(
			bundesbank.decide(STORED, bundesbank.parse(PAGE[: PAGE.find("<table")])).reason,
			bundesbank.TOO_FEW,
		)


class RetrievalOverdueTest(TestCase):
	NOW = datetime(2027, 1, 20, 9, 0)

	def test_a_retrieval_that_has_not_succeeded_for_more_than_a_week_is_overdue(self):
		self.assertTrue(bundesbank.retrieval_overdue(True, datetime(2027, 1, 13, 8, 59), self.NOW))
		self.assertTrue(bundesbank.retrieval_overdue(True, None, self.NOW))

	def test_a_retrieval_within_the_week_is_not(self):
		self.assertFalse(bundesbank.retrieval_overdue(True, datetime(2027, 1, 13, 9, 0), self.NOW))
		self.assertFalse(bundesbank.retrieval_overdue(True, self.NOW, self.NOW))

	def test_without_the_automatic_retrieval_nothing_is_overdue(self):
		self.assertFalse(bundesbank.retrieval_overdue(False, None, self.NOW))
		self.assertFalse(bundesbank.retrieval_overdue(False, datetime(2026, 1, 1), self.NOW))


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
