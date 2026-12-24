# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""El núcleo de la app SIN `import frappe`: Python estándar + `requests`. Los DocTypes y métodos de Frappe
son un envoltorio fino de esto, y así se prueba sin Frappe y con Frappe.

    url.py, llave.py, errores.py, cliente.py, idempotencia.py   copias literales del núcleo del módulo de Odoo (salvo la
                                                                cabecera de licencia)
    clave.py      clave_idempotencia: frappe-<uuid>-<sha256 base64url> (87 caracteres; prefijo propio)
    factura.py    preparar_factura: v1 terminado → valores de Purchase/Sales Invoice en borrador o «a revisar»;
                  crear_borrador: get_doc(valores).insert(), sin ignore_permissions, docstatus 0
"""
from .errores import ErrorMunin  # noqa: F401
from .url import URL_POR_DEFECTO, validar_url  # noqa: F401
from .llave import normalizar_llave  # noqa: F401
from .clave import clave_idempotencia  # noqa: F401
from .cliente import ClienteMunin, estado_del_trabajo  # noqa: F401
from .factura import preparar_factura, crear_borrador, CLAVES_IMPUESTO, DOCTYPE  # noqa: F401
