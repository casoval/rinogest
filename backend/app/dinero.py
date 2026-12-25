from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Organizacion, Usuario, ahora
from .main import actual, bd, gerente, propio

class Cuenta(Base):
    __tablename__ = "cuenta"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(100))
    inicial: Mapped[Decimal] = col(Numeric(18, 2))

class Deuda(Base):
    __tablename__ = "deuda"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    acreedor: Mapped[str] = col(String(150))
    total: Mapped[Decimal] = col(Numeric(18, 2))
    vence: Mapped[date]

class Movimiento(Base):
    __tablename__ = "movimiento_dinero"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    tipo: Mapped[str] = col(String(20))
    monto: Mapped[Decimal] = col(Numeric(18, 2))
    concepto: Mapped[str] = col(String(250))
    estado: Mapped[str] = col(String(20), default="aprobado")
    cuenta_id: Mapped[int | None] = col(ForeignKey("cuenta.id"))
    persona_id: Mapped[int | None] = col(ForeignKey("usuario.id"))  # dueño del fondo
    proyecto_id: Mapped[int | None] = col(ForeignKey("proyecto.id"))
    deuda_id: Mapped[int | None] = col(ForeignKey("deuda.id"))
    creado_por: Mapped[int] = col(ForeignKey("usuario.id"))
    resuelto_por: Mapped[int | None] = col(ForeignKey("usuario.id"))
    creado_en: Mapped[datetime] = col(default=ahora)

rutas = APIRouter(prefix="/api/dinero")
JEFES = ("gerente", "administrador")
Monto = Field(gt=0, max_digits=14, decimal_places=2)

class NuevaCuenta(BaseModel):
    nombre: str = Field(min_length=2)
    inicial: Decimal = Field(ge=0, max_digits=14, decimal_places=2)

class NuevaDeuda(BaseModel):
    acreedor: str = Field(min_length=2)
    total: Decimal = Monto
    vence: date

class Nuevo(BaseModel):
    tipo: Literal["entrega", "devolucion", "gasto", "pago_deuda"]
    monto: Decimal = Monto
    concepto: str = Field(min_length=2)
    cuenta_id: int | None = None
    persona_id: int | None = None
    proyecto_id: int | None = None
    deuda_id: int | None = None

ENTRADAS = ("devolucion", "cobro", "anticipo")

def todos(s, org):
    return s.scalars(select(Movimiento).where(Movimiento.org_id == org).order_by(Movimiento.id.desc())).all()

def saldo_cuenta(c, movs):
    total = c.inicial
    for m in movs:
        if m.estado != "aprobado" or m.cuenta_id != c.id:
            continue
        total += m.monto if m.tipo in ENTRADAS else -m.monto
    return total

def saldo_fondo(persona, movs):
    return sum((m.monto if m.tipo == "entrega" else -m.monto
                for m in movs if m.persona_id == persona and m.estado == "aprobado"), Decimal(0))

def mio(s, modelo, ident, org):
    x = s.get(modelo, ident) if ident else None
    if not x or x.org_id != org:
        raise HTTPException(400, f"Elige: {modelo.__tablename__}.")
    return x

def pagado(deuda, movs):
    return sum((m.monto for m in movs if m.deuda_id == deuda.id and m.estado == "aprobado"), Decimal(0))

def bloquear(s, u):
    s.get(Organizacion, u.org_id, with_for_update=True)

def revisar_saldo(s, m):
    """Se llama antes de dejar un movimiento como aprobado."""
    movs = todos(s, m.org_id)
    movs = [x for x in movs if x.id != m.id]
    if m.cuenta_id and m.tipo != "devolucion" and m.monto > saldo_cuenta(s.get(Cuenta, m.cuenta_id), movs):
        raise HTTPException(400, "La cuenta no tiene saldo suficiente.")
    if m.tipo == "devolucion" and m.monto > saldo_fondo(m.persona_id, movs):
        raise HTTPException(400, "Devuelve más de lo que tiene en su fondo.")
    if m.deuda_id and pagado(s.get(Deuda, m.deuda_id), movs) + m.monto > s.get(Deuda, m.deuda_id).total:
        raise HTTPException(400, "El pago supera la deuda.")

def revisar_retiro(s, m):
    """No deja anular una entrada que ya se gastó: algo quedaría en negativo."""
    resto = [x for x in todos(s, m.org_id) if x.id != m.id]
    if m.tipo in ENTRADAS and m.cuenta_id and saldo_cuenta(s.get(Cuenta, m.cuenta_id), resto) < 0:
        raise HTTPException(409, "Ese dinero ya se gastó: la cuenta quedaría en negativo. Anula primero las salidas posteriores.")
    if m.tipo == "entrega" and saldo_fondo(m.persona_id, resto) < 0:
        raise HTTPException(409, "La persona ya gastó esa entrega. Anula primero sus gastos o devoluciones.")
    if m.tipo == "anticipo":
        from .planillas import Planilla, cobrado
        amortizado = sum((p.amortizacion for p in s.scalars(select(Planilla).where(
            Planilla.proyecto_id == m.proyecto_id, Planilla.anulada.is_(False)))), Decimal(0))
        if cobrado(s, m.proyecto_id, "anticipo") - m.monto < amortizado:
            raise HTTPException(409, "Ese anticipo ya se descontó en planillas. Anula primero la última planilla.")

@rutas.get("")
def resumen(u=Depends(actual), s=Depends(bd)):
    movs, jefe = todos(s, u.org_id), u.rol in JEFES
    nombres = {x.id: x.nombre for x in s.scalars(select(Usuario).where(Usuario.org_id == u.org_id))}
    visibles = [m for m in movs if jefe or u.id in (m.persona_id, m.creado_por)]
    return {
        "cuentas": [{"id": c.id, "nombre": c.nombre, "saldo": float(saldo_cuenta(c, movs))}
                    for c in s.scalars(select(Cuenta).where(Cuenta.org_id == u.org_id))] if jefe else [],
        "fondos": [{"id": i, "nombre": n, "saldo": float(saldo_fondo(i, movs))} for i, n in nombres.items() if jefe or i == u.id],
        "deudas": [{"id": d.id, "acreedor": d.acreedor, "vence": d.vence, "saldo": float(d.total - pagado(d, movs))}
                   for d in s.scalars(select(Deuda).where(Deuda.org_id == u.org_id))] if jefe else [],
        "movimientos": [{"fecha": m.creado_en.date(), "proyecto_id": m.proyecto_id, "id": m.id, "tipo": m.tipo, "monto": float(m.monto), "concepto": m.concepto, "estado": m.estado,
                         "persona": nombres.get(m.persona_id), "autor": nombres.get(m.creado_por)} for m in visibles],
    }

def solo_jefe(u):
    if u.rol not in JEFES:
        raise HTTPException(403, "Tu rol no puede hacer esto.")

@rutas.post("/cuentas")
def cuenta(d: NuevaCuenta, u=Depends(actual), s=Depends(bd)):
    solo_jefe(u); s.add(Cuenta(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.post("/deudas")
def deuda(d: NuevaDeuda, u=Depends(actual), s=Depends(bd)):
    solo_jefe(u); s.add(Deuda(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.post("/movimientos")
def registrar(d: Nuevo, u=Depends(actual), s=Depends(bd)):
    bloquear(s, u)
    jefe = u.rol in JEFES
    if u.rol == "contratista" or (d.tipo != "gasto" and not jefe):
        raise HTTPException(403, "Tu rol no puede hacer esto.")
    m = Movimiento(org_id=u.org_id, creado_por=u.id, tipo=d.tipo, monto=d.monto, concepto=d.concepto)
    if d.proyecto_id:
        m.proyecto_id = propio(s, u, d.proyecto_id).id
    if d.tipo in ("entrega", "devolucion"):
        m.persona_id = mio(s, Usuario, d.persona_id, u.org_id).id
        m.cuenta_id = mio(s, Cuenta, d.cuenta_id, u.org_id).id
    elif d.tipo == "pago_deuda":
        m.deuda_id = mio(s, Deuda, d.deuda_id, u.org_id).id
        m.cuenta_id = mio(s, Cuenta, d.cuenta_id, u.org_id).id
    elif d.cuenta_id:  # gasto pagado desde una cuenta
        solo_jefe(u)
        m.cuenta_id = mio(s, Cuenta, d.cuenta_id, u.org_id).id
    else:  # gasto contra el fondo propio
        m.persona_id = u.id
    plan = s.get(Organizacion, u.org_id).plan
    m.estado = "pendiente" if d.tipo == "gasto" and plan != "gratuito" and u.rol != "gerente" else "aprobado"
    if m.estado == "aprobado":
        revisar_saldo(s, m)
    s.add(m); s.commit()
    return {"estado": m.estado, "id": m.id}

@rutas.post("/movimientos/{mid}/{accion}")
def resolver(mid: int, accion: Literal["aprobar", "rechazar", "anular"], u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u)
    m = s.get(Movimiento, mid)
    if not m or m.org_id != u.org_id:
        raise HTTPException(404, "No encontrado.")
    if m.estado != ("aprobado" if accion == "anular" else "pendiente"):
        raise HTTPException(409, "Ese movimiento ya no admite esta acción.")
    if accion == "aprobar":
        revisar_saldo(s, m)
    if accion == "anular":
        revisar_retiro(s, m)
    if accion != "aprobar":
        from .almacen import Stock, revisar_anulacion
        from .pedidos import Recepcion
        for x in s.scalars(select(Stock).where(Stock.dinero_id == m.id, Stock.anulado.is_(False))):
            if s.scalar(select(Recepcion).where(Recepcion.stock_id == x.id).limit(1)):
                raise HTTPException(409, "Ese material ya se recibió. Primero anula la recepción en Pedidos.")
            revisar_anulacion(s, u.org_id, x)
    if accion == "anular" and m.tipo == "adelanto":
        from .personal import Adelanto, Trabajador, pendientes
        x = s.scalar(select(Adelanto).where(Adelanto.dinero_id == m.id))
        if x and pendientes(s, s.get(Trabajador, x.trabajador_id))[1] < m.monto:
            raise HTTPException(409, "Ese adelanto ya se descontó en un pago. Anula primero el pago.")
    m.estado = {"aprobar": "aprobado", "rechazar": "rechazado", "anular": "anulado"}[accion]
    m.resuelto_por = u.id
    s.commit()
    return {"ok": True}
