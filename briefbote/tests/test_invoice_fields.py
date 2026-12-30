"""What Briefbote gives the Sales Invoice beyond its print formats, read from the files without a bench: nothing of
SEPA direct debit. The DocType SEPA Mandate, the field SEPA Mandate of the invoice, the choice of the mandate on saving
and the debit in the e-invoice are Forderungsbote's; Briefbote hands the first two over once, in the order Forderungsbote
prescribes (docs/en/interfaces.md of Forderungsbote): the module first, before the files are synced."""

import json
from pathlib import Path
from unittest import TestCase

from briefbote import hooks

APP = Path(__file__).resolve().parents[1]
HANDOVER = "briefbote.patches.hand_sepa_mandates_to_forderungsbote"


class SepaMandateFieldTest(TestCase):
	def test_briefbote_ships_neither_the_mandate_nor_the_field_of_the_invoice(self):
		fields = json.loads((APP / "fixtures" / "custom_field.json").read_text(encoding="utf-8"))
		self.assertNotIn("Sales Invoice-sepa_mandate", [field["name"] for field in fields])
		self.assertFalse((APP / "briefbote" / "doctype" / "sepa_mandate").exists())
		self.assertFalse((APP / "public" / "js" / "sales_invoice.js").exists())

	def test_briefbote_hooks_nothing_of_direct_debit_into_the_sales_invoice(self):
		events = hooks.doc_events["Sales Invoice"]
		self.assertNotIn("after_einvoice_generation", events)
		self.assertEqual(events["validate"], ["briefbote.briefbote.annex.warn_on_mismatch"])
		self.assertNotIn("Sales Invoice", getattr(hooks, "doctype_js", {}))

	def test_the_mandates_are_handed_over_before_the_files_are_synced(self):
		patches = (APP / "patches.txt").read_text(encoding="utf-8")
		before, after = patches.split("[post_model_sync]")
		self.assertIn(HANDOVER, before)
		self.assertNotIn(HANDOVER, after)
