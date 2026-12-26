"""Notas de entrada, salida y traslado: varios productos con un solo número."""
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Proyecto, Usuario, ahora
from .main import actual, bd, gerente
from .almacen import Almacen, Producto, Stock, NuevoStock, registrar, deshacer, vigentes
from .dinero import bloquear

class Comprobante(Base):
    __tablename__ = "nota_almacen"
    __table_args__ = (UniqueConstraint("org_id", "clase", "numero"),)
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    clase: Mapped[str] = col(String(10))
    numero: Mapped[int]
    motivo: Mapped[str] = col(String(20))
    fecha: Mapped[date]
    persona: Mapped[str] = col(String(100), default="")
    referencia: Mapped[str] = col(String(60), default="")
    observaciones: Mapped[str] = col(String(250), default="")
    anulacion: Mapped[str] = col(String(250), default="")
    creado_por: Mapped[int] = col(ForeignKey("usuario.id"))

class Linea(Base):
    __tablename__ = "nota_almacen_linea"
    stock_id: Mapped[int] = col(ForeignKey("movimiento_stock.id"), primary_key=True)
    comprobante_id: Mapped[int] = col(ForeignKey("nota_almacen.id"), index=True)

MOTIVOS = {"entrada": ("compra", "credito", "ingreso", "devolucion", "retorno"),
           "salida": ("consumo", "prestamo", "baja"), "traslado": ("traslado",)}
PREFIJO = {"entrada": "NE", "salida": "NS", "traslado": "NT"}
codigo = lambda c: f"{PREFIJO[c.clase]}-{c.numero:06d}"
hoy = lambda: (ahora() - timedelta(hours=4)).date()  # hora de Bolivia

def fecha_de(s, m):
    linea = s.get(Linea, m.id)
    return s.get(Comprobante, linea.comprobante_id).fecha if linea else (m.creado_en - timedelta(hours=4)).date()

class Detalle(BaseModel):
    producto_id: int
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    total: Decimal | None = Field(None, gt=0, max_digits=14, decimal_places=2)

class Nuevo(BaseModel):
    clase: Literal["entrada", "salida", "traslado"]
    motivo: str
    fecha: date
    almacen_id: int
    destino_id: int | None = None
    proyecto_id: int | None = None
    item_id: int | None = None
    cuenta_id: int | None = None
    acreedor: str | None = None
    vence: date | None = None
    persona: str = Field("", max_length=100)
    referencia: str = Field("", max_length=60)
    observaciones: str = Field("", max_length=250)
    lineas: list[Detalle] = Field(min_length=1, max_length=100)

rutas = APIRouter(prefix="/api/almacen/comprobantes")

@rutas.post("")
def crear(d: Nuevo, u=Depends(actual), s=Depends(bd)):
    bloquear(s, u)
    if d.motivo not in MOTIVOS[d.clase]:
        raise HTTPException(400, "Ese motivo no corresponde a este comprobante.")
    if d.fecha > hoy():
        raise HTTPException(400, "La fecha no puede ser futura.")
    if d.clase == "salida" and not d.persona.strip():
        raise HTTPException(400, "Indica quién recibe.")
    n = s.scalar(select(func.max(Comprobante.numero)).where(Comprobante.org_id == u.org_id, Comprobante.clase == d.clase)) or 0
    c = Comprobante(org_id=u.org_id, creado_por=u.id, numero=n + 1, **d.model_dump(include={"clase", "motivo", "fecha", "persona", "referencia", "observaciones"}))
    s.add(c); s.flush()
    comun = d.model_dump(include={"almacen_id", "destino_id", "proyecto_id", "item_id", "cuenta_id", "acreedor", "vence", "persona"})
    for x in d.lineas:  # si una línea falla no se guarda nada
        m = registrar(NuevoStock(tipo=d.motivo, documento=codigo(c), nota=d.observaciones or None, **comun, **x.model_dump()), u, s)
        s.add(Linea(stock_id=m.id, comprobante_id=c.id)); s.flush()
    s.commit()
    return {"id": c.id, "codigo": codigo(c)}

@rutas.get("")
def listar(u=Depends(actual), s=Depends(bd)):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no ve el almacén.")
    activos = {m.id for m in vigentes(s, u.org_id)}
    r = []
    for c in s.scalars(select(Comprobante).where(Comprobante.org_id == u.org_id).order_by(Comprobante.id.desc())):
        lineas, origen, destino, obra = [], "", "", ""
        for m in s.scalars(select(Stock).join(Linea, Linea.stock_id == Stock.id).where(Linea.comprobante_id == c.id).order_by(Stock.id)):
            p = s.get(Producto, m.producto_id)
            origen = s.get(Almacen, m.origen_id).nombre if m.origen_id else ""
            destino = s.get(Almacen, m.destino_id).nombre if m.destino_id else ""
            obra = s.get(Proyecto, m.proyecto_id).nombre if m.proyecto_id else ""
            lineas.append({"producto": p.nombre, "unidad": p.unidad, "cantidad": float(m.cantidad), "activo": m.id in activos,
                           "costo": None if u.rol == "almacenero" else float(m.costo)})
        r.append({"id": c.id, "codigo": codigo(c), "clase": c.clase, "motivo": c.motivo, "fecha": c.fecha.isoformat(),
                  "persona": c.persona, "referencia": c.referencia, "observaciones": c.observaciones, "anulacion": c.anulacion,
                  "origen": origen, "destino": destino, "obra": obra, "lineas": lineas,
                  "usuario": s.get(Usuario, c.creado_por).nombre, "anulado": not any(x["activo"] for x in lineas)})
    return r

class Motivo(BaseModel):
    motivo: str = Field(min_length=3, max_length=250)

@rutas.post("/{cid}/anular")
def anular(cid: int, d: Motivo, u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u)
    c = s.get(Comprobante, cid)
    if not c or c.org_id != u.org_id:
        raise HTTPException(404, "No encontrado.")
    activos = {m.id for m in vigentes(s, u.org_id)}
    ids = [i for i in s.scalars(select(Linea.stock_id).where(Linea.comprobante_id == cid).order_by(Linea.stock_id.desc())) if i in activos]
    if not ids:
        raise HTTPException(409, "Ya está anulado.")
    for i in ids:
        deshacer(i, u, s)
    c.anulacion = d.motivo; s.commit()
    return {"ok": True}
