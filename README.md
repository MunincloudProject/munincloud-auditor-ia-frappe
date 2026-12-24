# AI Invoice Auditor (Spain) — Frappe / ERPNext 16 app

**Spanish invoices only.** Send a purchase or sales invoice file from ERPNext to MuninCloud's external API and get back
the audited invoice: totals that add up (bases, VAT, withholdings, total), the NIF of each party checked against the
Spanish Tax Agency (AEAT) census, reverse charge, equivalence surcharge and withholdings. When the audit raises no
reasons for review, the app creates a **draft** Purchase Invoice or Sales Invoice for you to check and submit; with
reasons for review nothing is created, the reasons are shown and an accounting user decides. Without a key, the app
still converts audited invoice files you already have into a Data Import file.

It checks invoices one by one and issues an automated technical assessment; it is not an audit of accounts (statutory
or voluntary) under Spanish Law 22/2015 nor personalised advice.

## Price

The app is free. Each invoice you send uses your own **MuninCloud processing pool**, bought in euros at
munincloud.com; without a pool and its key, the app sends nothing. Converting files you already have (no key) costs
nothing.

## External service: read before installing

The app sends the invoice file you choose (PDF, JPEG or PNG), its type (purchase or sale) and your API key over HTTPS
to `https://api.munincloud.com`, operated by Bogarra Integrated SL (Spain). Nothing is sent until an administrator
enters the key and gives consent for the company, and each user accepts the notice once. A scheduled job checks
pending jobs every minute, sending only the job id and your key; "Test connection" sends only your key. The result is
kept on our side for 24 hours; the audited result (including the AEAT status of the other party) is stored in your
site, under your control, until you delete it.

Privacy policy: <https://munincloud.com/legal/canal/en/privacy> (a copy is shipped in `munincloud_auditor_ia/public/privacy.html`).

## Who can do what

- **System Manager**: the settings of each company (key, tax map, consent).
- **Accounts User / Accounts Manager**: send invoices (and so spend the pool).
- Only accounting can "Create draft anyway" on a job that went to review. The app never submits a document and never
  bypasses the user's permissions.

## Requirements

Frappe Framework and ERPNext **16**.

## Tests

`munincloud_auditor_ia/tests/` holds the tests that need no network and no key (URL check, key format,
Idempotency-Key, keyless conversion). They run in CI (`.github/workflows/ci.yml`: a clean bench with ERPNext 16,
`install-app` and `bench run-tests --app munincloud_auditor_ia`) and locally with
`python -m unittest munincloud_auditor_ia.tests.test_sin_red` from the repository root.

## Derived code in `munincloud_auditor_ia/lib/`

Derived from the public MuninCloud ERPNext connector (MIT): the same invoice logic, without the connector's
command-line file input and output (reading JSON and template files, writing CSV files, `main`), which this app does
not use. The app reads the invoice through Frappe's File API and creates the draft in memory. `md5sum -c lib/MD5`:

| file | md5 in this app | md5 of the public connector it derives from |
|---|---|---|
| `munincloud_v1.py` | `feed0d0ea953372307c21de1f7873982` | `dc9d2ece966f711e96533164f4e989fa` |
| `munincloud_erpnext.py` | `b7b21442f20275510772b694ec86d87c` | `754f74e1c90fe5c764dbf1561b4ef1e1` |
| `LICENSE.MIT` | `300d26c2e6cc6d9ff6b69c940fa41e7c` | same |

## Support

soporte@munincloud.com

ERPNext® and Frappe® are trademarks of Frappe Technologies Pvt. Ltd.; this app is not associated with or certified by
Frappe Technologies.

License: MIT.
