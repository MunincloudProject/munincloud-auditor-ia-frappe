// MIT License: see LICENSE of the app.
function munincloud_send(frm) {
	frappe.call({ method: "munincloud_auditor_ia.api.send_job", args: { name: frm.doc.name }, freeze: true })
		.then(() => frm.reload_doc());
}

function munincloud_notice_then_send(frm) {
	frappe.call({ method: "munincloud_auditor_ia.api.get_notice", args: { company: frm.doc.company } }).then((r) => {
		if (r.message && r.message.accepted) {
			munincloud_send(frm);
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Before your first send"),
			fields: [{ fieldtype: "HTML", fieldname: "notice_text" }],
			primary_action_label: __("I accept, send"),
			primary_action() {
				frappe.call({ method: "munincloud_auditor_ia.api.accept_notice", args: { company: frm.doc.company } })
					.then(() => { d.hide(); munincloud_send(frm); });
			},
		});
		d.fields_dict.notice_text.$wrapper.html((r.message && r.message.html) || "");
		d.show();
	});
}

frappe.ui.form.on("MuninCloud Job", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.status === "Queued") {
			frm.add_custom_button(__("Send to MuninCloud"), () => munincloud_notice_then_send(frm)).addClass("btn-primary");
		}
		if (frm.doc.status === "To review" && frm.doc.result) {
			frm.add_custom_button(__("Create draft anyway"), () => {
				frappe.confirm(__("This invoice has reasons to review:<br>{0}<br>Create the draft anyway?",
					[frappe.utils.escape_html(frm.doc.reasons || "")]), () => {
					frappe.call({ method: "munincloud_auditor_ia.api.create_draft_anyway", args: { name: frm.doc.name },
						freeze: true }).then(() => frm.reload_doc());
				});
			});
		}
		if (frm.doc.invoice && frm.doc.invoice_doctype) {
			frm.add_custom_button(__("Open draft invoice"), () => frappe.set_route("Form", frm.doc.invoice_doctype, frm.doc.invoice));
		}
	},
});
