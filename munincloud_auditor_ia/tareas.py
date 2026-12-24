# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""El periódico (`scheduler_events` «all», cada 60 s): consulta los trabajos «In progress» con la
comprobación vencida. Cada uno va a la cola en su propio trabajo de RQ (`frappe.enqueue`, `job_id` + `deduplicate`):
así cada uno tiene su transacción y uno que falla no deshace los demás, sin `frappe.db.commit` a mano. En el trabajo de
la cola se actúa COMO quien envió (`frappe.set_user(job.sent_by)`): sus roles, sus permisos al crear la factura, y la
compañía del trabajo."""
import json

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime

from munincloud_auditor_ia import api
from munincloud_auditor_ia.servicios import ClienteMunin, ErrorMunin

LOTE = 20
APLAZAR = 300                     # si el trabajo de la cola no llega a terminar, se vuelve a mirar en 5 minutos
REINTENTABLES = ("sin_conexion", "ritmo", "no_disponible")
PUNTO = "munincloud_factura"


def consultar_pendientes():
    nombres = frappe.get_all(api.JOB, filters={"status": "In progress", "next_check": ["<=", now_datetime()]},
                             pluck="name", order_by="next_check asc", limit=LOTE)
    for nombre in nombres:
        frappe.db.set_value(api.JOB, nombre, "next_check", add_to_date(now_datetime(), seconds=APLAZAR),
                            update_modified=False)
        frappe.enqueue("munincloud_auditor_ia.tareas.consultar_en_cola", queue="short", timeout=300, name=nombre,
                       job_id=f"munincloud-job-{nombre}", deduplicate=True, enqueue_after_commit=True)


def consultar_en_cola(name):
    job = frappe.get_doc(api.JOB, name)
    if job.status != "In progress" or not job.sent_by:
        return
    anterior = frappe.session.user
    # set_user, revisado: el trabajo periódico corre como Administrator y aquí pasa a ser QUIEN ENVIÓ el documento,
    # para crear la factura con SUS roles y permisos (sin ignore_permissions); consultar_uno vuelve a exigir
    # only_for(ROLES_ENVIO) y el consentimiento de la compañía, y el usuario anterior se restaura siempre (finally).
    try:
        frappe.set_user(job.sent_by)  # nosemgrep: frappe-setuser — act as the sender, with their own permissions
        consultar_uno(job)
    except frappe.PermissionError:
        frappe.set_user(anterior)  # nosemgrep: frappe-setuser — restore the previous user before writing the error
        frappe.db.set_value(api.JOB, name, {"status": "Error", "message": _(
            "The user who sent this job can no longer send invoices, or the company consent was withdrawn.")})
    finally:
        frappe.set_user(anterior)  # nosemgrep: frappe-setuser — always restore the previous user


def consultar_uno(job):
    """GET /v1/trabajos/{t} como quien envió; `only_for` y el consentimiento ANTES de la petición."""
    frappe.only_for(api.ROLES_ENVIO)
    cfg = api.comprobar_consentimiento(job.company)
    try:
        r = ClienteMunin(cfg.get_password("api_key", raise_exception=False)).consultar(job.job_id)
    except ErrorMunin as e:
        job.message = e.texto
        if e.estado in REINTENTABLES:
            job.next_check = add_to_date(now_datetime(), seconds=e.retry_after or 60)
        else:
            job.status = "Error"
        job.save()
        return
    job.pool_available = r["pool_disponibles"]
    if r["estado"] == "en_curso":
        job.next_check = add_to_date(now_datetime(), seconds=r["retry_after"] or 5)
        job.save()
        return
    job.result = json.dumps(r["cuerpo"], ensure_ascii=False, indent=1)
    job.save()                                     # el v1 ya está pagado: que no se pierda si ERPNext rechaza la factura
    frappe.db.savepoint(PUNTO)
    try:
        api.crear_factura(job, cfg, forzar=False)
    except (frappe.ValidationError, ValueError) as e:  # p. ej. un obligatorio de ERPNext que el v1 no trae
        frappe.db.rollback(save_point=PUNTO)
        job.reload()
        job.status = "To review"
        job.reasons = (job.reasons + "\n" if job.reasons else "") + "ERPNEXT_RECHAZA: " + str(e)[:300]
        job.save()
