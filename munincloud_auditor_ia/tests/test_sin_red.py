# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""Tests that need no network, no site data and no key: the URL check, the key format, the Idempotency-Key and the
keyless conversion. They run under `bench run-tests --app munincloud_auditor_ia` and also with plain
`python -m unittest` from the repository root (without Frappe installed)."""
import os
import secrets
import string
import sys
import unittest
import uuid

try:
    from frappe.tests import UnitTestCase as _Base
except ImportError:                                   # outside a bench: the core does not import frappe
    _Base = unittest.TestCase
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from munincloud_auditor_ia.importacion import fichero_importacion  # noqa: E402
from munincloud_auditor_ia.servicios import ErrorMunin, normalizar_llave, validar_url  # noqa: E402
from munincloud_auditor_ia.servicios.clave import LONGITUD, clave_idempotencia  # noqa: E402
from munincloud_auditor_ia.servicios.llave import PREFIJO  # noqa: E402

_ALFABETO = string.ascii_letters + string.digits


def _llave_inventada():
    """A key with the right shape, made up at run time (it opens nothing)."""
    ident = "".join(secrets.choice(_ALFABETO) for _ in range(12))
    secreto = "".join(secrets.choice(_ALFABETO + "_-") for _ in range(43))
    return PREFIJO + ident + "_" + secreto


class TestUrl(_Base):
    def test_default_and_exact_host(self):
        self.assertEqual(validar_url(""), "https://api.munincloud.com")
        self.assertEqual(validar_url(None), "https://api.munincloud.com")
        self.assertEqual(validar_url("https://api.munincloud.com/"), "https://api.munincloud.com")
        self.assertEqual(validar_url("https://api.munincloud.com:443"), "https://api.munincloud.com")

    def test_rejected_before_the_network(self):
        for mala in ("http://api.munincloud.com", "https://api.munincloud.com.example.org", "https://evil.example/",
                     "https://user:pass@api.munincloud.com", "https://api.munincloud.com:8443",
                     "https://api.munincloud.com/v1", "https://api.munincloud.com/?x=1", "https://api.munincloud.com/#f",
                     " https://api.munincloud.com", "https://API.munincloud.com\\@evil.example"):
            with self.assertRaises(ErrorMunin, msg=mala) as ctx:
                validar_url(mala)
            self.assertEqual(ctx.exception.estado, "url_rechazada")


class TestKey(_Base):
    def test_valid_key_is_stripped(self):
        llave = _llave_inventada()
        self.assertEqual(normalizar_llave("  " + llave + "\n"), llave)

    def test_errors_never_carry_the_value(self):
        llave = _llave_inventada()
        for mala in (llave[:-1], llave + "x", llave.replace("_", "-", 1), "x" + llave):
            with self.assertRaises(ErrorMunin) as ctx:
                normalizar_llave(mala)
            self.assertEqual(ctx.exception.estado, "llave_formato")
            self.assertNotIn(mala.strip(), str(ctx.exception))
            self.assertNotIn(llave[len(PREFIJO):len(PREFIJO) + 12], str(ctx.exception))
        with self.assertRaises(ErrorMunin) as ctx:
            normalizar_llave("   ")
        self.assertEqual(ctx.exception.estado, "sin_llave")


class TestIdempotencyKey(_Base):
    def test_shape_and_stability(self):
        u = str(uuid.uuid4())
        a = clave_idempotencia(u, b"%PDF-1.4 invented")
        self.assertTrue(a.startswith("frappe-" + u + "-"))
        self.assertEqual(len(a), LONGITUD)
        self.assertEqual(a, clave_idempotencia(u, b"%PDF-1.4 invented"))
        self.assertNotEqual(a, clave_idempotencia(u, b"%PDF-1.4 other"))
        self.assertNotEqual(a, clave_idempotencia(str(uuid.uuid4()), b"%PDF-1.4 invented"))

    def test_empty_file_or_bad_uuid(self):
        with self.assertRaises(ValueError):
            clave_idempotencia(str(uuid.uuid4()), b"")
        with self.assertRaises(ValueError):
            clave_idempotencia("not-a-uuid", b"x")


class TestKeylessConversion(_Base):
    def test_unfinished_rejected_or_unknown_are_left_out(self):
        casos = ({"trabajo": "t1", "estado": "en_curso"},
                 {"trabajo": "t2", "estado": "rechazado", "error": {"codigo": "NO_ES_FACTURA"}},
                 {"algo": "que no es un v1"})
        for obj in casos:
            res = fichero_importacion(obj, "compra", {}, {})
            self.assertEqual(res["csv"], "", msg=obj)
            self.assertTrue(res["omitidos"], msg=obj)

    def test_type_must_be_purchase_or_sale(self):
        with self.assertRaises(ValueError):
            fichero_importacion({"estado": "en_curso", "trabajo": "t"}, "otra", {}, {})


if __name__ == "__main__":
    unittest.main()
