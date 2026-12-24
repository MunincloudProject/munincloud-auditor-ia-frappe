# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app (copia del núcleo de Odoo, md5 en servicios/ORIGEN.md5).
"""Un error que se puede enseñar al usuario de Odoo tal cual: `estado` (máquina) y `texto` (inglés, propio). Nunca lleva
la llave, una cabecera, el cuerpo de la respuesta ni nada de la factura."""


class ErrorMunin(Exception):
    def __init__(self, estado, texto, status=None, codigo=None, retry_after=None):
        super().__init__(texto)
        self.estado = estado
        self.texto = texto
        self.status = status
        self.codigo = codigo
        self.retry_after = retry_after

    def __repr__(self):
        return f"ErrorMunin({self.estado!r}, status={self.status!r}, codigo={self.codigo!r})"
