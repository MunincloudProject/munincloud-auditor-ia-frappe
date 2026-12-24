# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""El MODO SIN LLAVE. SIN `import frappe`.

Con un `v1` ya descargado del portal (el JSON de GET /v1/trabajos/{t} o el `documento`), devuelve el fichero de Data Import
del conector público (`lib/munincloud_erpnext.py` `convertir`, probado importando en ERPNext 16), en memoria: no
escribe en disco y no llama a ninguna red. El usuario lo importa con Data Import; lo que va «a revisar» no entra en el
fichero y se devuelve aparte con sus códigos."""
import csv
import io

from .servicios.factura import USO, erp, mapa_a_conector, v1

TOPE_BYTES = 2 * 1024 * 1024        # un v1 de una factura ocupa decenas de KB


def fichero_importacion(obj, tipo, ajustes, mapa_impuestos, mi_nif=""):
    """`obj`: el v1 (dict). `tipo`: 'compra'|'venta'. `ajustes`: los de servicios.factura.AJUSTES. Devuelve
    {nombre, csv (str | ""), revisar [[…]], omitidos [[…]]}."""
    if tipo not in USO:
        raise ValueError("tipo must be 'compra' or 'venta'")
    entrada = v1._clasificar(obj, "frappe", "")
    cuentas, plantillas = mapa_a_conector(mapa_impuestos)
    res = erp.convertir([entrada], mi_nif or "", USO[tipo], params=dict(ajustes or {}), plantillas=plantillas,
                        cuentas=cuentas)
    nombre, texto = erp.FICHERO[USO[tipo]], ""
    filas = res["ficheros"].get(nombre)
    if filas:
        cab, lin = erp.COLUMNAS[USO[tipo]]
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=",", quoting=csv.QUOTE_ALL, lineterminator="\n")   # = escribir_erpnext
        w.writerow(cab + lin)
        for f in filas:
            w.writerow([v1.celda_segura(c) for c in f])
        texto = buf.getvalue()
    return {"nombre": nombre, "csv": texto, "revisar": res["revisar"], "omitidos": res["omitidos"]}
