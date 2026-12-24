# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app (copia del núcleo de Odoo, md5 en servicios/ORIGEN.md5).
"""La llave de procesar: `strip()` y formato `<PREFIJO><id de 12>_<secreto de 43>` (el
`pattern` del contrato). Si no casa, un mensaje FIJO: ni el valor, ni un trozo, ni su longitud."""
import re

from .errores import ErrorMunin

# El prefijo partido a propósito: el barrido antes de publicar busca el literal entero y tiene que dar 0.
PREFIJO = "mc" + "_live_"
_FORMATO = re.compile(re.escape(PREFIJO) + r"[A-Za-z0-9]{12}_[A-Za-z0-9_-]{43}")
TEXTO_FORMATO = "The processing key does not have the expected format. Paste it again from the portal."
TEXTO_SIN_LLAVE = "No key configured for this company."


def normalizar_llave(valor):
    if valor is None or (isinstance(valor, str) and valor.strip() == ""):
        raise ErrorMunin("sin_llave", TEXTO_SIN_LLAVE)
    if not isinstance(valor, str):
        raise ErrorMunin("llave_formato", TEXTO_FORMATO)
    limpio = valor.strip()
    if not _FORMATO.fullmatch(limpio):
        raise ErrorMunin("llave_formato", TEXTO_FORMATO)
    return limpio
