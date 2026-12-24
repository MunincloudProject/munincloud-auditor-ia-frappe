# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""La configuración POR COMPAÑÍA: un documento por `company` (no *Single*), la llave en un
campo `Password` (se cifra en `__Auth`, el documento guarda asteriscos) y solo `System Manager` en los permisos del JSON.
El consentimiento lo da quien la edita, que por esos permisos es un administrador."""
import uuid

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from munincloud_auditor_ia import aviso
from munincloud_auditor_ia.servicios import CLAVES_IMPUESTO, ErrorMunin, normalizar_llave


class MuninCloudSettings(Document):
    def onload(self):
        self.set_onload("notice_html", aviso.TEXTO_AVISO)
        self.set_onload("notice_current", self.consent_notice_md5 == aviso.md5_vigente())

    def before_insert(self):
        self.config_uuid = str(uuid.uuid4())

    def validate(self):
        if not self.config_uuid:
            self.config_uuid = str(uuid.uuid4())
        self._validar_llave()
        self._validar_mapa()
        self._validar_consentimiento()

    def _validar_llave(self):
        # get_password: el valor recién tecleado si no son asteriscos; si no, el descifrado de __Auth. Sin llave se
        # puede guardar (modo sin llave); con una llave mal formada, no.
        try:
            normalizar_llave(self.get_password("api_key", raise_exception=False))
        except ErrorMunin as e:
            if e.estado != "sin_llave":
                frappe.throw(e.texto, title=_("Processing key"))

    def _validar_mapa(self):
        vistos = set()
        for fila in self.tax_map or []:
            if fila.rate not in CLAVES_IMPUESTO:
                frappe.throw(_("Row {0}: unknown VAT rate {1}.").format(fila.idx, fila.rate))
            clave = (fila.invoice_type, fila.rate)
            if clave in vistos:
                frappe.throw(_("Row {0}: there is already a row for {1} {2} %.").format(fila.idx, fila.invoice_type, fila.rate))
            vistos.add(clave)

    def _validar_consentimiento(self):
        if not self.consent:
            self.consent_by = self.consent_on = self.consent_notice_md5 = None
            return
        if self.has_value_changed("consent") or self.consent_notice_md5 != aviso.md5_vigente():
            self.consent_by = frappe.session.user
            self.consent_on = now_datetime()
            self.consent_notice_md5 = aviso.md5_vigente()
