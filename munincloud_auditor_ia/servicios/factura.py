# -*- coding: utf-8 -*-
# Licencia MIT: ver LICENSE de la app.
"""Del `v1` terminado a los valores de `Purchase Invoice` / `Sales Invoice` en BORRADOR, o a «a revisar».

ENVUELVE la lógica de `lib/` (derivada del conector público, MIT: `munincloud_v1.py` md5 dc9d2ece y
`munincloud_erpnext.py` md5 754f74e1, sin su entrada y salida por línea de órdenes; md5 actuales en `lib/MD5`): `analizar` (dirección, rectificativa,
cuadre, motivos), `motivos_erpnext`, `lineas_erpnext` y `fila_iva`, los mismos que dan el CSV del Data Import (vía sin llave).
Lo que añade la app frente al conector:
  - `motivos` no vacío → NINGÚN valor de factura y estado `revisar`. Solo `forzar=True` («Create draft anyway»,
    que la capa de Frappe permite solo a contabilidad) da valores con motivos.
  - el impuesto sale SOLO del mapa de la compañía {(compra|venta, "21"|"10"|"4"|"0"): {"cuenta", "plantilla"}} que
    rellena el administrador; sin entrada para el tipo de la factura → `ERPNEXT_SIN_CUENTA_IVA` (del conector) y sin
    mapa ninguno → `SIN_MAPA_IMPUESTOS`: a revisar. Este núcleo no busca impuestos.
  - el tercero por NIF con `buscar_tercero(nif) -> name | None` (la capa de Frappe busca `Supplier`/`Customer` por
    `tax_id` en la compañía); sin él → `TERCERO_ERPNEXT_SIN_ID` → revisar.
  - `docstatus` 0 siempre, sin `naming_series` ni `name` (ERPNext numera).
"""
import importlib.util
import os
import sys
from decimal import Decimal

_LIB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib")


def _cargar(nombre):
    if nombre in sys.modules and getattr(sys.modules[nombre], "__file__", "").startswith(_LIB + os.sep):
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, os.path.join(_LIB, nombre + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod                      # munincloud_erpnext hace `import munincloud_v1`: que sea ESTE
    spec.loader.exec_module(mod)
    return mod


v1 = _cargar("munincloud_v1")
erp = _cargar("munincloud_erpnext")

USO = {"compra": v1.RECIBIDA, "venta": v1.EMITIDA}
DOCTYPE = {"compra": "Purchase Invoice", "venta": "Sales Invoice"}
CLAVES_IMPUESTO = ("21", "10", "4", "0")           # los tipos del mapa (suplidos / no sujeto van a revisar: ERPNEXT_SUPLIDOS)
# Los ajustes de la compañía que ERPNext exige y el v1 no trae (los mismos que NECESARIOS del conector).
AJUSTES = ("compania", "cuenta_acreedores", "cuenta_gasto", "cuenta_deudores", "cuenta_ingreso", "centro_coste", "uom")


def _motivo(codigo, texto):
    return {"codigo": codigo, "texto": texto}


def _num(texto):
    return float(Decimal(texto))


def mapa_a_conector(mapa_impuestos):
    """{(compra|venta, tipo): {cuenta, plantilla}} → (cuentas, plantillas) del conector, por RECIBIDA|EMITIDA."""
    cuentas, plantillas = {}, {}
    for (tipo, clave), v in (mapa_impuestos or {}).items():
        if tipo not in USO or not isinstance(v, dict):
            continue
        if v.get("cuenta"):
            cuentas[(USO[tipo], clave)] = v["cuenta"]
        if v.get("plantilla"):
            plantillas[(USO[tipo], clave)] = v["plantilla"]
    return cuentas, plantillas


def preparar_factura(trabajo, tipo, ajustes, mapa_impuestos, buscar_tercero, mi_nif="", forzar=False):
    """`trabajo`: el cuerpo de GET /v1/trabajos/{t}. `tipo`: 'compra'|'venta'. `ajustes`: los de AJUSTES (de la
    configuración de la compañía). Devuelve {estado, doctype, valores, motivos, avisos, contraparte_nif}. `estado`:
    'borrador' (valores listos para `frappe.get_doc(valores).insert()`), 'revisar' (valores None salvo `forzar`),
    'rechazado' o 'en_curso' (sin valores)."""
    if tipo not in USO:
        raise ValueError("tipo must be 'compra' or 'venta'")
    vacio = {"doctype": DOCTYPE[tipo], "valores": None, "motivos": [], "avisos": [], "contraparte_nif": ""}
    entrada = v1._clasificar(trabajo, "frappe", "")
    if entrada["documento"] is None:
        return {**vacio, "estado": "rechazado" if (trabajo or {}).get("estado") == "rechazado" else "en_curso"}
    doc = entrada["documento"]
    ajustes = {k: (ajustes or {}).get(k) for k in AJUSTES}
    a = v1.analizar(doc, mi_nif, USO[tipo], "")
    nif = a["contraparte"]["nif"] or ""
    avisos = [_motivo(c, t) for c, t in a["notas"]]
    if a["direccion"] not in erp.FICHERO:                 # dirección desconocida: ni forzando
        motivos = [_motivo(c, t) for c, t in a["motivos"]]
        return {**vacio, "estado": "revisar", "motivos": motivos, "avisos": avisos, "contraparte_nif": nif}

    cuentas, plantillas = mapa_a_conector(mapa_impuestos)
    lineas = erp.lineas_erpnext(doc, a)
    motivos = [_motivo(c, t) for c, t in a["motivos"] + erp.motivos_erpnext(a, doc, lineas, ajustes, cuentas)]
    if not cuentas:
        motivos.append(_motivo("SIN_MAPA_IMPUESTOS", "the administrator has not set the tax map for this company: "
                                                     "the app does not choose a tax"))
    tercero = buscar_tercero(nif) if nif else None
    if not tercero:
        motivos.append(_motivo("TERCERO_ERPNEXT_SIN_ID", "the tax id is not in this company's suppliers/customers"))

    base = {**vacio, "estado": "revisar" if motivos else "borrador", "motivos": motivos, "avisos": avisos,
            "contraparte_nif": nif}
    if motivos and not forzar:
        return base
    faltan = [k for k, _ in erp.NECESARIOS[a["direccion"]] if not ajustes.get(k)]
    if faltan or not lineas:                              # sin compañía o sin cuentas no hay factura: ni forzando
        return base

    uom = ajustes.get("uom") or erp.UOM_POR_OMISION
    compra = a["direccion"] == v1.RECIBIDA
    valores = {"doctype": DOCTYPE[tipo], "docstatus": 0, "company": ajustes["compania"], "currency": "EUR",
               "posting_date": a["fecha"] or None, "set_posting_time": 1,
               "is_return": 1 if a["es_rectificativa"] else 0}
    if compra:
        valores.update({"bill_no": a["numero"] or None, "bill_date": a["fecha"] or None,
                        "credit_to": ajustes["cuenta_acreedores"]})
    else:
        valores.update({"remarks": f"Nº original: {a['numero']}", "debit_to": ajustes["cuenta_deudores"]})
    if tercero:
        valores["supplier" if compra else "customer"] = tercero
    items = []
    for concepto, qty, precio, clave in lineas:
        it = {"item_name": concepto[:erp.LARGO_ITEM_NAME], "description": concepto, "qty": _num(qty), "uom": uom,
              "rate": _num(precio)}
        if compra:
            it["expense_account"] = ajustes["cuenta_gasto"]
        else:
            it.update({"income_account": ajustes["cuenta_ingreso"], "cost_center": ajustes["centro_coste"]})
        plantilla = plantillas.get((a["direccion"], clave)) if clave is not None else None
        if plantilla:
            it["item_tax_template"] = plantilla
        items.append(it)
    valores["items"] = items
    celdas = erp.fila_iva(a, cuentas) or []               # [] sin IVA que poner; None (sin cuenta, forzando) → sin fila
    nombres = [c[len("taxes."):] for c in (erp.TAX_COMPRA if compra else erp.TAX_VENTA)]
    taxes = []
    if celdas:
        fila = dict(zip(nombres, celdas))
        fila["tax_amount"] = _num(fila["tax_amount"])
        taxes.append(fila)
    valores["taxes"] = taxes
    base["valores"] = valores
    return base


def crear_borrador(get_doc, valores):
    """La única escritura en ERPNext: `get_doc(valores).insert()` SIN argumentos (los permisos del usuario mandan)
    y nunca `submit`. Devuelve el documento; si no queda en borrador, ValueError."""
    if not isinstance(valores, dict) or valores.get("doctype") not in DOCTYPE.values():
        raise ValueError("not an invoice")
    if valores.get("docstatus", 0) != 0:
        raise ValueError("only drafts are created")
    doc = get_doc(dict(valores))
    doc.insert()
    if getattr(doc, "docstatus", 0) not in (0, None):
        raise ValueError("the invoice is not a draft")
    return doc
