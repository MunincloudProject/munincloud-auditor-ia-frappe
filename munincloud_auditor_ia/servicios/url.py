# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app (copia del núcleo de Odoo, md5 en servicios/ORIGEN.md5).
"""La URL de la API: `https`, host IGUAL a `api.munincloud.com` (no `startswith`), sin
usuario ni contraseña, sin puerto distinto de 443, sin ruta, consulta ni fragmento. Otro host exige versión nueva del
módulo: no hay interruptor para apagarlo."""
import re
from urllib.parse import urlsplit

from .errores import ErrorMunin

HOST = "api.munincloud.com"
URL_POR_DEFECTO = "https://" + HOST
_SEGURO = re.compile(r"^[A-Za-z0-9:/.\-]+$")          # ni espacios, ni controles, ni @, \, %, ?, #


def validar_url(api_url):
    """Devuelve la base canónica `https://api.munincloud.com`; si no casa, ErrorMunin('url_rechazada') ANTES de la red."""
    if api_url is None or api_url == "":
        return URL_POR_DEFECTO
    texto = "The API URL must be exactly https://api.munincloud.com (another host needs a new module version)."
    if not isinstance(api_url, str) or not _SEGURO.fullmatch(api_url):
        raise ErrorMunin("url_rechazada", texto)
    try:
        p = urlsplit(api_url)
        puerto = p.port
    except ValueError:
        raise ErrorMunin("url_rechazada", texto) from None
    if p.scheme != "https" or p.username is not None or p.password is not None:
        raise ErrorMunin("url_rechazada", texto)
    if p.hostname != HOST or puerto not in (None, 443):
        raise ErrorMunin("url_rechazada", texto)
    if p.path not in ("", "/") or p.query or p.fragment:
        raise ErrorMunin("url_rechazada", texto)
    return URL_POR_DEFECTO
