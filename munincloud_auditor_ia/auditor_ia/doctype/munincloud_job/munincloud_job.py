# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""Un trabajo: una factura enviada a la API. `unique_key` = compañía + sha256 del fichero, único en el JSON: la misma
factura no se envía dos veces a la misma compañía. Enviado, no se cambia ni la compañía, ni el tipo, ni el fichero
(la factura se crea en la compañía del trabajo)."""
import frappe
from frappe import _
from frappe.model.document import Document

INMUTABLES = ("company", "invoice_type", "invoice_file")


class MuninCloudJob(Document):
    def validate(self):
        if self.is_new():
            return
        antes = self.get_doc_before_save()
        if antes and antes.status != "Queued":
            for campo in INMUTABLES:
                if self.has_value_changed(campo):
                    frappe.throw(_("A job that was already sent cannot be changed. Create a new one."))
