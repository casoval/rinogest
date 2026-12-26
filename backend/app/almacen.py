from datetime import date, datetime, timedelta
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
from .dinero import Cuenta, Deuda, Movimiento, bloquear, mio, revisar_saldo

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

class Extra(Base):
    """Dato adicional de un movimiento: deuda de una compra a crédito o nota de un conteo."""
    __tablename__ = "stock_extra"
    stock_id: Mapped[int] = col(ForeignKey("movimiento_stock.id"), primary_key=True)
    deuda_id: Mapped[int | None] = col(ForeignKey("deuda.id"))
    nota: Mapped[str] = col(String(250), default="")

class Vale(Base):
    """Quién entrega o recibe y con qué documento."""
    __tablename__ = "stock_vale"
    stock_id: Mapped[int] = col(ForeignKey("movimiento_stock.id"), primary_key=True)
    persona: Mapped[str] = col(String(100), default="")
    documento: Mapped[str] = col(String(40), default="")

RETORNABLES = ("herramienta", "equipo")

def prestado(s, org, producto, persona):
    """Cantidad y costo que esa persona todavía no devolvió."""
    c, v = Decimal(0), Decimal(0)
    for m in vigentes(s, org):
        if m.producto_id == producto and m.tipo in ("prestamo", "retorno") and getattr(s.get(Vale, m.id), "persona", "").lower() == persona.lower():
            signo = 1 if m.tipo == "prestamo" else -1
            c += signo * m.cantidad; v += signo * m.costo
    return c, v

rutas = APIRouter(prefix="/api")

def usado(s, org, producto, proyecto, item):
    """Cantidad y costo consumidos en la obra o ítem, descontando devoluciones."""
    c, v = Decimal(0), Decimal(0)
    for m in vigentes(s, org):
        if (m.producto_id, m.proyecto_id, m.item_id) == (producto, proyecto, item) and m.tipo in ("consumo", "devolucion"):
            signo = 1 if m.tipo == "consumo" else -1
            c += signo * m.cantidad; v += signo * m.costo
    return c, v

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
    tipo: Literal["compra", "credito", "consumo", "devolucion", "traslado", "baja", "conteo", "ingreso", "prestamo", "retorno"]
    persona: str = Field("", max_length=100)
    documento: str = Field("", max_length=40)
    producto_id: int
    almacen_id: int
    destino_id: int | None = None
    cantidad: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    acreedor: str | None = None
    vence: date | None = None
    nota: str | None = Field(None, max_length=250)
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
        "movimientos": [fila(s, m, alm, pro, ver) for m in reversed(movs)],
    }

def fila(s, m, alm, pro, ver):
    v = s.get(Vale, m.id)
    from .comprobantes import fecha_de
    obra = s.get(Proyecto, m.proyecto_id) if m.proyecto_id else None
    return {"id": m.id, "tipo": m.tipo, "producto_id": m.producto_id, "producto": pro[m.producto_id].nombre,
            "cantidad": float(m.cantidad), "almacen": alm[m.origen_id or m.destino_id],
            "origen": alm.get(m.origen_id, ""), "destino": alm.get(m.destino_id, ""),
            "fecha": fecha_de(s, m).isoformat(), "costo": float(m.costo) if ver else None,
            "obra": obra.nombre if obra else "", "persona": v.persona if v else "", "documento": v.documento if v else "",
            "nota": getattr(s.get(Extra, m.id), "nota", "")}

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
def mover_uno(d: NuevoStock, u=Depends(actual), s=Depends(bd)):
    registrar(d, u, s); s.commit()
    return {"ok": True}

def registrar(d, u, s):
    bloquear(s, u)
    if d.tipo in ("credito", "ingreso"):
        permitir(u)
    else:
        permitir(u, "residente", "comprador" if d.tipo == "compra" else "almacenero")
    if d.tipo == "conteo" and u.rol == "residente":
        raise HTTPException(403, "Tu rol no puede hacer esto.")
    if d.tipo != "conteo" and not d.cantidad:
        raise HTTPException(400, "La cantidad debe ser mayor que cero.")
    p = mio(s, Producto, d.producto_id, u.org_id)
    a = mio(s, Almacen, d.almacen_id, u.org_id)
    m = Stock(org_id=u.org_id, creado_por=u.id, tipo=d.tipo, producto_id=p.id, cantidad=d.cantidad)
    extra = None
    persona = d.persona.strip()
    if d.tipo in ("prestamo", "retorno") and not persona:
        raise HTTPException(400, "Indica quién recibe o devuelve.")
    from .catalogo import ProductoInfo
    info = s.get(ProductoInfo, p.id)
    retornable = bool(info and info.tipo in RETORNABLES)
    if d.tipo == "consumo" and retornable:
        raise HTTPException(400, "Las herramientas y equipos no se consumen. Usa Préstamo.")
    if d.tipo == "prestamo" and not retornable:
        raise HTTPException(400, "Solo se prestan herramientas y equipos. Revisa el tipo del producto.")
    if d.tipo in ("compra", "credito"):
        from .pedidos import exigido
        if exigido(s, u):
            raise HTTPException(409, "Tu empresa compra por pedido. Créalo en la sección Pedidos.")
        if not d.total:
            raise HTTPException(400, "Indica el importe total.")
    if d.tipo == "credito":
        if not (d.acreedor or "").strip() or not d.vence:
            raise HTTPException(400, "Indica el proveedor y la fecha de vencimiento.")
        deuda = Deuda(org_id=u.org_id, acreedor=d.acreedor.strip()[:150], total=d.total, vence=d.vence)
        s.add(deuda); s.flush()
        m.destino_id, m.costo, extra = a.id, d.total, Extra(deuda_id=deuda.id)
    elif d.tipo == "compra":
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
    elif d.tipo == "devolucion":
        item = s.get(Item, d.item_id) if d.item_id else None
        pid = item.proyecto_id if item else d.proyecto_id
        if not pid or (d.item_id and not item):
            raise HTTPException(400, "Elige la obra o el ítem de donde vuelve.")
        propio(s, u, pid)
        c, v = usado(s, u.org_id, p.id, pid, d.item_id)
        if d.cantidad > c:
            raise HTTPException(400, f"Ahí solo quedan {float(c):g} {p.unidad} consumidos.")
        m.destino_id, m.proyecto_id, m.item_id = a.id, pid, d.item_id
        m.costo = v if d.cantidad == c else (v * d.cantidad / c).quantize(Decimal("0.01"))
    elif d.tipo == "ingreso":
        if not (d.nota or "").strip():
            raise HTTPException(400, "Escribe el origen del ingreso (saldo inicial, donación, etc.).")
        m.destino_id, m.costo, extra = a.id, d.total or Decimal(0), Extra(nota=d.nota.strip())
    elif d.tipo == "retorno":
        c, v = prestado(s, u.org_id, p.id, persona)
        if d.cantidad > c:
            raise HTTPException(400, f"{persona} solo debe {float(c):g} {p.unidad}.")
        m.destino_id = a.id
        m.costo = v if d.cantidad == c else (v * d.cantidad / c).quantize(Decimal("0.01"))
    elif d.tipo == "conteo":
        if not (d.nota or "").strip():
            raise HTTPException(400, "Escribe el motivo o quién contó.")
        hay, valor = existencias(vigentes(s, u.org_id)).get((a.id, p.id), (Decimal(0), Decimal(0)))
        dif = d.cantidad - hay
        if not dif:
            raise HTTPException(400, "El conteo coincide con el sistema. No hay nada que ajustar.")
        m.cantidad = abs(dif)
        m.costo = valor if not d.cantidad else (valor * abs(dif) / hay).quantize(Decimal("0.01")) if hay else Decimal(0)
        if dif > 0:
            m.destino_id = a.id
        else:
            m.origen_id = a.id
        extra = Extra(nota=f"Contado {float(d.cantidad):g}, había {float(hay):g}. {d.nota.strip()}"[:250])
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
    if d.nota and not extra and d.tipo not in ("compra", "credito"):
        extra = Extra(nota=d.nota.strip())
    s.add(m); s.flush()
    s.add(Vale(stock_id=m.id, persona=persona, documento=d.documento.strip()))
    if extra:
        extra.stock_id = m.id; s.add(extra)
    s.flush()
    return m

@rutas.post("/almacen/movimientos/{mid}/anular")
def anular(mid: int, u=Depends(gerente), s=Depends(bd)):
    deshacer(mid, u, s); s.commit()
    return {"ok": True}

def deshacer(mid, u, s):
    bloquear(s, u)
    m = s.get(Stock, mid)
    if not m or m.org_id != u.org_id or m.anulado:
        raise HTTPException(404, "No encontrado.")
    if m.tipo == "compra":
        raise HTTPException(409, "Una compra se anula desde Dinero.")
    revisar_anulacion(s, u.org_id, m)
    if m.tipo == "prestamo" and prestado(s, u.org_id, m.producto_id, s.get(Vale, m.id).persona)[0] < m.cantidad:
        raise HTTPException(409, "Ya hay devoluciones de este préstamo. Anúlalas primero.")
    if m.tipo == "consumo" and usado(s, u.org_id, m.producto_id, m.proyecto_id, m.item_id)[0] < m.cantidad:
        raise HTTPException(409, "Parte de ese material ya se devolvió. Anula primero la devolución.")
    if m.tipo == "credito":
        x = s.get(Extra, m.id)
        if s.scalar(select(Movimiento).where(Movimiento.deuda_id == x.deuda_id, Movimiento.estado.in_(["aprobado", "pendiente"])).limit(1)):
            raise HTTPException(409, "Esa deuda ya tiene pagos. Anúlalos primero en Dinero.")
        s.get(Deuda, x.deuda_id).total = 0
    m.anulado = True; s.flush()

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
    consumos = [m for m in vigentes(s, u.org_id) if m.tipo in ("consumo", "devolucion") and m.proyecto_id == pid]
    neto = lambda m: m.costo if m.tipo == "consumo" else -m.costo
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
                      "ejecutado": float(hecho), "material": float(sum((neto(m) for m in consumos if m.item_id == i.id), Decimal(0)))})
    gastado = costo_personal(s, pid) + directos + sum((neto(m) for m in consumos), Decimal(0))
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
