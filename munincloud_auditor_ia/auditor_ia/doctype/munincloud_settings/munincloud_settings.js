// MIT License: see LICENSE of the app.
frappe.ui.form.on("MuninCloud Settings", {
	refresh(frm) {
		const onload = frm.doc.__onload || {};
		frm.get_field("notice").$wrapper.html(onload.notice_html || "");
		if (frm.doc.consent && !onload.notice_current) {
			frm.dashboard.set_headline(__("The notice changed since consent was given: tick the box again to send invoices."));
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Test connection"), () => {
				frappe.call({
					method: "munincloud_auditor_ia.api.test_connection",
					args: { company: frm.doc.company },
					freeze: true,
				}).then((r) => {
					if (r.message) {
						frappe.msgprint(__("Connection OK. Pool state: {0}. Processes available: {1}.",
							[r.message.state || "-", r.message.available ?? "-"]));
					}
				});
			});
		}
	},
});
