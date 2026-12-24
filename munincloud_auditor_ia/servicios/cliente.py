# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app (copia del núcleo de Odoo, md5 en servicios/ORIGEN.md5).
"""El cliente HTTP de la API v1. Fijo, sin opción de cambiarlo: `timeout=(5, 60)`,
`allow_redirects=False` y `verify=True`, host EXACTO (`validar_url` antes de cada petición). Todo error sale
como `ErrorMunin` con texto propio: ni la llave, ni las cabeceras, ni el cuerpo de la respuesta.

La `requests.Session` se puede dar hecha (la del cliente de Odoo, con su proxy de salida si lo tiene); la validación de la
URL y los tres parámetros fijos se aplican igual: no hay interruptor de pruebas en este fichero.
"""
import logging
import re

import requests

from .errores import ErrorMunin
from .llave import normalizar_llave
from .url import validar_url

_logger = logging.getLogger(__name__)

TIMEOUT = (5, 60)
_TRABAJO = re.compile(r"trb_[0-9A-Z]{26}")
_CODIGO = re.compile(r"[A-Z][A-Z0-9_]{1,59}")
_TIPOS = ("compra", "venta")
_MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}

# Estado y texto propio por status (los del contrato OpenAPI). 429 y 503 nunca cambian el estado del trabajo.
_POR_STATUS = {
    400: ("peticion_rechazada", "The API rejected the request (400)."),
    401: ("llave_rechazada", "The API rejected the processing key (401). Check the key configured for this company."),
    402: ("pool_sin_saldo", "The pool has no invoices left (402). Top it up in the MuninCloud portal."),
    403: ("prohibido", "This key is not allowed to do that (403)."),
    404: ("no_encontrado", "The API does not know that job (404)."),
    410: ("inaccesible", "This job is no longer accessible with this key (410). Did you rotate the key? "
                         "These jobs were already paid."),
    413: ("documento_rechazado", "The document is too large for the API (413): at most 15 MB."),
    415: ("documento_rechazado", "The API only accepts PDF, JPEG or PNG documents (415)."),
    422: ("documento_rechazado", "The API could not process the document (422)."),
    429: ("ritmo", "Too many requests to the API (429). It will be retried later."),
    503: ("no_disponible", "The API is not available right now (503). It will be retried later."),
}

# La llave de ADMINISTRAR la pool (la que da la recogida) ve la pool pero no sube facturas: la API responde 401
# LLAVE_SIN_PERMISO. Se dice tal cual, con lo que hay que hacer, en vez del 401 genérico.
SIN_PERMISO = "LLAVE_SIN_PERMISO"
TEXTO_ADMINISTRAR = ("This is the pool's admin key: it can see the pool but cannot send invoices (401). "
                     "Use it to create a processing key for this company (one per company, with its NIF and name) "
                     "and paste that processing key here. Guide: "
                     "https://munincloud.com/en/desarrolladores/guias/una-llave-por-empresa")
# Sonda de «Test connection»: un id que no casa con el patrón de trabajo. La API comprueba el permiso de procesar ANTES
# del id: con una llave de procesar responde 410 sin buscar nada; con la de administrar, 401 LLAVE_SIN_PERMISO.
# No gasta procesos ni devuelve datos (medido en vivo el 24-12-2026 con las dos llaves).
_SONDA_PROCESAR = "/v1/trabajos/comprobar-llave"


def _entero(valor, defecto=None, tope=3600):
    try:
        n = int(str(valor).strip())
    except (TypeError, ValueError):
        return defecto
    return max(0, min(n, tope))


def _codigo_seguro(resp):
    """Solo `error.codigo` si es un código en mayúsculas; nada más del cuerpo."""
    try:
        c = ((resp.json() or {}).get("error") or {}).get("codigo")
    except (ValueError, AttributeError):
        return None
    return c if isinstance(c, str) and _CODIGO.fullmatch(c) else None


def _error_http(resp):
    status = resp.status_code
    if 300 <= status < 400:
        return ErrorMunin("redireccion_rechazada", f"The API answered with a redirect ({status}); it is not followed.",
                          status=status)
    estado, texto = _POR_STATUS.get(status, ("error_servidor" if status >= 500 else "peticion_rechazada",
                                             f"The API answered with an unexpected status ({status})."))
    codigo = _codigo_seguro(resp)
    if status == 401 and codigo == SIN_PERMISO:
        estado, texto = "llave_administrar", TEXTO_ADMINISTRAR
    if codigo and estado in ("documento_rechazado", "peticion_rechazada", "error_servidor"):
        texto = f"{texto} Code: {codigo}."
    return ErrorMunin(estado, texto, status=status, codigo=codigo, retry_after=_entero(resp.headers.get("Retry-After")))


def estado_del_trabajo(cuerpo):
    """El estado de la API → el del módulo (`en_curso`, `terminado`, `rechazado`); otro valor → None."""
    e = (cuerpo or {}).get("estado") if isinstance(cuerpo, dict) else None
    if e in ("creado", "en_curso"):
        return "en_curso"
    return e if e in ("terminado", "rechazado") else None


class ClienteMunin:
    def __init__(self, llave, api_url=None, sesion=None):
        self._base = validar_url(api_url)
        self._llave = normalizar_llave(llave)
        self._sesion = sesion if sesion is not None else requests.Session()

    def _pedir(self, metodo, ruta, **kw):
        base = validar_url(self._base)                    # otra vez, justo antes de la red
        cab = {"Authorization": "Bearer " + self._llave, "Accept": "application/json"}
        cab.update(kw.pop("headers", {}))
        try:
            resp = self._sesion.request(metodo, base + ruta, headers=cab, timeout=TIMEOUT, allow_redirects=False,
                                        verify=True, **kw)
        except requests.RequestException as e:            # InvalidHeader vuelca el valor de la cabecera: no se reenvía
            raise ErrorMunin("sin_conexion", f"Could not reach the API ({type(e).__name__}).") from None
        if not (200 <= resp.status_code < 300):
            err = _error_http(resp)
            _logger.info("munincloud: ruta=%s status=%s estado=%s", ruta.split("/")[2], err.status, err.estado)
            raise err
        try:
            cuerpo = resp.json()
        except ValueError:
            raise ErrorMunin("respuesta_no_valida", f"The API answered {resp.status_code} without JSON.",
                             status=resp.status_code) from None
        if not isinstance(cuerpo, dict):
            raise ErrorMunin("respuesta_no_valida", "The API answer has an unexpected shape.", status=resp.status_code)
        return resp, cuerpo

    @staticmethod
    def _pool(resp):
        return {"pool_disponibles": _entero(resp.headers.get("X-Pool-Disponibles"), tope=10 ** 9),
                "pool_estado": (resp.headers.get("X-Pool-Estado") or "")[:40]}

    def subir(self, datos, formato, tipo, clave_idempotencia):
        """POST /v1/trabajos. Devuelve {trabajo, estado, retry_after, pool_disponibles, pool_estado}."""
        if tipo not in _TIPOS:
            raise ErrorMunin("peticion_rechazada", "The invoice type must be 'compra' or 'venta'.")
        if formato not in _MIME:
            raise ErrorMunin("documento_rechazado", "Only PDF, JPEG or PNG documents can be sent.")
        resp, cuerpo = self._pedir("POST", "/v1/trabajos", headers={"Idempotency-Key": clave_idempotencia},
                                   files={"factura": ("factura." + formato, bytes(datos), _MIME[formato])},
                                   data={"tipo": tipo})
        trabajo = cuerpo.get("trabajo")
        if not isinstance(trabajo, str) or not _TRABAJO.fullmatch(trabajo):
            raise ErrorMunin("respuesta_no_valida", "The API answer has no valid job id.", status=resp.status_code)
        out = {"trabajo": trabajo, "estado": estado_del_trabajo(cuerpo) or "en_curso", "status": resp.status_code,
               "retry_after": _entero(resp.headers.get("Retry-After"), defecto=5), **self._pool(resp)}
        _logger.info("munincloud: trabajo=%s estado=%s status=%s", trabajo, out["estado"], resp.status_code)
        return out

    def consultar(self, trabajo):
        """GET /v1/trabajos/{trabajo}. Devuelve {estado, cuerpo, retry_after, pool_*}."""
        if not isinstance(trabajo, str) or not _TRABAJO.fullmatch(trabajo):
            raise ErrorMunin("no_encontrado", "That is not a valid job id.")
        resp, cuerpo = self._pedir("GET", "/v1/trabajos/" + trabajo)
        estado = estado_del_trabajo(cuerpo)
        if estado is None:
            raise ErrorMunin("respuesta_no_valida", "The API answer has an unknown job state.", status=resp.status_code)
        _logger.info("munincloud: trabajo=%s estado=%s status=%s", trabajo, estado, resp.status_code)
        return {"estado": estado, "cuerpo": cuerpo, "retry_after": _entero(resp.headers.get("Retry-After"), defecto=5),
                **self._pool(resp)}

    def comprobar_llave_de_procesar(self):
        """GET a la sonda: 410 = llave de procesar (bien); 401 LLAVE_SIN_PERMISO = la de administrar (ErrorMunin
        `llave_administrar`); otro error, el suyo. Un 2xx aquí no lo prevé el contrato: respuesta no válida."""
        try:
            self._pedir("GET", _SONDA_PROCESAR)
        except ErrorMunin as e:
            if e.status == 410:
                return
            raise
        raise ErrorMunin("respuesta_no_valida", "The API answer to the key check has an unexpected shape.")

    def pool(self):
        """GET /v1/pool y la sonda del tipo de llave: lo que enseña «Test connection»."""
        resp, cuerpo = self._pedir("GET", "/v1/pool")
        self.comprobar_llave_de_procesar()
        return {"estado": str(cuerpo.get("estado") or "")[:40],
                "disponibles": _entero(cuerpo.get("disponibles"), tope=10 ** 9), **self._pool(resp)}
