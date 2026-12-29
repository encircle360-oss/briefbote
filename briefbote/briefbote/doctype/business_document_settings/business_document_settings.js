// The check of the settings (briefbote.briefbote.setup.check) from the form: what the company lacks for its
// printouts, each finding marked by its level. Where the retrieval of the base rate is switched on, „Jetzt abrufen“
// runs it for the company at once (briefbote.briefbote.base_rates.fetch_now) and says what happened; on a form with
// unsaved changes it asks to save first, since it reloads the form afterwards.
frappe.ui.form.on("Business Document Settings", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		if (frm.doc.base_rate_auto_update) {
			frm.add_custom_button(__("Fetch Now"), () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Save the settings first: Fetch Now reloads them."));
					return;
				}
				frappe
					.call({
						method: "briefbote.briefbote.base_rates.fetch_now",
						args: { company: frm.doc.company },
						freeze: true,
					})
					.then(({ message }) => {
						const colours = { added: "green", "nothing new": "blue" };
						frappe.msgprint({
							title: __("Base Rate from the Deutsche Bundesbank"),
							message: frappe.utils.escape_html(message.message),
							indicator: colours[message.result] || "orange",
						});
						frm.reload_doc();
					});
			});
		}
		frm.add_custom_button(__("Check Settings"), () => {
			frappe
				.call({ method: "briefbote.briefbote.setup.check", args: { company: frm.doc.company } })
				.then(({ message }) => {
					const colours = { error: "red", warning: "orange", info: "blue" };
					const rows = (message || []).map(
						({ level, message: text }) =>
							`<p><span class="indicator-pill ${colours[level] || "gray"}"></span> ${frappe.utils.escape_html(text)}</p>`
					);
					frappe.msgprint({
						title: __("Settings Check"),
						message: rows.length ? rows.join("") : __("Nothing is missing."),
						indicator: rows.length ? "orange" : "green",
					});
				});
		});
	},
});
