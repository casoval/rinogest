"""Flujo de compras: pedido → aprobaciones → entrega de dinero → compra → recepción.

Cada pedido guarda una copia del flujo vigente al crearse: cambiar la configuración no altera los que ya están en curso.
El estado no se guarda: sale de las aprobaciones, las compras válidas y las recepciones.
"""
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Organizacion, Usuario, UsuarioBaja, ahora
from .main import actual, bd, gerente, propio, visibles, JEFES
from .dinero import Cuenta, Movimiento, bloquear, mio, revisar_saldo, saldo_fondo, todos
from .almacen import Almacen, Producto, Stock, revisar_anulacion
from .finanzas import Detalle, Proveedor

class Flujo(Base):
    __tablename__ = "flujo_compra"
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), primary_key=True)
    datos: Mapped[str] = col(Text)

class Pedido(Base):
    __tablename__ = "pedido"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    proyecto_id: Mapped[int] = col(ForeignKey("proyecto.id"))
    solicitante_id: Mapped[int] = col(ForeignKey("usuario.id"))
    nota: Mapped[str] = col(String(250))
    para: Mapped[date | None]
    urgente: Mapped[bool] = col(default=False)
    flujo: Mapped[str] = col(Text)
    aprobados: Mapped[int] = col(default=0)
    observado: Mapped[bool] = col(default=False)
    cierre: Mapped[str] = col(String(20), default="")  # rechazado | anulado | cerrado
    entrega_id: Mapped[int | None] = col(ForeignKey("movimiento_dinero.id"))
    sin_entrega: Mapped[bool] = col(default=False)
    creado_en: Mapped[datetime] = col(default=ahora)

class PedidoLinea(Base):
    __tablename__ = "pedido_linea"
    id: Mapped[int] = col(primary_key=True)
    pedido_id: Mapped[int] = col(ForeignKey("pedido.id"), index=True)
    producto_id: Mapped[int] = col(ForeignKey("producto.id"))
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))
    precio: Mapped[Decimal] = col(Numeric(18, 4), default=0)  # estimado

class Compra(Base):
    __tablename__ = "pedido_compra"
    id: Mapped[int] = col(primary_key=True)
    linea_id: Mapped[int] = col(ForeignKey("pedido_linea.id"), index=True)
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))
    total: Mapped[Decimal] = col(Numeric(18, 2))
    dinero_id: Mapped[int] = col(ForeignKey("movimiento_dinero.id"))

class Recepcion(Base):
    __tablename__ = "pedido_recepcion"
    id: Mapped[int] = col(primary_key=True)
    compra_id: Mapped[int] = col(ForeignKey("pedido_compra.id"), index=True)
    stock_id: Mapped[int] = col(ForeignKey("movimiento_stock.id"))

class Evento(Base):
    __tablename__ = "pedido_evento"
    id: Mapped[int] = col(primary_key=True)
    pedido_id: Mapped[int] = col(ForeignKey("pedido.id"), index=True)
    usuario_id: Mapped[int] = col(ForeignKey("usuario.id"))
    texto: Mapped[str] = col(String(500))
    fecha: Mapped[datetime] = col(default=ahora)

rutas = APIRouter(prefix="/api/pedidos")
CERO = Decimal(0)
NIVELES = {"gratuito": 0, "profesional": 1, "empresa": 3, "corporativo": 3}
TOLERANCIA = Decimal("1.10")  # cuánto puede pasar la compra sobre lo aprobado sin el gerente

class Aprobacion(BaseModel):
    rol: Literal["gerente", "administrador", "residente"]
    desde: Decimal = Field(CERO, ge=0, max_digits=14, decimal_places=2)

class Config(BaseModel):
    aprobaciones: list[Aprobacion] = Field(max_length=3)
    entrega: bool
    comprador: Literal["comprador", "administrador", "residente", "almacenero"]
    receptor: Literal["almacenero", "residente", "administrador", "comprador"]
    exigir: bool = False  # las compras directas desde Almacén quedan solo para el gerente

def config(s, org_id) -> Config:
    plan = s.get(Organizacion, org_id).plan
    guardado = s.get(Flujo, org_id)
    if guardado:
        c = Config.model_validate_json(guardado.datos)
    else:
        con = NIVELES[plan] > 0
        c = Config(aprobaciones=[Aprobacion(rol="gerente")] if con else [], entrega=con, comprador="comprador", receptor="almacenero")
    c.aprobaciones = c.aprobaciones[:NIVELES[plan]]
    return c

def exigido(s, u):
    return u.rol != "gerente" and config(s, u.org_id).exigir

def permitido(u):
    if u.rol == "contratista":
        raise HTTPException(403, "Tu rol no usa pedidos.")

def valido(s, mid, estados=("aprobado", "pendiente")):
    return bool(mid) and s.get(Movimiento, mid).estado in estados

def lineas_de(s, p):
    """Cada línea con lo comprado (gasto no rechazado ni anulado) y lo recibido."""
    r = []
    for l in s.scalars(select(PedidoLinea).where(PedidoLinea.pedido_id == p.id).order_by(PedidoLinea.id)):
        compras = []
        for c in s.scalars(select(Compra).where(Compra.linea_id == l.id).order_by(Compra.id)):
            if not valido(s, c.dinero_id):
                continue
            entradas = [s.get(Stock, x.stock_id) for x in s.scalars(select(Recepcion).where(Recepcion.compra_id == c.id))]
            entradas = [e for e in entradas if not e.anulado]
            compras.append((c, sum((e.cantidad for e in entradas), CERO), sum((e.costo for e in entradas), CERO)))
        r.append({"l": l, "compras": compras, "comprado": sum((c.cantidad for c, _, _ in compras), CERO),
                  "recibido": sum((x for _, x, _ in compras), CERO), "gastado": sum((c.total for c, _, _ in compras), CERO)})
    return r

def estimado(lineas):
    return sum((x["l"].cantidad * x["l"].precio for x in lineas), CERO)

def pasos(p, lineas):
    c = Config.model_validate_json(p.flujo)
    return c, [a for a in c.aprobaciones if estimado(lineas) >= a.desde]

def estado(s, p, lineas):
    if p.cierre:
        return p.cierre
    if p.observado:
        return "observado"
    c, aprob = pasos(p, lineas)
    falta = p.aprobados < len(aprob)
    if not p.urgente:
        if falta:
            return "aprobacion"
        empezado = any(x["comprado"] for x in lineas)
        if c.entrega and not p.sin_entrega and not empezado and not valido(s, p.entrega_id, ("aprobado",)):
            return "dinero"
    if any(x["comprado"] < x["l"].cantidad for x in lineas):
        return "compra"
    if any(x["recibido"] < x["comprado"] for x in lineas):
        return "recepcion"
    return "regularizar" if p.urgente and falta else "completado"

def acciones(s, u, p, lineas):
    """Lo que esta persona puede hacer ahora con el pedido. El gerente puede hacer cualquier paso."""
    e, (c, aprob) = estado(s, p, lineas), pasos(p, lineas)
    jefe, ger, r = u.rol in JEFES, u.rol == "gerente", []
    mio_ = p.solicitante_id == u.id
    if ger and any(x["recibido"] for x in lineas):
        r.append("anular_recepcion")
    if e in ("rechazado", "anulado", "cerrado", "completado"):
        return r
    # quien pide no aprueba su propio pedido, salvo el gerente (queda en el historial)
    if p.aprobados < len(aprob) and not p.observado and (ger or (u.rol == aprob[p.aprobados].rol and not mio_)):
        r += ["aprobar", "observar", "rechazar"]
    if e == "dinero" and jefe:
        r += ["entregar", "sin_entrega"]
    puede_comprar = ger or u.rol == c.comprador
    if (e == "compra" or (e == "recepcion" and any(x["comprado"] < x["l"].cantidad for x in lineas))) and puede_comprar:
        r.append("comprar")
    if any(x["recibido"] < x["comprado"] for x in lineas) and (ger or u.rol == c.receptor):
        r.append("recibir")
    sin_compras = not any(x["comprado"] for x in lineas)
    if e == "observado" and (mio_ or ger):
        r.append("reenviar")
    if sin_compras and (ger or mio_):
        r.append("anular")
    elif not sin_compras and ger:
        r.append("cerrar")
    return r

def vista(s, u, p, nombres, obras):
    lineas = lineas_de(s, p)
    c, aprob = pasos(p, lineas)
    precios = u.rol != "almacenero"
    productos = {x["l"].producto_id: s.get(Producto, x["l"].producto_id) for x in lineas}
    e = estado(s, p, lineas)
    hacer = acciones(s, u, p, lineas)
    aviso = ""
    if precios and p.cierre and valido(s, p.entrega_id, ("aprobado",)):
        m = s.get(Movimiento, p.entrega_id)
        resto = min(m.monto - sum((x["gastado"] for x in lineas), CERO), saldo_fondo(m.persona_id, todos(s, p.org_id)))
        if resto > 0:
            aviso = f"Por devolver: Bs {resto:.2f}, en el fondo de {nombres.get(m.persona_id)}."
    return {
        "aviso": aviso, "id": p.id, "obra": obras.get(p.proyecto_id, ""), "proyecto_id": p.proyecto_id, "nota": p.nota, "para": p.para, "urgente": p.urgente,
        "solicitante": nombres.get(p.solicitante_id), "fecha": p.creado_en.date(), "estado": e, "acciones": hacer,
        "me_toca": any(a in hacer for a in ("aprobar", "entregar", "comprar", "recibir", "reenviar")),
        "paso": f"Aprueba: {aprob[p.aprobados].rol}" if p.aprobados < len(aprob) and e in ("aprobacion", "regularizar") else
                {"dinero": "Entrega: administrador", "compra": f"Compra: {c.comprador}", "recepcion": f"Recibe: {c.receptor}"}.get(e, ""),
        "estimado": float(estimado(lineas)) if precios else None,
        "gastado": float(sum((x["gastado"] for x in lineas), CERO)) if precios else None,
        "lineas": [{"id": x["l"].id, "producto_id": x["l"].producto_id, "producto": productos[x["l"].producto_id].nombre,
                    "unidad": productos[x["l"].producto_id].unidad, "cantidad": float(x["l"].cantidad),
                    "precio": float(x["l"].precio) if precios else None, "comprado": float(x["comprado"]), "recibido": float(x["recibido"])} for x in lineas],
        "historial": [{"fecha": h.fecha.strftime("%d/%m/%Y %H:%M"), "quien": nombres.get(h.usuario_id), "texto": h.texto if precios else h.texto.split(" por Bs ")[0]}
                      for h in s.scalars(select(Evento).where(Evento.pedido_id == p.id).order_by(Evento.id))],
    }

def anotar(s, p, u, texto):
    s.add(Evento(pedido_id=p.id, usuario_id=u.id, texto=texto[:500]))

@rutas.get("")
def resumen(u=Depends(actual), s=Depends(bd)):
    permitido(u)
    obras = {o.id: o.nombre for o in visibles(s, u)}
    nombres = {x.id: x.nombre for x in s.scalars(select(Usuario).where(Usuario.org_id == u.org_id))}
    q = select(Pedido).where(Pedido.org_id == u.org_id, Pedido.proyecto_id.in_(obras)).order_by(Pedido.id.desc())
    de = lambda m: s.scalars(select(m).where(m.org_id == u.org_id).order_by(m.nombre)).all()
    bajas = set(s.scalars(select(UsuarioBaja.usuario_id)))
    plan = s.get(Organizacion, u.org_id).plan
    return {
        "pedidos": [vista(s, u, p, nombres, obras) for p in s.scalars(q)],
        "config": config(s, u.org_id).model_dump(mode="json"), "niveles": NIVELES[plan],
        "obras": [{"id": i, "nombre": n} for i, n in obras.items()],
        "productos": [{"id": x.id, "nombre": x.nombre, "unidad": x.unidad} for x in de(Producto)],
        "almacenes": [{"id": x.id, "nombre": x.nombre} for x in de(Almacen)],
        "proveedores": [{"id": x.id, "nombre": x.nombre} for x in de(Proveedor)],
        "cuentas": [{"id": x.id, "nombre": x.nombre} for x in de(Cuenta)] if u.rol in JEFES else [],
        "personas": [{"id": i, "nombre": n} for i, n in nombres.items() if i not in bajas] if u.rol in JEFES else [],
    }

@rutas.put("/flujo")
def guardar_flujo(d: Config, u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u)
    plan = s.get(Organizacion, u.org_id).plan
    if len(d.aprobaciones) > NIVELES[plan]:
        raise HTTPException(403, f"Tu plan permite {NIVELES[plan]} nivel(es) de aprobación.")
    if plan == "profesional" and any(a.desde for a in d.aprobaciones):
        raise HTTPException(403, "Aprobar según el monto es del plan Empresa.")
    s.merge(Flujo(org_id=u.org_id, datos=d.model_dump_json())); s.commit()
    return {"ok": True}

class Linea(BaseModel):
    producto_id: int | None = None
    nombre: str = Field("", max_length=150)
    unidad: str = Field("", max_length=20)
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    precio: Decimal = Field(CERO, ge=0, max_digits=14, decimal_places=4)

class Nuevo(BaseModel):
    proyecto_id: int
    nota: str = Field(min_length=2, max_length=250)
    para: date | None = None
    urgente: bool = False
    lineas: list[Linea] = Field(min_length=1, max_length=50)

def poner_lineas(s, u, p, datos, flujo):
    if any(a.desde for a in flujo.aprobaciones) and any(not l.precio for l in datos):
        raise HTTPException(400, "Indica el precio estimado: de él depende quién aprueba.")
    for l in datos:
        if l.producto_id:
            prod = mio(s, Producto, l.producto_id, u.org_id)
        else:
            nombre, unidad = l.nombre.strip(), l.unidad.strip()
            if len(nombre) < 2 or not unidad:
                raise HTTPException(400, "Elige un producto o escribe su nombre y unidad.")
            prod = next((x for x in s.scalars(select(Producto).where(Producto.org_id == u.org_id)) if x.nombre.lower() == nombre.lower()), None)
            if not prod:
                prod = Producto(org_id=u.org_id, nombre=nombre, unidad=unidad); s.add(prod); s.flush()
        s.add(PedidoLinea(pedido_id=p.id, producto_id=prod.id, cantidad=l.cantidad, precio=l.precio))
    s.flush()

@rutas.post("")
def crear(d: Nuevo, u=Depends(actual), s=Depends(bd)):
    permitido(u); bloquear(s, u); propio(s, u, d.proyecto_id)
    flujo = config(s, u.org_id)
    p = Pedido(org_id=u.org_id, proyecto_id=d.proyecto_id, solicitante_id=u.id, nota=d.nota, para=d.para, urgente=d.urgente, flujo=flujo.model_dump_json())
    s.add(p); s.flush()
    poner_lineas(s, u, p, d.lineas, flujo)
    anotar(s, p, u, ("Pedido URGENTE, se regulariza después: " if d.urgente else "Pidió: ") + d.nota)
    s.commit()
    return {"id": p.id}

def mi_pedido(s, u, pid, accion):
    permitido(u); bloquear(s, u)
    p = s.get(Pedido, pid)
    if not p or p.org_id != u.org_id:
        raise HTTPException(404, "Pedido no encontrado.")
    propio(s, u, p.proyecto_id)
    lineas = lineas_de(s, p)
    if accion not in acciones(s, u, p, lineas):
        raise HTTPException(409, "No te corresponde esa acción en este momento.")
    return p, lineas

@rutas.put("/{pid}")
def reenviar(pid: int, d: Nuevo, u=Depends(actual), s=Depends(bd)):
    p, lineas = mi_pedido(s, u, pid, "reenviar")
    if any(s.scalar(select(Compra).where(Compra.linea_id == x["l"].id).limit(1)) for x in lineas):
        raise HTTPException(409, "El pedido ya tuvo compras. Anúlalo y crea otro.")
    propio(s, u, d.proyecto_id)
    for x in lineas:
        s.delete(x["l"])
    s.flush()
    p.proyecto_id, p.nota, p.para, p.aprobados, p.observado = d.proyecto_id, d.nota, d.para, 0, False
    poner_lineas(s, u, p, d.lineas, Config.model_validate_json(p.flujo))
    anotar(s, p, u, "Corrigió y reenvió: " + d.nota); s.commit()
    return {"ok": True}

class Decision(BaseModel):
    nota: str = Field("", max_length=250)

@rutas.post("/{pid}/decidir/{accion}")
def decidir(pid: int, accion: Literal["aprobar", "observar", "rechazar", "sin_entrega", "anular", "cerrar", "anular_recepcion"], d: Decision, u=Depends(actual), s=Depends(bd)):
    p, lineas = mi_pedido(s, u, pid, accion)
    if accion in ("observar", "rechazar", "anular", "cerrar", "anular_recepcion") and len(d.nota.strip()) < 3:
        raise HTTPException(400, "Escribe el motivo.")
    if accion == "aprobar":
        p.aprobados += 1
        texto = "Aprobó" + (" su propio pedido" if p.solicitante_id == u.id else "")
    elif accion == "anular_recepcion":
        for x in lineas:
            for c, _, _ in x["compras"]:
                for r in s.scalars(select(Recepcion).where(Recepcion.compra_id == c.id)):
                    st = s.get(Stock, r.stock_id)
                    if not st.anulado:
                        revisar_anulacion(s, u.org_id, st); st.anulado = True
        texto = "Anuló la recepción"
    elif accion == "observar":
        p.observado, texto = True, "Observó"
    elif accion == "sin_entrega":
        p.sin_entrega, texto = True, "Siguió sin entregar dinero"
    else:
        p.cierre, texto = {"rechazar": ("rechazado", "Rechazó"), "anular": ("anulado", "Anuló"), "cerrar": ("cerrado", "Cerró con faltantes")}[accion]
    anotar(s, p, u, texto + (f": {d.nota}" if d.nota else "")); s.commit()
    return {"ok": True}

class Entrega(BaseModel):
    cuenta_id: int
    persona_id: int
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

@rutas.post("/{pid}/entregar")
def entregar(pid: int, d: Entrega, u=Depends(actual), s=Depends(bd)):
    p, _ = mi_pedido(s, u, pid, "entregar")
    cuenta, persona = mio(s, Cuenta, d.cuenta_id, u.org_id), mio(s, Usuario, d.persona_id, u.org_id)
    m = Movimiento(org_id=u.org_id, creado_por=u.id, tipo="entrega", monto=d.monto, cuenta_id=cuenta.id, persona_id=persona.id,
                   concepto=f"Para el pedido {p.id}", estado="aprobado")
    revisar_saldo(s, m); s.add(m); s.flush()
    p.entrega_id = m.id
    anotar(s, p, u, f"Entregó dinero a {persona.nombre} por Bs {d.monto:.2f}"); s.commit()
    return {"ok": True}

class Item(BaseModel):
    linea_id: int
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    total: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

class Comprar(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=50)
    cuenta_id: int | None = None
    proveedor_id: int | None = None
    documento: str = Field("", max_length=60)

@rutas.post("/{pid}/comprar")
def comprar(pid: int, d: Comprar, u=Depends(actual), s=Depends(bd)):
    p, lineas = mi_pedido(s, u, pid, "comprar")
    por_id = {x["l"].id: x for x in lineas}
    if len({i.linea_id for i in d.items}) != len(d.items):
        raise HTTPException(400, "Hay líneas repetidas.")
    for i in d.items:
        x = por_id.get(i.linea_id)
        if not x or x["comprado"] + i.cantidad > x["l"].cantidad:
            raise HTTPException(400, "No puedes comprar más de lo pedido.")
    total = sum((i.total for i in d.items), CERO)
    tope = estimado(lineas)
    c, aprob = pasos(p, lineas)
    real = total + sum((x["gastado"] for x in lineas), CERO)
    if u.rol != "gerente" and not p.urgente and any(real >= a.desde and a not in aprob for a in c.aprobaciones):
        raise HTTPException(409, "El gasto real llega a un monto que exige otra aprobación. La debe registrar el gerente.")
    if u.rol != "gerente" and c.aprobaciones and not p.urgente and tope and real > tope * TOLERANCIA:
        raise HTTPException(409, f"La compra supera en más de 10 % lo aprobado (Bs {tope:.2f}). La debe registrar el gerente.")
    g = Movimiento(org_id=u.org_id, creado_por=u.id, tipo="gasto", monto=total, concepto=f"Compra del pedido {p.id}")
    if d.cuenta_id:
        if u.rol not in JEFES:
            raise HTTPException(403, "Solo gerente o administrador pagan desde una cuenta.")
        g.cuenta_id = mio(s, Cuenta, d.cuenta_id, u.org_id).id
    else:
        g.persona_id = u.id
    plan = s.get(Organizacion, u.org_id).plan
    g.estado = "aprobado" if plan == "gratuito" or u.rol == "gerente" else "pendiente"
    if g.estado == "aprobado":
        revisar_saldo(s, g)
    s.add(g); s.flush()
    if d.proveedor_id:
        mio(s, Proveedor, d.proveedor_id, u.org_id)
    s.add(Detalle(dinero_id=g.id, proveedor_id=d.proveedor_id, documento=d.documento))
    s.add_all(Compra(linea_id=i.linea_id, cantidad=i.cantidad, total=i.total, dinero_id=g.id) for i in d.items)
    anotar(s, p, u, f"Compró {len(d.items)} producto(s) por Bs {total:.2f}"); s.commit()
    return {"ok": True}

class Llegada(BaseModel):
    linea_id: int
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)

class Recibir(BaseModel):
    almacen_id: int
    items: list[Llegada] = Field(min_length=1, max_length=50)
    nota: str = Field("", max_length=250)

@rutas.post("/{pid}/recibir")
def recibir(pid: int, d: Recibir, u=Depends(actual), s=Depends(bd)):
    p, lineas = mi_pedido(s, u, pid, "recibir")
    alm = mio(s, Almacen, d.almacen_id, u.org_id)
    por_id = {x["l"].id: x for x in lineas}
    if len({i.linea_id for i in d.items}) != len(d.items):
        raise HTTPException(400, "Hay líneas repetidas.")
    for i in d.items:
        x = por_id.get(i.linea_id)
        if not x or i.cantidad > x["comprado"] - x["recibido"]:
            raise HTTPException(400, "No puedes recibir más de lo comprado.")
        resta = i.cantidad
        for c, ya, costo in x["compras"]:
            n = min(resta, c.cantidad - ya)
            if n <= 0:
                continue
            valor = c.total - costo if ya + n == c.cantidad else (c.total * n / c.cantidad).quantize(Decimal("0.01"))
            st = Stock(org_id=u.org_id, creado_por=u.id, tipo="compra", producto_id=x["l"].producto_id, destino_id=alm.id,
                       cantidad=n, costo=valor, dinero_id=c.dinero_id)
            s.add(st); s.flush()
            s.add(Recepcion(compra_id=c.id, stock_id=st.id))
            resta -= n
    anotar(s, p, u, f"Recibió en {alm.nombre}" + (f": {d.nota}" if d.nota else "")); s.commit()
    return {"ok": True}
