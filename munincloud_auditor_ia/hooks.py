app_name = "munincloud_auditor_ia"
app_title = "AI Invoice Auditor (Spain)"
app_publisher = "Bogarra Integrated SL (MuninCloud)"
app_description = "Audits Spanish supplier and customer invoices with MuninCloud's external API and creates draft invoices"
app_email = "soporte@munincloud.com"
app_license = "MIT"

# Purchase Invoice and Sales Invoice are ERPNext doctypes: install ERPNext first.
required_apps = ["erpnext"]

# DocTypes: MuninCloud Settings (per company, System Manager only), MuninCloud Job, MuninCloud User Notice.
# Nothing is sent anywhere until an administrator gives consent for the company.

# Every 60 seconds ("all"): check the jobs that are in progress, each one as the user who sent it.
scheduler_events = {
    "all": ["munincloud_auditor_ia.tareas.consultar_pendientes"],
}
