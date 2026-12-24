// MIT License: see LICENSE of the app.
// Without a key: the Data Import file of the connector from a v1 already downloaded from the portal. Nothing is sent.
frappe.listview_settings["MuninCloud Job"] = {
	onload(listview) {
		listview.page.add_inner_button(__("Import file from a result (no key)"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Data Import file from an audited result"),
				fields: [
					{ fieldtype: "Link", fieldname: "company", label: __("Company"), options: "Company", reqd: 1 },
					{ fieldtype: "Select", fieldname: "invoice_type", label: __("Invoice type"), options: "Purchase\nSales",
						default: "Purchase", reqd: 1 },
					{ fieldtype: "Code", fieldname: "v1_json", label: __("Audited result (JSON)"), options: "JSON", reqd: 1 },
				],
				primary_action_label: __("Build file"),
				primary_action(values) {
					frappe.call({ method: "munincloud_auditor_ia.api.import_file_from_v1", args: values }).then((r) => {
						const m = r.message || {};
						if (m.csv) {
							const a = document.createElement("a");
							a.href = URL.createObjectURL(new Blob([m.csv], { type: "text/csv;charset=utf-8" }));
							a.download = m.file_name;
							a.click();
						}
						const notas = (m.to_review || []).concat(m.skipped || []);
						if (!m.csv || notas.length) {
							frappe.msgprint(__("Not in the file (to review or skipped):<br>{0}",
								[notas.map(frappe.utils.escape_html).join("<br>") || "-"]));
						}
						d.hide();
					});
				},
			});
			d.show();
		});
	},
};
