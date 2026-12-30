from unittest import TestCase

from briefbote.setup import owner

DESCRIBED = {"app": "forderungsbote", "version": "0.2.0", "interface": 1, "functions": list(owner.NEEDED)}


class OwnerStateTest(TestCase):
	def test_an_app_that_is_not_installed_is_absent(self):
		self.assertEqual(owner.state(False, None), owner.ABSENT)

	def test_an_app_that_describes_interface_1_with_the_functions_briefbote_calls_is_ready(self):
		self.assertEqual(owner.state(True, DESCRIBED), owner.READY)

	def test_an_app_without_describe_is_too_old(self):
		self.assertEqual(owner.state(True, None), owner.TOO_OLD)
		self.assertEqual(owner.state(True, {}), owner.TOO_OLD)

	def test_another_interface_is_not_read(self):
		self.assertEqual(owner.state(True, {**DESCRIBED, "interface": 2}), owner.TOO_OLD)

	def test_an_app_that_lacks_a_function_briefbote_calls_is_too_old(self):
		self.assertEqual(owner.state(True, {**DESCRIBED, "functions": ["describe"]}), owner.TOO_OLD)

	def test_briefbote_reads_the_declaration_of_direct_debit(self):
		self.assertIn("is_sepa_direct_debit", owner.NEEDED)

	def test_briefbote_reads_the_printed_title_of_a_reference_rate(self):
		self.assertIn("reference_rate_title", owner.NEEDED)

	def test_a_forderungsbote_without_the_printed_title_of_a_reference_rate_is_too_old(self):
		earlier = [name for name in owner.NEEDED if name != "reference_rate_title"]
		self.assertEqual(owner.state(True, {**DESCRIBED, "functions": earlier}), owner.TOO_OLD)
