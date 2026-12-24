# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""Un usuario aceptó el aviso para una compañía y una versión del texto."""
from frappe.model.document import Document


class MuninCloudUserNotice(Document):
    def validate(self):
        self.unique_key = f"{self.user}|{self.company}|{self.notice_md5}"
