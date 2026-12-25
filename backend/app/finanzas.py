from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base
from .main import actual, bd
from .dinero import Cuenta, Movimiento, JEFES, mio, solo_jefe

class CategoriaGasto(Base):
    __tablename__ = "categoria_gasto"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(100))

class Proveedor(Base):
    __tablename__ = "proveedor"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(150))
    nit: Mapped[str] = col(String(30), default="")
    telefono: Mapped[str] = col(String(30), default="")

class Detalle(Base):
    __tablename__ = "movimiento_detalle"
    dinero_id: Mapped[int] = col(ForeignKey("movimiento_dinero.id"), primary_key=True)
    categoria_id: Mapped[int | None] = col(ForeignKey("categoria_gasto.id"))
    proveedor_id: Mapped[int | None] = col(ForeignKey("proveedor.id"))
    documento: Mapped[str] = col(String(60), default="")
    fecha: Mapped[date | None]

class Comprobante(Base):
    __tablename__ = "comprobante"
    dinero_id: Mapped[int] = col(ForeignKey("movimiento_dinero.id"), primary_key=True)
    data: Mapped[str] = col(Text)

rutas = APIRouter(prefix="/api/finanzas")

def sin_contratista(u):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no puede hacer esto.")

def mi_mov(s, u, mid):
    m = s.get(Movimiento, mid)
    if not m or m.org_id != u.org_id or (u.rol not in JEFES and u.id not in (m.persona_id, m.creado_por)):
        raise HTTPException(404, "Movimiento no encontrado.")
    return m

@rutas.get("")
def resumen(u=Depends(actual), s=Depends(bd)):
    sin_contratista(u)
    de = lambda m: s.scalars(select(m).where(m.org_id == u.org_id).order_by(m.nombre)).all()
    propios = select(Movimiento.id).where(Movimiento.org_id == u.org_id)
    if u.rol not in JEFES:
        propios = propios.where((Movimiento.persona_id == u.id) | (Movimiento.creado_por == u.id))
    return {
        "categorias": [{"id": c.id, "nombre": c.nombre} for c in de(CategoriaGasto)],
        "proveedores": [{"id": p.id, "nombre": p.nombre, "nit": p.nit, "telefono": p.telefono} for p in de(Proveedor)],
        "detalle": {d.dinero_id: {"categoria_id": d.categoria_id, "proveedor_id": d.proveedor_id, "documento": d.documento, "fecha": d.fecha}
                    for d in s.scalars(select(Detalle).where(Detalle.dinero_id.in_(propios)))},
        "fotos": s.scalars(select(Comprobante.dinero_id).where(Comprobante.dinero_id.in_(propios))).all(),
    }

class Nombre(BaseModel):
    nombre: str = Field(min_length=2, max_length=100)

class NuevoProveedor(Nombre):
    nit: str = Field("", max_length=30)
    telefono: str = Field("", max_length=30)

@rutas.post("/categorias")
def categoria(d: Nombre, u=Depends(actual), s=Depends(bd)):
    solo_jefe(u); s.add(CategoriaGasto(org_id=u.org_id, nombre=d.nombre)); s.commit()
    return {"ok": True}

@rutas.post("/proveedores")
def proveedor(d: NuevoProveedor, u=Depends(actual), s=Depends(bd)):
    sin_contratista(u); s.add(Proveedor(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.delete("/{tipo}/{ident}")
def borrar(tipo: str, ident: int, u=Depends(actual), s=Depends(bd)):
    solo_jefe(u)
    opciones = {"categorias": (CategoriaGasto, Detalle.categoria_id), "proveedores": (Proveedor, Detalle.proveedor_id), "cuentas": (Cuenta, Movimiento.cuenta_id)}
    if tipo not in opciones:
        raise HTTPException(404, "No encontrado.")
    modelo, uso = opciones[tipo]
    x = mio(s, modelo, ident, u.org_id)
    if s.scalar(select(uso).where(uso == ident).limit(1)):
        raise HTTPException(409, "Tiene movimientos y no se puede eliminar.")
    s.delete(x); s.commit()
    return {"ok": True}

class DatosDetalle(BaseModel):
    categoria_id: int | None = None
    proveedor_id: int | None = None
    documento: str = Field("", max_length=60)
    fecha: date | None = None

@rutas.put("/detalle/{mid}")
def detallar(mid: int, d: DatosDetalle, u=Depends(actual), s=Depends(bd)):
    mi_mov(s, u, mid)
    if d.categoria_id:
        mio(s, CategoriaGasto, d.categoria_id, u.org_id)
    if d.proveedor_id:
        mio(s, Proveedor, d.proveedor_id, u.org_id)
    s.merge(Detalle(dinero_id=mid, **d.model_dump())); s.commit()
    return {"ok": True}

class Foto(BaseModel):
    data: str = Field(pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/=]+$", max_length=3_000_000)

@rutas.put("/foto/{mid}")
def subir(mid: int, d: Foto, u=Depends(actual), s=Depends(bd)):
    m = mi_mov(s, u, mid)
    if s.get(Comprobante, mid) and m.estado == "aprobado" and u.rol != "gerente":
        raise HTTPException(403, "Solo el gerente puede cambiar el recibo de un gasto aprobado.")
    s.merge(Comprobante(dinero_id=mid, data=d.data)); s.commit()
    return {"ok": True}

@rutas.get("/foto/{mid}")
def ver(mid: int, u=Depends(actual), s=Depends(bd)):
    mi_mov(s, u, mid)
    c = s.get(Comprobante, mid)
    if not c:
        raise HTTPException(404, "Sin recibo.")
    return {"data": c.data}
