# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""El texto del aviso (el mismo esquema que el módulo de Odoo) y su versión. SIN `import frappe`.

El administrador da el consentimiento por compañía (DocType «MuninCloud Settings») y cada usuario acepta el aviso la
primera vez (DocType «MuninCloud User Notice»). La versión vigente = md5(texto del aviso + public/privacy.html): si cambia
cualquiera de los dos, se vuelve a pedir el consentimiento del administrador y el aviso de cada usuario."""
import hashlib
import os
from pathlib import Path

RUTA_PRIVACIDAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public", "privacy.html")
URL_PRIVACIDAD = "/assets/munincloud_auditor_ia/privacy.html"

TEXTO_AVISO = (
    "<p><b>What is sent.</b> Only the invoice file you choose (PDF, JPEG or PNG), its type (purchase or sale) and your "
    "company's API key in the Authorization header. No contacts, amounts or any other data from this ERPNext are sent. "
    "The scheduled job that checks pending jobs sends only the job id and the API key; \"Test connection\" sends only "
    "the API key.</p>"
    "<p><b>To whom.</b> https://api.munincloud.com, operated by Bogarra Integrated SL (Spain), over HTTPS.</p>"
    "<p><b>What comes back.</b> The audited invoice: header, lines, taxes, the check of the VAT number and warnings.</p>"
    "<p><b>How long it is kept.</b> On our side the job is kept for 24 hours; no invoice content is retained. On your side, "
    "the audited result is stored in this site, under your control, until you delete it.</p>"
    "<p>Read the <a href=\"" + URL_PRIVACIDAD + "\" target=\"_blank\">privacy policy</a> before you agree.</p>"
)


def _bytes_privacidad():
    try:
        return Path(RUTA_PRIVACIDAD).read_bytes()      # ruta fija dentro de la app: public/privacy.html
    except OSError:
        return b""


def md5_vigente():
    """md5 del aviso MÁS el de privacy.html."""
    return hashlib.md5(TEXTO_AVISO.encode("utf-8") + b"\0" + _bytes_privacidad()).hexdigest()
