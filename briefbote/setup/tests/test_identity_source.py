from unittest import TestCase

from briefbote.setup import identity_source as source

DESCRIBED = {
	"app": "erp_germany",
	"version": "16.64.1.5",
	"interface": 1,
	"functions": [*source.NEEDED, "officers"],
	"schema": True,
}


class IdentitySourceTest(TestCase):
	def test_an_app_that_is_not_installed_is_absent(self):
		self.assertEqual(source.state(False, None), source.ABSENT)

	def test_an_app_that_describes_interface_1_with_the_functions_and_its_fields_is_ready(self):
		self.assertEqual(source.state(True, DESCRIBED), source.READY)

	def test_a_release_without_describe_is_too_old(self):
		self.assertEqual(source.state(True, None), source.TOO_OLD)
		self.assertEqual(source.state(True, {}), source.TOO_OLD)

	def test_another_interface_is_not_read(self):
		self.assertEqual(source.state(True, {**DESCRIBED, "interface": 2}), source.TOO_OLD)

	def test_an_app_that_lacks_a_function_briefbote_calls_is_too_old(self):
		self.assertEqual(source.state(True, {**DESCRIBED, "functions": ["legal_block"]}), source.TOO_OLD)

	def test_an_app_whose_fields_are_not_on_the_company_yet_is_not_set_up(self):
		self.assertEqual(source.state(True, {**DESCRIBED, "schema": False}), source.NOT_SET_UP)

	def test_briefbote_reads_the_legal_block_the_vat_id_and_the_small_business_status(self):
		self.assertEqual(set(source.NEEDED), {"legal_block", "vat_id", "is_small_business"})
