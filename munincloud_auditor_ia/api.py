# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""Los métodos `@frappe.whitelist()` de la app. Un envoltorio fino del núcleo sin
Frappe (`servicios/`, que no se toca). Las reglas que se comprueban en frío:
  · todo método llama primero a `frappe.only_for` (envían solo Accounts User y Accounts Manager);
  · quien construye `ClienteMunin` comprueba antes, en el servidor, el consentimiento de la compañía;
  · la llave solo se lee con `get_password` y va directa al cliente: nunca a un registro, a un mensaje ni a la respuesta;
  · ni `ignore_permissions`, ni `submit()`, ni `make_post_request`/`make_get_request` (`requests` propio, con
    timeout, sin redirecciones; `servicios/cliente.py`).
Textos al usuario en inglés."""
import hashlib
import json
import os

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime

from munincloud_auditor_ia import aviso, importacion
from munincloud_auditor_ia.servicios import ClienteMunin, ErrorMunin, clave_idempotencia, crear_borrador, preparar_factura

ROLES_ENVIO = ["Accounts User", "Accounts Manager"]
ROLES_PRUEBA = ["System Manager", "Accounts User", "Accounts Manager"]
SETTINGS = "MuninCloud Settings"
JOB = "MuninCloud Job"
NOTICE = "MuninCloud User Notice"
TIPO = {"Purchase": "compra", "Sales": "venta"}
TERCERO = {"compra": "Supplier", "venta": "Customer"}
FORMATOS = {".pdf": "pdf", ".jpg": "jpg", ".jpeg": "jpg", ".png": "png"}


# ─── frenos en el servidor ────────────────────────────────────────────────────

def comprobar_consentimiento(company):
    """La configuración de la compañía, si un administrador dio el consentimiento con el aviso vigente; si no, PermissionError."""
    if not company or not frappe.db.exists(SETTINGS, company):
        frappe.throw(_("There are no MuninCloud settings for company {0}. A System Manager must create them.").format(company),
                     frappe.PermissionError)
    cfg = frappe.get_doc(SETTINGS, company)
    if not cfg.consent or cfg.consent_notice_md5 != aviso.md5_vigente():
        frappe.throw(_("A System Manager must give consent for company {0} in MuninCloud Settings before anything is sent.")
                     .format(company), frappe.PermissionError)
    return cfg


def aviso_aceptado(company, user=None):
    return bool(frappe.db.exists(NOTICE, {"user": user or frappe.session.user, "company": company,
                                          "notice_md5": aviso.md5_vigente()}))


def comprobar_aviso(company):
    if not aviso_aceptado(company):
        frappe.throw(_("Read and accept the notice before your first send."), title=_("Notice"))


def _tipo(invoice_type):
    if invoice_type not in TIPO:
        frappe.throw(_("The invoice type must be Purchase or Sales."))
    return TIPO[invoice_type]


# ─── de la configuración al núcleo ────────────────────────────────────────────

def ajustes(cfg):
    return {"compania": cfg.company, "cuenta_acreedores": cfg.payable_account, "cuenta_gasto": cfg.expense_account,
            "cuenta_deudores": cfg.receivable_account, "cuenta_ingreso": cfg.income_account,
            "centro_coste": cfg.cost_center, "uom": cfg.uom}


def mapa_impuestos(cfg):
    return {(TIPO[fila.invoice_type], fila.rate): {"cuenta": fila.account, "plantilla": fila.item_tax_template}
            for fila in (cfg.tax_map or []) if fila.invoice_type in TIPO}


def buscar_tercero(tipo):
    """NIF → name de Supplier/Customer por `tax_id`, con los permisos del usuario (get_list).
    Uno solo o ninguno: dos con el mismo NIF es ambiguo y va a revisar."""
    def buscar(nif):
        nif = (nif or "").strip().upper().replace(" ", "").replace("-", "")
        if not nif:
            return None
        candidatos = sorted({nif, nif[2:] if nif.startswith("ES") else "ES" + nif})
        hallados = frappe.get_list(TERCERO[tipo], filters={"tax_id": ["in", candidatos], "disabled": 0}, pluck="name", limit=2)
        return hallados[0] if len(hallados) == 1 else None
    return buscar


def factura_existente(valores):
    """¿Ya hay en ERPNext una factura no cancelada de ese tercero con ese número? (como `_buscar_existente` de Odoo)."""
    if valores["doctype"] == "Purchase Invoice":
        if not (valores.get("supplier") and valores.get("bill_no")):
            return None
        filtros = {"company": valores["company"], "supplier": valores["supplier"], "bill_no": valores["bill_no"]}
    else:
        if not valores.get("customer"):
            return None
        filtros = {"company": valores["company"], "customer": valores["customer"], "remarks": valores.get("remarks")}
    hallados = frappe.get_list(valores["doctype"], filters={**filtros, "docstatus": ["<", 2]}, pluck="name", limit=1)
    if hallados or not filtros.get("remarks"):
        return hallados[0] if hallados else None
    # un borrador forzado lleva el número original en la PRIMERA línea de `remarks` y la nota debajo (`nota_forzado`):
    # LIKE solo acerca (un «_» o un «%» del número son comodines); la igualdad de la primera línea decide
    numero = filtros["remarks"]
    cerca = {**filtros, "remarks": ["like", numero + "\n%"], "docstatus": ["<", 2]}
    for f in frappe.get_list(valores["doctype"], filters=cerca, fields=["name", "remarks"], limit=50):
        if (f.get("remarks") or "").split("\n", 1)[0] == numero:
            return f["name"]
    return None


def texto_motivos(lista):
    return "\n".join(f"{m['codigo']}: {m['texto']}" for m in (lista or []))


def nota_forzado(valores, motivos):
    """La nota del borrador forzado en `remarks`: los motivos (código y texto) y, sin fila de IVA, que el impuesto se pone a
    mano (el núcleo no adivina el tipo). En una venta el número original sigue en la primera línea: así lo encuentra
    `factura_existente`."""
    if valores.get("taxes"):
        iva = _("Check the VAT (IVA) lines before submitting.")
    else:
        iva = _("No VAT (IVA) line was added: enter the taxes by hand before submitting.")
    nota = "\n".join([_("Draft created anyway, with reasons for review (MuninCloud):"), texto_motivos(motivos), iva])
    previo = valores.get("remarks")
    return f"{previo}\n{nota}" if previo else nota


def crear_factura(job, cfg, forzar=False):
    """Del `v1` guardado en el trabajo a la factura en BORRADOR (o «a revisar»). La llaman `tareas.consultar_uno` (como
    quien envió) y `create_draft_anyway` (como quien fuerza). La única escritura en ERPNext es `crear_borrador`."""
    tipo = _tipo(job.invoice_type)
    res = preparar_factura(json.loads(job.result or "{}"), tipo, ajustes(cfg), mapa_impuestos(cfg), buscar_tercero(tipo),
                           mi_nif=cfg.company_tax_id or "", forzar=forzar)
    job.reasons, job.warnings = texto_motivos(res["motivos"]), texto_motivos(res["avisos"])
    if res["estado"] == "rechazado":
        job.status, job.message = "Rejected", _("The API rejected the document.")
    elif res["estado"] == "en_curso":
        job.status = "In progress"
    elif res["valores"] is None:
        job.status = "To review"
        if forzar:
            frappe.throw(_("Even forcing, no draft can be created: the company accounts, the lines or the direction of "
                           "the invoice are missing.\n{0}").format(job.reasons))
    else:
        existente = factura_existente(res["valores"])
        if existente:
            job.status = "To review"
            job.reasons = (job.reasons + "\n" if job.reasons else "") + f"YA_EN_ERPNEXT: {existente}"
        else:
            if forzar:
                res["valores"]["remarks"] = nota_forzado(res["valores"], res["motivos"])
            doc = crear_borrador(frappe.get_doc, res["valores"])
            job.status, job.invoice_doctype, job.invoice = "Draft created", res["doctype"], doc.name
            job.message = ""
            if forzar:
                job.forced_by, job.forced_on = frappe.session.user, now_datetime()
    job.save()
    return {"status": job.status, "invoice": job.invoice}


def leer_fichero(job):
    """Los bytes del fichero adjunto, con la API de ficheros de Frappe (`File.get_content`, que además valida la ruta
    dentro de los ficheros del sitio). Un PDF, JPEG o PNG de verdad vuelve en bytes; si vuelve texto, no lo es y no se
    envía. El usuario debe poder leerlo."""
    nombre = frappe.db.get_value("File", {"file_url": job.invoice_file}, "name")
    if not nombre:
        frappe.throw(_("Attach the invoice file first."))
    fichero = frappe.get_doc("File", nombre)
    fichero.check_permission("read")
    formato = FORMATOS.get(os.path.splitext(fichero.file_name or job.invoice_file)[1].lower())
    if not formato:
        frappe.throw(_("Only PDF, JPEG or PNG documents can be sent."))
    contenido = fichero.get_content()
    if not isinstance(contenido, bytes):
        frappe.throw(_("The file is not a valid PDF, JPEG or PNG document."))
    return contenido, formato


# ─── métodos ──────────────────────────────────────────────────────────────────

@frappe.whitelist(methods=["POST"])
def get_notice(company: str):
    frappe.only_for(ROLES_ENVIO)
    return {"html": aviso.TEXTO_AVISO, "accepted": aviso_aceptado(company)}


@frappe.whitelist(methods=["POST"])
def accept_notice(company: str):
    frappe.only_for(ROLES_ENVIO)
    comprobar_consentimiento(company)
    if not aviso_aceptado(company):
        frappe.get_doc({"doctype": NOTICE, "user": frappe.session.user, "company": company,
                        "notice_md5": aviso.md5_vigente(), "accepted_on": now_datetime()}).insert()
    return {"accepted": True}


@frappe.whitelist(methods=["POST"])
def send_job(name: str):
    """Envía el fichero del trabajo a la API (POST /v1/trabajos): gasta un proceso de la pool."""
    frappe.only_for(ROLES_ENVIO)
    job = frappe.get_doc(JOB, name)
    job.check_permission("write")
    if job.status != "Queued":
        frappe.throw(_("This job was already sent."))
    cfg = comprobar_consentimiento(job.company)
    comprobar_aviso(job.company)
    tipo = _tipo(job.invoice_type)
    datos, formato = leer_fichero(job)
    sha = hashlib.sha256(datos).hexdigest()
    unica = f"{job.company}|{sha}"
    otro = frappe.db.get_value(JOB, {"unique_key": unica, "name": ["!=", job.name]}, "name")
    if otro:
        frappe.throw(_("This file was already sent for company {0}: job {1}.").format(job.company, otro))
    clave = clave_idempotencia(cfg.config_uuid, datos)
    try:
        res = ClienteMunin(cfg.get_password("api_key", raise_exception=False)).subir(datos, formato, tipo, clave)
    except ErrorMunin as e:
        frappe.throw(e.texto, title=_("MuninCloud API"))
    job.update({"status": "In progress", "job_id": res["trabajo"], "sha256": sha, "unique_key": unica,
                "sent_by": frappe.session.user, "sent_on": now_datetime(), "message": "",
                "next_check": add_to_date(now_datetime(), seconds=res["retry_after"] or 5),
                "pool_available": res["pool_disponibles"]})
    job.save()
    return {"status": job.status, "job_id": job.job_id}


@frappe.whitelist(methods=["POST"])
def test_connection(company: str):
    """GET /v1/pool con la llave de la compañía: no gasta procesos, pero usa la llave → mismos frenos."""
    frappe.only_for(ROLES_PRUEBA)
    cfg = comprobar_consentimiento(company)
    try:
        r = ClienteMunin(cfg.get_password("api_key", raise_exception=False)).pool()
    except ErrorMunin as e:
        frappe.throw(e.texto, title=_("MuninCloud API"))
    return {"state": r["estado"], "available": r["disponibles"]}


@frappe.whitelist(methods=["POST"])
def create_draft_anyway(name: str):
    """«Create draft anyway»: un trabajo «a revisar» → borrador con los motivos a la vista. No llama a la API."""
    frappe.only_for(ROLES_ENVIO)
    job = frappe.get_doc(JOB, name)
    job.check_permission("write")
    if job.status != "To review" or not job.result:
        frappe.throw(_("Only a job to review can be forced."))
    cfg = comprobar_consentimiento(job.company)
    return crear_factura(job, cfg, forzar=True)


@frappe.whitelist(methods=["POST"])
def import_file_from_v1(company: str, invoice_type: str, v1_json: str):
    """MODO SIN LLAVE: de un v1 ya descargado al fichero de Data Import del conector. No envía nada."""
    frappe.only_for(ROLES_ENVIO)
    if not company or not frappe.db.exists(SETTINGS, company):
        frappe.throw(_("There are no MuninCloud settings for company {0}. A System Manager must create them.").format(company))
    cfg = frappe.get_doc(SETTINGS, company)
    if not isinstance(v1_json, str) or len(v1_json) > importacion.TOPE_BYTES:
        frappe.throw(_("Paste the JSON of one audited invoice (at most 2 MB)."))
    try:
        obj = json.loads(v1_json)
    except ValueError:
        frappe.throw(_("That is not valid JSON."))
    res = importacion.fichero_importacion(obj, _tipo(invoice_type), ajustes(cfg), mapa_impuestos(cfg),
                                          cfg.company_tax_id or "")
    return {"file_name": res["nombre"], "csv": res["csv"],
            "to_review": [" | ".join(str(c) for c in f) for f in res["revisar"]],
            "skipped": [" | ".join(str(c) for c in f) for f in res["omitidos"]]}
