"""Importación del presupuesto desde el Excel de RinoCost o una planilla propia."""
import base64, binascii, io, json, re, unicodedata
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Item
from .main import actual, bd, gerente, propio

class ItemInfo(Base):
    __tablename__ = "item_info"
    item_id: Mapped[int] = col(ForeignKey("item.id"), primary_key=True)
    modulo: Mapped[str] = col(String(200), default="")
    costo: Mapped[Decimal | None] = col(Numeric(18, 4))  # costo directo unitario previsto
    apu: Mapped[str] = col(Text, default="[]")

rutas = APIRouter(prefix="/api/proyectos/{pid}")
# No forman parte del costo directo: se comparan aparte.
INDIRECTOS = re.compile(r"^(GASTOS GENERALES|UTILIDAD|IMPUESTOS IT\b|IT\b)", re.I)

def extras(s, iid, con_costo):
    x = s.get(ItemInfo, iid)
    return {"modulo": x.modulo if x else "",
            "costo": float(x.costo) if con_costo and x and x.costo is not None else None,
            "apu": json.loads(x.apu) if con_costo and x else []}

def poner_costo(s, iid, costo):
    x = s.get(ItemInfo, iid)
    if x:
        x.costo = costo
    elif costo is not None:
        s.add(ItemInfo(item_id=iid, costo=costo))

def borrar(s, item):
    x = s.get(ItemInfo, item.id)
    if x:
        s.delete(x); s.flush()
    s.delete(item)

def plano(t):
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())

def numero(v):
    if isinstance(v, (int, float)):
        d = Decimal(str(v))
    else:
        t = str(v or "").strip().replace(" ", "")
        if "," in t:  # 1.234,50 o 1234,5
            t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
        try:
            d = Decimal(t)
        except InvalidOperation:
            return None
    return d.quantize(Decimal("0.0001")) if d.is_finite() and 0 <= d < Decimal("1e12") else None

def columnas(fila):
    r = {}
    for n, v in enumerate(fila):
        t = plano(v)
        for clave, ok in (("numero", t in ("item", "n", "no", "nro", "n°")), ("descripcion", t.startswith(("descripcion", "actividad"))),
                          ("unidad", t.startswith("unid") or t == "und"), ("cantidad", t.startswith(("cantidad", "metrado"))),
                          ("precio", t.startswith(("precio unitario", "p.u", "pu")) and "literal" not in t or t == "precio"),
                          ("costo", t.startswith("costo") and "total" not in t)):
            if ok and clave not in r:
                r[clave] = n
    return r if {"descripcion", "unidad", "cantidad"} <= r.keys() else None

def leer_items(hoja):
    cols, modulo, items, omitidas = None, "", [], []
    for n, fila in enumerate(hoja.iter_rows(values_only=True), 1):
        if cols is None:
            cols = columnas(fila)
            continue
        val = lambda c: fila[cols[c]] if c in cols and cols[c] < len(fila) else None
        primero = str(fila[0] or "") if fila else ""
        if primero.startswith(">"):
            modulo = primero.lstrip("> ")[:200]
            continue
        desc, unidad = str(val("descripcion") or "").strip(), str(val("unidad") or "").strip()
        cant = numero(val("cantidad"))
        if not desc:
            continue
        if not unidad and val("cantidad") in (None, ""):
            modulo = desc[:200]  # fila de título de módulo en planillas propias
            continue
        precio = numero(val("precio")) if val("precio") not in (None, "") else Decimal(0)
        if len(desc) < 2 or not unidad or not cant or precio is None:
            omitidas.append(f"Fila {n}: {desc[:60]}")
            continue
        items.append({"numero": str(val("numero") or ""), "descripcion": desc[:300], "unidad": unidad[:20], "cantidad": cant,
                      "precio": precio, "costo": numero(val("costo")), "modulo": modulo, "apu": []})
    return items, omitidas

def leer_apu(hoja):
    """Hoja «Análisis de precios» de RinoCost: costo = insumos + cargas y herramientas, sin gastos generales, utilidad ni IT."""
    r, actual_ = {}, None
    for fila in hoja.iter_rows(values_only=True):
        a, b, c, d, e, f = (list(fila) + [None] * 6)[:6]
        titulo = re.match(r"^ÍTEM (.+?) — ", str(a or ""))
        if titulo:
            actual_ = r[titulo.group(1)] = {"costo": Decimal(0), "lineas": [], "completo": True}
        elif actual_ is None:
            continue
        elif a in ("Material", "Mano de obra", "Equipo"):
            cant, pre = numero(d), numero(e)
            if cant is None or pre is None:
                actual_["completo"] = False
                continue
            actual_["costo"] += cant * pre
            actual_["lineas"].append([a, str(b or ""), str(c or ""), float(cant), float(pre)])
        elif not a and b and isinstance(f, (int, float)) and not INDIRECTOS.match(str(b).strip()):
            actual_["costo"] += Decimal(str(f))
            actual_["lineas"].append(["Recargo", str(b), "", None, float(f)])
    return r

def leer(contenido: bytes):
    from openpyxl import load_workbook
    try:
        libro = load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
    except Exception:
        raise HTTPException(400, "No pude abrir el archivo. Debe ser un Excel .xlsx.")
    nombre = "Formulario B-1" if "Formulario B-1" in libro.sheetnames else None
    for hoja in [libro[nombre]] if nombre else libro.worksheets:
        items, omitidas = leer_items(hoja)
        if items:
            break
    else:
        raise HTTPException(400, "No encontré filas con las columnas Descripción, Unidad y Cantidad.")
    if "Análisis de precios" in libro.sheetnames:
        apus = leer_apu(libro["Análisis de precios"])
        for i in items:
            a = apus.get(i["numero"])
            if a and a["completo"] and a["lineas"]:
                i["costo"], i["apu"] = a["costo"].quantize(Decimal("0.0001")), a["lineas"]
    if len(items) > 2000:
        raise HTTPException(400, "El archivo tiene más de 2000 ítems.")
    return items, omitidas

class Archivo(BaseModel):
    data: str = Field(max_length=8_000_000)
    reemplazar: bool = False
    confirmar: bool = False

@rutas.post("/importar")
def importar(pid: int, d: Archivo, u=Depends(gerente), s=Depends(bd)):
    propio(s, u, pid)
    try:
        contenido = base64.b64decode(d.data.split(",")[-1], validate=True)
    except binascii.Error:
        raise HTTPException(400, "Archivo dañado.")
    items, omitidas = leer(contenido)
    viejos = s.scalars(select(Item).where(Item.proyecto_id == pid)).all()
    resumen = {"items": len(items), "con_costo": sum(i["costo"] is not None for i in items),
               "venta": float(sum(i["cantidad"] * i["precio"] for i in items)),
               "costo": float(sum(i["cantidad"] * i["costo"] for i in items if i["costo"] is not None)),
               "sin_precio": sum(not i["precio"] for i in items), "omitidas": omitidas[:20], "existentes": len(viejos),
               "muestra": [{"descripcion": i["descripcion"], "unidad": i["unidad"], "cantidad": float(i["cantidad"]), "precio": float(i["precio"]),
                            "costo": None if i["costo"] is None else float(i["costo"])} for i in items[:8]]}
    if not d.confirmar:
        return resumen
    if viejos:
        if not d.reemplazar:
            raise HTTPException(409, "La obra ya tiene ítems. Marca «Reemplazar» para sustituirlos.")
        from .catalogo import item_libre
        for i in viejos:
            borrar(s, item_libre(s, u, i.id))  # falla si alguno ya tiene movimientos
    for x in items:
        i = Item(proyecto_id=pid, descripcion=x["descripcion"], unidad=x["unidad"], cantidad=x["cantidad"], precio=x["precio"])
        s.add(i); s.flush()
        s.add(ItemInfo(item_id=i.id, modulo=x["modulo"], costo=x["costo"], apu=json.dumps(x["apu"], ensure_ascii=False)))
    s.commit()
    return resumen
