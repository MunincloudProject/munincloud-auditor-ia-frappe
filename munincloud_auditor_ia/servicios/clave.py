# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""La `Idempotency-Key` de la app de Frappe: `frappe-<uuid de la configuración>-<sha256 base64url>`
= 7 + 36 + 1 + 43 = 87 caracteres (≤ 100, el tope del contrato). Prefijo PROPIO, distinto del `odoo-` del módulo de Odoo, para que
las claves de los dos canales no se crucen nunca.

No reimplementa nada: llama a `idempotencia.clave_idempotencia` (copia literal del núcleo de Odoo, que valida el uuid y
el fichero y fija la longitud) y cambia solo el prefijo. Frappe no trae un uuid del sitio (no está en las fuentes
leídas, NO_VERIFICADO): la capa de Frappe genera uno con `uuid4()` al crear la configuración de la compañía y lo guarda
en ella (solo lectura)."""
from .idempotencia import clave_idempotencia as _clave_base

PREFIJO = "frappe-"
_PREFIJO_BASE = "odoo-"
LONGITUD = 87


def clave_idempotencia(config_uuid, datos):
    base = _clave_base(config_uuid, datos)            # ValueError si el uuid no es canónico o el fichero está vacío
    clave = PREFIJO + base[len(_PREFIJO_BASE):]
    if not base.startswith(_PREFIJO_BASE) or len(clave) != LONGITUD:
        raise ValueError("unexpected Idempotency-Key shape")
    return clave
