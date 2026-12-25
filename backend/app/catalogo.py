from datetime import date
from typing import Literal
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, or_, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Item, Proyecto
from .main import actual, bd, gerente, propio, visibles, con_tope, NuevoItem
from .dinero import mio
from .almacen import Almacen, Producto, Stock, Avance, vigentes, existencias
from .planillas import Linea, Modificacion
from .presupuesto import borrar, poner_costo

class Categoria(Base):
    __tablename__ = "categoria"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(100))

class ProductoInfo(Base):
    __tablename__ = "producto_info"
    producto_id: Mapped[int] = col(ForeignKey("producto.id"), primary_key=True)
    categoria_id: Mapped[int | None] = col(ForeignKey("categoria.id"))
    codigo: Mapped[str] = col(String(40), default="")
    minimo: Mapped[Decimal] = col(Numeric(18, 4), default=0)
    tipo: Mapped[str] = col(String(20), default="material", server_default="material")

class ObraInfo(Base):
    __tablename__ = "obra_info"
    proyecto_id: Mapped[int] = col(ForeignKey("proyecto.id"), primary_key=True)
    cliente: Mapped[str] = col(String(150), default="")
    ubicacion: Mapped[str] = col(String(200), default="")
    inicio: Mapped[date | None]
    fin: Mapped[date | None]
    estado: Mapped[str] = col(String(20), default="En ejecución")

rutas = APIRouter(prefix="/api/catalogo")

def bodega(u=Depends(actual)):
    if u.rol not in ("gerente", "administrador", "almacenero", "comprador"):
        raise HTTPException(403, "Tu rol no puede editar el catálogo.")
    return u

class Nombre(BaseModel):
    nombre: str = Field(min_length=2, max_length=100)

class DatosProducto(Nombre):
    unidad: str = Field(min_length=1, max_length=20)
    categoria_id: int | None = None
    codigo: str = Field("", max_length=40)
    minimo: Decimal = Field(0, ge=0)
    tipo: Literal["material", "insumo", "epp", "herramienta", "equipo"] = "material"

class DatosObra(Nombre):
    cliente: str = ""
    ubicacion: str = ""
    inicio: date | None = None
    fin: date | None = None
    estado: Literal["Por iniciar", "En ejecución", "Paralizada", "Concluida"] = "En ejecución"

@rutas.get("")
def catalogo(u=Depends(actual), s=Depends(bd)):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no ve el almacén.")
    de = lambda m: s.scalars(select(m).where(m.org_id == u.org_id).order_by(m.nombre)).all()
    cats = {c.id: c.nombre for c in de(Categoria)}
    stock = existencias(vigentes(s, u.org_id))
    productos = []
    for p in de(Producto):
        x = s.get(ProductoInfo, p.id)
        cant = sum((v[0] for (a, pid), v in stock.items() if pid == p.id), Decimal(0))
        cat = x.categoria_id if x else None
        productos.append({"id": p.id, "nombre": p.nombre, "unidad": p.unidad, "categoria_id": cat, "categoria": cats.get(cat, "Sin categoría"),
                          "tipo": x.tipo if x else "material", "codigo": x.codigo if x else "", "minimo": float(x.minimo) if x else 0, "existencia": float(cant),
                          "bajo": bool(x and x.minimo and cant < x.minimo)})
    return {"categorias": [{"id": i, "nombre": n} for i, n in cats.items()], "productos": productos}

@rutas.post("/categorias")
def nueva_categoria(d: Nombre, u=Depends(bodega), s=Depends(bd)):
    s.add(Categoria(org_id=u.org_id, nombre=d.nombre)); s.commit()
    return {"ok": True}

@rutas.delete("/categorias/{cid}")
def borrar_categoria(cid: int, u=Depends(bodega), s=Depends(bd)):
    c = mio(s, Categoria, cid, u.org_id)
    if s.scalar(select(ProductoInfo).where(ProductoInfo.categoria_id == cid).limit(1)):
        raise HTTPException(409, "La categoría tiene productos.")
    s.delete(c); s.commit()
    return {"ok": True}

def guardar_producto(s, u, p, d):
    if d.categoria_id:
        mio(s, Categoria, d.categoria_id, u.org_id)
    p.nombre, p.unidad = d.nombre, d.unidad
    s.add(p); s.flush()
    s.merge(ProductoInfo(producto_id=p.id, categoria_id=d.categoria_id, codigo=d.codigo, minimo=d.minimo, tipo=d.tipo)); s.commit()
    return {"ok": True}

@rutas.post("/productos")
def nuevo_producto(d: DatosProducto, u=Depends(bodega), s=Depends(bd)):
    return guardar_producto(s, u, Producto(org_id=u.org_id), d)

@rutas.put("/productos/{pid}")
def editar_producto(pid: int, d: DatosProducto, u=Depends(bodega), s=Depends(bd)):
    return guardar_producto(s, u, mio(s, Producto, pid, u.org_id), d)

@rutas.delete("/productos/{pid}")
def borrar_producto(pid: int, u=Depends(bodega), s=Depends(bd)):
    p = mio(s, Producto, pid, u.org_id)
    from .pedidos import PedidoLinea
    if s.scalar(select(PedidoLinea).where(PedidoLinea.producto_id == pid).limit(1)):
        raise HTTPException(409, "El producto está en un pedido y no se puede eliminar.")
    if s.scalar(select(Stock).where(Stock.producto_id == pid).limit(1)):
        raise HTTPException(409, "El producto tiene movimientos y no se puede eliminar.")
    info = s.get(ProductoInfo, pid)
    if info:
        s.delete(info); s.flush()
    s.delete(p); s.commit()
    return {"ok": True}

@rutas.put("/almacenes/{aid}")
def editar_almacen(aid: int, d: Nombre, u=Depends(gerente), s=Depends(bd)):
    mio(s, Almacen, aid, u.org_id).nombre = d.nombre; s.commit()
    return {"ok": True}

@rutas.delete("/almacenes/{aid}")
def borrar_almacen(aid: int, u=Depends(gerente), s=Depends(bd)):
    a = mio(s, Almacen, aid, u.org_id)
    if s.scalar(select(Stock).where(or_(Stock.origen_id == aid, Stock.destino_id == aid)).limit(1)):
        raise HTTPException(409, "El almacén tiene movimientos y no se puede eliminar.")
    s.delete(a); s.commit()
    return {"ok": True}

@rutas.get("/obras")
def obras(u=Depends(actual), s=Depends(bd)):
    r = []
    for p in visibles(s, u):
        x = s.get(ObraInfo, p.id) or ObraInfo(cliente="", ubicacion="", estado="En ejecución")
        r.append({"id": p.id, "nombre": p.nombre, "cliente": x.cliente, "ubicacion": x.ubicacion, "inicio": x.inicio, "fin": x.fin, "estado": x.estado})
    return r

def guardar_obra(s, p, d):
    p.nombre = d.nombre; s.add(p); s.flush()
    s.merge(ObraInfo(proyecto_id=p.id, **d.model_dump(exclude={"nombre"}))); s.commit()
    return {"ok": True}

@rutas.post("/obras")
def nueva_obra(d: DatosObra, u=Depends(gerente), s=Depends(bd)):
    con_tope(s, Proyecto, u, 1, "proyecto(s)")
    return guardar_obra(s, Proyecto(org_id=u.org_id), d)

@rutas.put("/obras/{pid}")
def editar_obra(pid: int, d: DatosObra, u=Depends(gerente), s=Depends(bd)):
    return guardar_obra(s, propio(s, u, pid), d)

def item_libre(s, u, iid):
    i = s.get(Item, iid)
    if not i:
        raise HTTPException(404, "Ítem no encontrado.")
    propio(s, u, i.proyecto_id)
    if any(s.scalar(select(m).where(m.item_id == iid).limit(1)) for m in (Avance, Stock, Linea, Modificacion)):
        raise HTTPException(409, "El ítem ya tiene movimientos. Usa un contrato modificatorio.")
    return i

@rutas.put("/items/{iid}")
def editar_item(iid: int, d: NuevoItem, u=Depends(gerente), s=Depends(bd)):
    i = item_libre(s, u, iid)
    for k, v in d.model_dump(exclude={"costo"}).items():
        setattr(i, k, v)
    poner_costo(s, i.id, d.costo)
    s.commit()
    return {"ok": True}

@rutas.delete("/items/{iid}")
def borrar_item(iid: int, u=Depends(gerente), s=Depends(bd)):
    borrar(s, item_libre(s, u, iid)); s.commit()
    return {"ok": True}
