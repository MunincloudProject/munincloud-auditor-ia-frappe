# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app (copia del núcleo de Odoo, md5 en servicios/ORIGEN.md5).
"""La `Idempotency-Key` del envío: `odoo-<database.uuid>-<sha256 del fichero en base64url sin relleno>`
= 5 + 36 + 1 + 43 = 85 caracteres (≤ 100, el tope del contrato). Sin id de adjunto: el mismo PDF adjunto dos veces es UN cargo."""
import base64
import hashlib
import re

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
LONGITUD = 85


def sha256_hex(datos):
    return hashlib.sha256(datos).hexdigest()


def clave_idempotencia(database_uuid, datos):
    u = str(database_uuid or "").strip().lower()
    if not _UUID.fullmatch(u):
        raise ValueError("database.uuid is not a canonical UUID")
    if not isinstance(datos, (bytes, bytearray)) or not datos:
        raise ValueError("empty file")
    h = base64.urlsafe_b64encode(hashlib.sha256(bytes(datos)).digest()).decode("ascii").rstrip("=")
    clave = f"odoo-{u}-{h}"
    if len(clave) != LONGITUD:                       # 32 bytes → 43 caracteres siempre; si no, algo ha cambiado
        raise ValueError("unexpected Idempotency-Key length")
    return clave
