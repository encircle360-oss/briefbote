"""The fields Briefbote gives the documents of ERPNext, read from the fixture without a bench."""

import json
from pathlib import Path
from unittest import TestCase

from briefbote import hooks

APP = Path(__file__).resolve().parents[1]
FIELDS = {
	field["name"]: field
	for field in json.loads((APP / "fixtures" / "custom_field.json").read_text(encoding="utf-8"))
}
MANDATE_FIELD = "Sales Invoice-sepa_mandate"


class SepaMandateFieldTest(TestCase):
	def test_the_sales_invoice_names_its_sepa_mandate_with_its_payment_terms(self):
		field = FIELDS[MANDATE_FIELD]
		self.assertEqual(
			{
				key: field.get(key)
				for key in ("dt", "fieldname", "fieldtype", "options", "insert_after", "module")
			},
			{
				"dt": "Sales Invoice",
				"fieldname": "sepa_mandate",
				"fieldtype": "Link",
				"options": "SEPA Mandate",
				"insert_after": "payment_terms_template",
				"module": "Briefbote",
			},
		)

	def test_a_copy_of_the_invoice_keeps_the_mandate_and_a_submitted_one_cannot_change_it(self):
		"""Amended, duplicated and recurring invoices are copies; the field is part of the submitted document."""
		field = FIELDS[MANDATE_FIELD]
		self.assertFalse(field.get("no_copy"))
		self.assertFalse(field.get("allow_on_submit"))

	def test_the_form_offers_only_the_enabled_mandates_of_company_and_customer(self):
		self.assertEqual(hooks.doctype_js["Sales Invoice"], "public/js/sales_invoice.js")
		script = (APP / "public" / "js" / "sales_invoice.js").read_text(encoding="utf-8")
		self.assertIn('set_query("sepa_mandate"', script)
		for condition in ("company: frm.doc.company", "customer: frm.doc.customer", "disabled: 0"):
			with self.subTest(condition=condition):
				self.assertIn(condition, script)

	def test_saving_an_invoice_chooses_and_checks_its_mandate(self):
		self.assertIn(
			"briefbote.briefbote.direct_debit.set_mandate", hooks.doc_events["Sales Invoice"]["validate"]
		)
