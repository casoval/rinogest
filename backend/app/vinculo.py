"""Importar insumos de las bibliotecas de RinoCost como productos del almacén.
Usa la sesión Rino de quien lo pide: RinoCost decide qué bibliotecas puede ver."""
import json, os, urllib.request
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import ForeignKey, String, UniqueConstraint, delete, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base
from .main import actual, bd
from .almacen import Producto, Stock
from .pedidos import PedidoLinea
from .catalogo import ProductoInfo

rutas = APIRouter(prefix="/api/rinocost")
TIPOS = {"material": "material", "equipo": "equipo"}  # la mano de obra no es algo que se almacene

class Biblioteca(Base):
    __tablename__ = "vinculo_biblioteca"
    __table_args__ = (UniqueConstraint("org_id", "biblioteca_id"),)
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    biblioteca_id: Mapped[int]
    nombre: Mapped[str] = col(String(200))

class Insumo(Base):
    """Producto enlazado y cómo se veía en RinoCost la última vez que se aplicó."""
    __tablename__ = "vinculo_insumo"
    producto_id: Mapped[int] = col(ForeignKey("producto.id", ondelete="CASCADE"), primary_key=True)
    vinculo_id: Mapped[int] = col(ForeignKey("vinculo_biblioteca.id", ondelete="CASCADE"), index=True)
    recurso_id: Mapped[int]
    nombre: Mapped[str] = col(String(100))
    unidad: Mapped[str] = col(String(20))

def leer(pedido: Request, ruta: str):
    base, token = os.getenv("RINOCOST_URL", "").rstrip("/"), pedido.cookies.get("rc_sesion", "")
    if not base:
        raise HTTPException(503, "La conexión con RinoCost no está configurada.")
    if not token or not token.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(409, "Inicia sesión en casoval.com/apps y vuelve a intentar.")
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{base}/api/bibliotecas{ruta}", headers={"Cookie": f"rc_sesion={token}"}), timeout=20) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        raise HTTPException(502, "No se pudo leer RinoCost. Comprueba que tu sesión siga abierta.")

def clave(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()[:100]

class Catalogo(Base):
    """Copia al día de las bibliotecas elegidas, para que todo el equipo las use sin cuenta en RinoCost."""
    __tablename__ = "catalogo_insumo"
    __table_args__ = (UniqueConstraint("vinculo_id", "recurso_id"),)
    id: Mapped[int] = col(primary_key=True)
    vinculo_id: Mapped[int] = col(ForeignKey("vinculo_biblioteca.id", ondelete="CASCADE"), index=True)
    recurso_id: Mapped[int]
    nombre: Mapped[str] = col(String(100))
    unidad: Mapped[str] = col(String(20))
    tipo: Mapped[str] = col(String(20))
    codigo: Mapped[str] = col(String(40), default="")

def jefe(u=Depends(actual)):
    if u.rol not in ("gerente", "administrador"):
        raise HTTPException(403, "Solo el gerente o administrador elige las bibliotecas.")
    return u

def equipo(u=Depends(actual)):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no ve el almacén.")
    return u

def vinculo(s, org, bid):
    return s.scalar(select(Biblioteca).where(Biblioteca.org_id == org, Biblioteca.biblioteca_id == bid))

def usado(s, pid):
    return any(s.scalar(select(m.id).where(m.producto_id == pid).limit(1)) for m in (Stock, PedidoLinea))

def refrescar(pedido, s, v):
    """Trae la biblioteca y actualiza los productos ya creados. La unidad no cambia si ya hay movimientos."""
    datos = leer(pedido, f"/{v.biblioteca_id}/recursos")  # si falla, se conserva la copia anterior
    s.execute(delete(Catalogo).where(Catalogo.vinculo_id == v.id))
    enlaces = {e.recurso_id: e for e in s.scalars(select(Insumo).where(Insumo.vinculo_id == v.id))}
    nombres = {clave(p.nombre): p.id for p in s.scalars(select(Producto).where(Producto.org_id == v.org_id))}
    for r in datos:
        nombre, unidad = " ".join(r["nombre"].split())[:100], (r["unidad"] or "u")[:20]
        if r["tipo"] not in TIPOS or len(nombre) < 2:
            continue
        codigo = (r.get("codigo") or "")[:40]
        s.add(Catalogo(vinculo_id=v.id, recurso_id=r["id"], nombre=nombre, unidad=unidad, tipo=TIPOS[r["tipo"]], codigo=codigo))
        e = enlaces.get(r["id"])
        p = s.get(Producto, e.producto_id) if e else None
        if not p:
            continue
        if nombres.get(clave(nombre), p.id) == p.id:
            p.nombre = e.nombre = nombre
        if unidad != p.unidad and not usado(s, p.id):
            p.unidad = e.unidad = unidad
        info = s.get(ProductoInfo, p.id)
        if info and codigo:
            info.codigo = codigo
    s.flush()

@rutas.get("/bibliotecas")
def bibliotecas(pedido: Request, u=Depends(jefe)):
    return [{"id": b["id"], "nombre": b["nombre"]} for b in leer(pedido, "")]

@rutas.get("/vinculos")
def vinculos(u=Depends(equipo), s=Depends(bd)):
    return [{"id": v.biblioteca_id, "nombre": v.nombre}
            for v in s.scalars(select(Biblioteca).where(Biblioteca.org_id == u.org_id).order_by(Biblioteca.nombre))]

@rutas.post("/vinculos/{bid}")
def usar_biblioteca(bid: int, pedido: Request, u=Depends(jefe), s=Depends(bd)):
    nombre = next((b["nombre"] for b in leer(pedido, "") if b["id"] == bid), None)
    if nombre is None:
        raise HTTPException(404, "No encontramos esa biblioteca.")
    v = vinculo(s, u.org_id, bid)
    if not v:
        v = Biblioteca(org_id=u.org_id, biblioteca_id=bid, nombre=nombre[:200]); s.add(v); s.flush()
    refrescar(pedido, s, v); s.commit()
    return {"ok": True}

@rutas.delete("/vinculos/{bid}")
def quitar(bid: int, u=Depends(jefe), s=Depends(bd)):
    v = vinculo(s, u.org_id, bid)
    if v:  # los productos y sus existencias se quedan
        for m in (Catalogo, Insumo):
            s.execute(delete(m).where(m.vinculo_id == v.id))
        s.delete(v); s.commit()
    return {"ok": True}

@rutas.post("/sincronizar")
def sincronizar(pedido: Request, u=Depends(jefe), s=Depends(bd)):
    fallos = 0
    for v in s.scalars(select(Biblioteca).where(Biblioteca.org_id == u.org_id)).all():
        try:
            refrescar(pedido, s, v); s.commit()
        except HTTPException:
            s.rollback(); fallos += 1
    return {"fallos": fallos}

def filas(s, org):
    return s.scalars(select(Catalogo).join(Biblioteca, Biblioteca.id == Catalogo.vinculo_id)
                     .where(Biblioteca.org_id == org).order_by(Catalogo.nombre))

@rutas.get("/catalogo")
def catalogo(u=Depends(equipo), s=Depends(bd)):
    """Insumos de la biblioteca que todavía no tienen ficha en el almacén."""
    ya = {clave(n) for n in s.scalars(select(Producto.nombre).where(Producto.org_id == u.org_id))}
    enlazados = {(e.vinculo_id, e.recurso_id) for e in s.scalars(select(Insumo))}
    r = []
    for c in filas(s, u.org_id):
        if clave(c.nombre) not in ya and (c.vinculo_id, c.recurso_id) not in enlazados:
            ya.add(clave(c.nombre)); r.append({"id": c.id, "nombre": c.nombre, "unidad": c.unidad})
    return r

@rutas.post("/catalogo/{cid}/usar")
def usar(cid: int, u=Depends(equipo), s=Depends(bd)):
    """Crea la ficha de almacén la primera vez que se usa un insumo."""
    c = s.get(Catalogo, cid)
    v = s.get(Biblioteca, c.vinculo_id) if c else None
    if not v or v.org_id != u.org_id:
        raise HTTPException(404, "Ese insumo ya no está en la biblioteca. Recarga la página.")
    p = next((p for p in s.scalars(select(Producto).where(Producto.org_id == u.org_id)) if clave(p.nombre) == clave(c.nombre)), None)
    if not p:
        p = Producto(org_id=u.org_id, nombre=c.nombre, unidad=c.unidad); s.add(p); s.flush()
        s.add(ProductoInfo(producto_id=p.id, codigo=c.codigo, tipo=c.tipo))
    if not s.get(Insumo, p.id):
        s.add(Insumo(producto_id=p.id, vinculo_id=v.id, recurso_id=c.recurso_id, nombre=c.nombre, unidad=p.unidad))
    s.commit()
    return {"producto_id": p.id}

@rutas.get("/insumos")
def insumos(u=Depends(equipo), s=Depends(bd)):
    """Todos los insumos de las bibliotecas vinculadas (solo lectura)."""
    libs = {v.id: v.nombre for v in s.scalars(select(Biblioteca).where(Biblioteca.org_id == u.org_id))}
    return [{"id": c.id, "biblioteca": libs[c.vinculo_id], "codigo": c.codigo, "nombre": c.nombre, "unidad": c.unidad, "tipo": c.tipo}
            for c in filas(s, u.org_id)]

@rutas.post("/importar/{bid}")
def importar(bid: int, pedido: Request, u=Depends(jefe), s=Depends(bd)):
    """Copia los insumos como productos propios, sin vínculo: se pueden editar y no vuelven a cambiar solos."""
    ya = {clave(n) for n in s.scalars(select(Producto.nombre).where(Producto.org_id == u.org_id))}
    nuevos = 0
    for r in leer(pedido, f"/{bid}/recursos"):
        nombre = " ".join(r["nombre"].split())[:100]
        if r["tipo"] not in TIPOS or len(nombre) < 2 or clave(nombre) in ya:
            continue
        p = Producto(org_id=u.org_id, nombre=nombre, unidad=(r["unidad"] or "u")[:20]); s.add(p); s.flush()
        s.add(ProductoInfo(producto_id=p.id, codigo=(r.get("codigo") or "")[:40], tipo=TIPOS[r["tipo"]]))
        ya.add(clave(nombre)); nuevos += 1
    s.commit()
    return {"nuevos": nuevos}
