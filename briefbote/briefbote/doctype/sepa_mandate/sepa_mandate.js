// The debited account of a mandate is an account of its customer.
frappe.ui.form.on("SEPA Mandate", {
	setup(frm) {
		frm.set_query("bank_account", () => ({
			filters: { party_type: "Customer", party: frm.doc.customer || "" },
		}));
	},
	customer(frm) {
		frm.set_value("bank_account", null);
	},
});
