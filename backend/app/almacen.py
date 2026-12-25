from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, func, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Item, Organizacion, Proyecto, Usuario, ahora
from .main import actual, bd, gerente, propio, visibles
from .presupuesto import ItemInfo
from .planillas import vigente
from .personal import costo_personal
from .dinero import Cuenta, Movimiento, bloquear, mio, revisar_saldo

TOPES = {"gratuito": 1, "profesional": 3, "empresa": 10, "corporativo": 30}

class Almacen(Base):
    __tablename__ = "almacen"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(100))

class Producto(Base):
    __tablename__ = "producto"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(150))
    unidad: Mapped[str] = col(String(20))

class Stock(Base):
    __tablename__ = "movimiento_stock"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    tipo: Mapped[str] = col(String(20))
    producto_id: Mapped[int] = col(ForeignKey("producto.id"))
    origen_id: Mapped[int | None] = col(ForeignKey("almacen.id"))
    destino_id: Mapped[int | None] = col(ForeignKey("almacen.id"))
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))
    costo: Mapped[Decimal] = col(Numeric(18, 2))
    proyecto_id: Mapped[int | None] = col(ForeignKey("proyecto.id"))
    item_id: Mapped[int | None] = col(ForeignKey("item.id"))
    dinero_id: Mapped[int | None] = col(ForeignKey("movimiento_dinero.id"))
    anulado: Mapped[bool] = col(default=False)
    creado_por: Mapped[int] = col(ForeignKey("usuario.id"))
    creado_en: Mapped[datetime] = col(default=ahora)

class Avance(Base):
    __tablename__ = "avance"
    id: Mapped[int] = col(primary_key=True)
    item_id: Mapped[int] = col(ForeignKey("item.id"), index=True)
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))
    fecha: Mapped[date]
    nota: Mapped[str] = col(String(250))
    creado_por: Mapped[int] = col(ForeignKey("usuario.id"))

rutas = APIRouter(prefix="/api")

def vigentes(s, org):
    q = select(Stock).outerjoin(Movimiento, Stock.dinero_id == Movimiento.id).where(
        Stock.org_id == org, Stock.anulado.is_(False),
        func.coalesce(Movimiento.estado, "aprobado").in_(["aprobado", "pendiente"]))
    return s.scalars(q.order_by(Stock.id)).all()

def existencias(movs):
    r = {}
    for m in movs:
        for alm, signo in ((m.destino_id, 1), (m.origen_id, -1)):
            if alm:
                x = r.setdefault((alm, m.producto_id), [Decimal(0), Decimal(0)])
                x[0] += signo * m.cantidad
                x[1] += signo * m.costo
    return r

def revisar_anulacion(s, org, m: Stock):
    """No deja quitar un ingreso si después ya salió material de ese almacén."""
    if m.destino_id and any(x.id > m.id and x.origen_id == m.destino_id and x.producto_id == m.producto_id for x in vigentes(s, org)):
        raise HTTPException(409, "Ya salió material después de este ingreso. Anula primero esas salidas.")

class NuevoAlmacen(BaseModel):
    nombre: str = Field(min_length=2)

class NuevoProducto(NuevoAlmacen):
    unidad: str = Field(min_length=1)

class NuevoStock(BaseModel):
    tipo: Literal["compra", "consumo", "traslado", "baja"]
    producto_id: int
    almacen_id: int
    destino_id: int | None = None
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    total: Decimal | None = Field(None, gt=0, max_digits=14, decimal_places=2)
    cuenta_id: int | None = None
    proyecto_id: int | None = None
    item_id: int | None = None

def permitir(u, *roles):
    if u.rol not in ("gerente", "administrador", *roles):
        raise HTTPException(403, "Tu rol no puede hacer esto.")

@rutas.get("/almacen")
def resumen(u=Depends(actual), s=Depends(bd)):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no ve el almacén.")
    org, ver = u.org_id, u.rol != "almacenero"
    todos = lambda modelo: s.scalars(select(modelo).where(modelo.org_id == org)).all()
    alm = {a.id: a.nombre for a in todos(Almacen)}
    pro = {p.id: p for p in todos(Producto)}
    movs = vigentes(s, org)
    obras = [p.id for p in visibles(s, u)]
    items = s.execute(select(Item, Proyecto.nombre).join(Proyecto, Item.proyecto_id == Proyecto.id).where(Proyecto.id.in_(obras)))
    return {
        "almacenes": [{"id": i, "nombre": n} for i, n in alm.items()],
        "productos": [{"id": p.id, "nombre": p.nombre, "unidad": p.unidad} for p in pro.values()],
        "items": [{"id": i.id, "nombre": f"{obra}: {i.descripcion}"} for i, obra in items],
        "stock": [{"almacen": alm[a], "producto": pro[p].nombre, "unidad": pro[p].unidad, "cantidad": float(c),
                   "valor": float(v) if ver else None} for (a, p), (c, v) in existencias(movs).items() if c],
        "movimientos": [{"id": m.id, "tipo": m.tipo, "producto": pro[m.producto_id].nombre, "cantidad": float(m.cantidad),
                         "almacen": alm[m.origen_id or m.destino_id]} for m in reversed(movs)],
    }

@rutas.post("/almacen/almacenes")
def nuevo_almacen(d: NuevoAlmacen, u=Depends(gerente), s=Depends(bd)):
    org = s.get(Organizacion, u.org_id, with_for_update=True)
    if s.scalar(select(func.count()).select_from(Almacen).where(Almacen.org_id == org.id)) >= TOPES[org.plan]:
        raise HTTPException(403, f"Tu plan permite {TOPES[org.plan]} almacén(es).")
    s.add(Almacen(org_id=org.id, nombre=d.nombre)); s.commit()
    return {"ok": True}

@rutas.post("/almacen/productos")
def nuevo_producto(d: NuevoProducto, u=Depends(actual), s=Depends(bd)):
    permitir(u, "almacenero", "comprador")
    s.add(Producto(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.post("/almacen/movimientos")
def mover(d: NuevoStock, u=Depends(actual), s=Depends(bd)):
    bloquear(s, u)
    permitir(u, "residente", "comprador" if d.tipo == "compra" else "almacenero")
    p = mio(s, Producto, d.producto_id, u.org_id)
    a = mio(s, Almacen, d.almacen_id, u.org_id)
    m = Stock(org_id=u.org_id, creado_por=u.id, tipo=d.tipo, producto_id=p.id, cantidad=d.cantidad)
    if d.tipo == "compra":
        from .pedidos import exigido
        if exigido(s, u):
            raise HTTPException(409, "Tu empresa compra por pedido. Créalo en la sección Pedidos.")
        if not d.total:
            raise HTTPException(400, "Indica el importe total.")
        g = Movimiento(org_id=u.org_id, creado_por=u.id, tipo="gasto", monto=d.total, concepto=f"Compra: {p.nombre}"[:250])
        if d.cuenta_id:
            permitir(u)
            g.cuenta_id = mio(s, Cuenta, d.cuenta_id, u.org_id).id
        else:
            g.persona_id = u.id
        plan = s.get(Organizacion, u.org_id).plan
        g.estado = "aprobado" if plan == "gratuito" or u.rol == "gerente" else "pendiente"
        if g.estado == "aprobado":
            revisar_saldo(s, g)
        s.add(g); s.flush()
        m.destino_id, m.costo, m.dinero_id = a.id, d.total, g.id
    else:
        hay, valor = existencias(vigentes(s, u.org_id)).get((a.id, p.id), (Decimal(0), Decimal(0)))
        if d.cantidad > hay:
            raise HTTPException(400, f"Solo hay {float(hay):g} {p.unidad} en {a.nombre}.")
        m.origen_id = a.id
        m.costo = valor if d.cantidad == hay else (valor * d.cantidad / hay).quantize(Decimal("0.01"))
        if d.tipo == "traslado":
            m.destino_id = mio(s, Almacen, d.destino_id, u.org_id).id
            if m.destino_id == a.id:
                raise HTTPException(400, "Elige un almacén de destino distinto.")
        if d.tipo == "consumo":
            item = s.get(Item, d.item_id) if d.item_id else None
            if d.item_id and not item:
                raise HTTPException(400, "Ítem no encontrado.")
            pid = item.proyecto_id if item else d.proyecto_id
            if not pid:
                raise HTTPException(400, "Elige la obra o el ítem donde se usó.")
            m.proyecto_id, m.item_id = propio(s, u, pid).id, d.item_id
    s.add(m); s.commit()
    return {"ok": True}

@rutas.post("/almacen/movimientos/{mid}/anular")
def anular(mid: int, u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u)
    m = s.get(Stock, mid)
    if not m or m.org_id != u.org_id or m.anulado:
        raise HTTPException(404, "No encontrado.")
    if m.tipo == "compra":
        raise HTTPException(409, "Una compra se anula desde Dinero.")
    revisar_anulacion(s, u.org_id, m)
    m.anulado = True; s.commit()
    return {"ok": True}

class NuevoAvance(BaseModel):
    item_id: int
    cantidad: Decimal = Field(max_digits=14, decimal_places=4)
    fecha: date
    nota: str = Field(min_length=2, max_length=250)

@rutas.get("/proyectos/{pid}/avance")
def ver_avance(pid: int, u=Depends(actual), s=Depends(bd)):
    propio(s, u, pid)
    if u.rol not in ("gerente", "administrador", "residente"):
        raise HTTPException(403, "Tu rol no ve el avance.")
    consumos = [m for m in vigentes(s, u.org_id) if m.tipo == "consumo" and m.proyecto_id == pid]
    directos = sum((x.monto for x in s.scalars(select(Movimiento).where(
        Movimiento.proyecto_id == pid, Movimiento.tipo == "gasto", Movimiento.estado == "aprobado"))), Decimal(0))
    filas, total, ejecutado = [], Decimal(0), Decimal(0)
    previsto, sin_costo = Decimal(0), False
    for i in s.scalars(select(Item).where(Item.proyecto_id == pid)):
        hecho = sum((a.cantidad for a in s.scalars(select(Avance).where(Avance.item_id == i.id))), Decimal(0))
        cant = vigente(s, i)
        total += cant * i.precio; ejecutado += min(hecho, cant) * i.precio
        info = s.get(ItemInfo, i.id)
        if info and info.costo is not None:
            previsto += cant * info.costo
        else:
            sin_costo = True
        filas.append({"id": i.id, "descripcion": i.descripcion, "unidad": i.unidad, "cantidad": float(cant),
                      "ejecutado": float(hecho), "material": float(sum((m.costo for m in consumos if m.item_id == i.id), Decimal(0)))})
    gastado = costo_personal(s, pid) + directos + sum((m.costo for m in consumos), Decimal(0))
    # con costo en todos los ítems se compara costo contra costo; si no, contra el precio de venta
    base = previsto if previsto and not sin_costo else total
    return {"items": filas, "gastado": float(gastado), "base": "costo" if previsto and not sin_costo else "venta",
            "fisico": float(ejecutado / total * 100) if total else 0,
            "financiero": float(gastado / base * 100) if base else 0}

@rutas.post("/avance")
def avanzar(d: NuevoAvance, u=Depends(actual), s=Depends(bd)):
    permitir(u, "residente"); bloquear(s, u)
    item = s.get(Item, d.item_id)
    if not item:
        raise HTTPException(404, "Ítem no encontrado.")
    propio(s, u, item.proyecto_id)
    previo = sum((a.cantidad for a in s.scalars(select(Avance).where(Avance.item_id == item.id))), Decimal(0))
    if d.cantidad == 0 or previo + d.cantidad < 0:
        raise HTTPException(400, "La cantidad no es válida.")
    s.add(Avance(creado_por=u.id, **d.model_dump())); s.commit()
    return {"ok": True}
