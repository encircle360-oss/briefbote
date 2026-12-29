from unittest import TestCase

from briefbote.layout import status


class StatusTest(TestCase):
	def test_a_draft_and_a_cancelled_document_carry_their_mark(self):
		self.assertEqual(status.of(True, 0), status.DRAFT)
		self.assertEqual(status.of(True, 2), status.CANCELLED)

	def test_a_submitted_document_carries_none(self):
		self.assertIsNone(status.of(True, 1))

	def test_a_document_that_is_never_submitted_carries_none(self):
		"""A DocType that is not submittable stays at docstatus 0; it has no draft."""
		self.assertIsNone(status.of(False, 0))

	def test_neither_draft_nor_cancelled_asks_for_payment(self):
		self.assertFalse(status.asks_for_payment(status.DRAFT))
		self.assertFalse(status.asks_for_payment(status.CANCELLED))
		self.assertTrue(status.asks_for_payment(None))

	def test_a_draft_shows_the_payment_notice_of_its_invoice_and_a_cancelled_document_none(self):
		"""A draft invoice is checked before it is submitted, so it prints what the submitted invoice will."""
		self.assertTrue(status.shows_payment_notice(status.DRAFT))
		self.assertTrue(status.shows_payment_notice(None))
		self.assertFalse(status.shows_payment_notice(status.CANCELLED))

	def test_each_mark_has_its_word_for_the_page_and_for_the_page_line(self):
		self.assertEqual((status.DRAFT.mark, status.DRAFT.label), ("DRAFT", "Draft"))
		self.assertEqual((status.CANCELLED.mark, status.CANCELLED.label), ("CANCELLED", "Cancelled"))
