from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Proyecto, hoy
from .main import actual, bd, propio, visibles
from .dinero import Cuenta, Movimiento, bloquear, mio, revisar_saldo

class Trabajador(Base):
    __tablename__ = "trabajador"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(150))
    cargo: Mapped[str] = col(String(80))
    jornal: Mapped[Decimal] = col(Numeric(18, 2))

class Asistencia(Base):
    __tablename__ = "asistencia"
    id: Mapped[int] = col(primary_key=True)
    trabajador_id: Mapped[int] = col(ForeignKey("trabajador.id"), index=True)
    proyecto_id: Mapped[int | None] = col(ForeignKey("proyecto.id"))
    fecha: Mapped[date]
    dias: Mapped[Decimal] = col(Numeric(4, 2))
    monto: Mapped[Decimal] = col(Numeric(18, 2))
    pago_id: Mapped[int | None] = col(ForeignKey("pago_personal.id"))

class Adelanto(Base):
    __tablename__ = "adelanto"
    id: Mapped[int] = col(primary_key=True)
    trabajador_id: Mapped[int] = col(ForeignKey("trabajador.id"), index=True)
    dinero_id: Mapped[int] = col(ForeignKey("movimiento_dinero.id"))

class Pago(Base):
    __tablename__ = "pago_personal"
    id: Mapped[int] = col(primary_key=True)
    trabajador_id: Mapped[int] = col(ForeignKey("trabajador.id"), index=True)
    ganado: Mapped[Decimal] = col(Numeric(18, 2))
    adelanto: Mapped[Decimal] = col(Numeric(18, 2))
    descuento: Mapped[Decimal] = col(Numeric(18, 2))
    patronal: Mapped[Decimal] = col(Numeric(18, 2))
    dinero_id: Mapped[int | None] = col(ForeignKey("movimiento_dinero.id"))

class Subcontrato(Base):
    __tablename__ = "subcontrato"
    id: Mapped[int] = col(primary_key=True)
    proyecto_id: Mapped[int] = col(ForeignKey("proyecto.id"), index=True)
    contratista: Mapped[str] = col(String(150))
    alcance: Mapped[str] = col(String(250))
    monto: Mapped[Decimal] = col(Numeric(18, 2))
    retencion_pct: Mapped[Decimal] = col(Numeric(5, 2))

class SubMov(Base):
    """Avance certificado (monto) o pago (dinero_id) de un subcontrato."""
    __tablename__ = "subcontrato_mov"
    id: Mapped[int] = col(primary_key=True)
    subcontrato_id: Mapped[int] = col(ForeignKey("subcontrato.id"), index=True)
    avance: Mapped[Decimal] = col(Numeric(18, 2), default=0)
    dinero_id: Mapped[int | None] = col(ForeignKey("movimiento_dinero.id"))

rutas = APIRouter(prefix="/api/personal")
CERO = Decimal(0)
JEFES = ("gerente", "administrador")

def permitir(u, *roles):
    if u.rol not in (*JEFES, *roles):
        raise HTTPException(403, "Tu rol no puede hacer esto.")

def c2(x):
    return Decimal(x).quantize(Decimal("0.01"))

def vale(s, dinero_id):
    return dinero_id is None or s.get(Movimiento, dinero_id).estado == "aprobado"

def pendientes(s, t):
    pagos = [p for p in s.scalars(select(Pago).where(Pago.trabajador_id == t.id)) if vale(s, p.dinero_id)]
    validos = {p.id for p in pagos}
    dias = [a for a in s.scalars(select(Asistencia).where(Asistencia.trabajador_id == t.id)) if a.pago_id not in validos]
    dado = sum((s.get(Movimiento, a.dinero_id).monto for a in s.scalars(select(Adelanto).where(Adelanto.trabajador_id == t.id))
                if vale(s, a.dinero_id)), CERO)
    return dias, dado - sum((p.adelanto for p in pagos), CERO), pagos

def sub_saldos(s, x):
    movs = s.scalars(select(SubMov).where(SubMov.subcontrato_id == x.id)).all()
    avance = sum((m.avance for m in movs), CERO)
    pagado = sum((s.get(Movimiento, m.dinero_id).monto for m in movs if m.dinero_id and vale(s, m.dinero_id)), CERO)
    return avance, pagado

def costo_personal(s, pid):
    """Costo de la obra: jornales trabajados y avance certificado de subcontratos."""
    jornales = sum((a.monto for a in s.scalars(select(Asistencia).where(Asistencia.proyecto_id == pid))), CERO)
    subs = sum((sub_saldos(s, x)[0] for x in s.scalars(select(Subcontrato).where(Subcontrato.proyecto_id == pid))), CERO)
    return jornales + subs

@rutas.get("")
def resumen(u=Depends(actual), s=Depends(bd)):
    permitir(u, "residente")
    jefe = u.rol in JEFES
    gente, aportes = [], CERO
    for t in s.scalars(select(Trabajador).where(Trabajador.org_id == u.org_id)):
        dias, adelanto, pagos = pendientes(s, t)
        aportes += sum((p.descuento + p.patronal for p in pagos), CERO)
        gente.append({"id": t.id, "nombre": t.nombre, "cargo": t.cargo, "jornal": float(t.jornal),
                      "asistencias": [{"id": a.id, "fecha": a.fecha, "dias": float(a.dias), "proyecto_id": a.proyecto_id} for a in sorted(dias, key=lambda a: a.fecha, reverse=True)], "dias": float(sum((a.dias for a in dias), CERO)),
                      "ganado": float(sum((a.monto for a in dias), CERO)), "adelanto": float(adelanto)})
    subs = []
    q = select(Subcontrato).where(Subcontrato.proyecto_id.in_([o.id for o in visibles(s, u)]))
    for x in s.scalars(q):
        avance, pagado = sub_saldos(s, x)
        subs.append({"id": x.id, "nombre": f"{x.contratista}: {x.alcance}", "monto": float(x.monto), "avance": float(avance),
                     "pagado": float(pagado), "retenido": float(c2(avance * x.retencion_pct / 100)),
                     "saldo": float(c2(avance * (100 - x.retencion_pct) / 100) - pagado)})
    return {"gente": gente, "subcontratos": subs, "aportes": float(aportes) if jefe else None}

class NuevoTrabajador(BaseModel):
    nombre: str = Field(min_length=2)
    cargo: str = Field(min_length=2)
    jornal: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

@rutas.post("/trabajadores")
def trabajador(d: NuevoTrabajador, u=Depends(actual), s=Depends(bd)):
    permitir(u); s.add(Trabajador(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

class NuevaAsistencia(BaseModel):
    trabajador_id: int
    proyecto_id: int | None = None
    fecha: date
    dias: Decimal = Field(gt=0, le=1, decimal_places=2)

@rutas.post("/asistencia")
def asistencia(d: NuevaAsistencia, u=Depends(actual), s=Depends(bd)):
    permitir(u, "residente"); bloquear(s, u)
    t = mio(s, Trabajador, d.trabajador_id, u.org_id)
    if d.proyecto_id:
        propio(s, u, d.proyecto_id)
    if d.fecha > hoy():
        raise HTTPException(400, "No se registra asistencia de fechas futuras.")
    ya = sum((a.dias for a in s.scalars(select(Asistencia).where(Asistencia.trabajador_id == t.id, Asistencia.fecha == d.fecha))), CERO)
    if ya + d.dias > 1:
        raise HTTPException(400, "Ese trabajador ya tiene el día registrado.")
    s.add(Asistencia(monto=c2(t.jornal * d.dias), **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.delete("/asistencia/{aid}")
def quitar_asistencia(aid: int, u=Depends(actual), s=Depends(bd)):
    permitir(u, "residente"); bloquear(s, u)
    a = s.get(Asistencia, aid)
    t = a and s.get(Trabajador, a.trabajador_id)
    if not t or t.org_id != u.org_id:
        raise HTTPException(404, "No encontrado.")
    if a.proyecto_id:
        propio(s, u, a.proyecto_id)
    if a not in pendientes(s, t)[0]:
        raise HTTPException(409, "Ese día ya está pagado. Anula primero el pago.")
    a.pago_id = None
    s.delete(a); s.commit()
    return {"ok": True}

@rutas.put("/trabajadores/{tid}")
def editar_trabajador(tid: int, d: NuevoTrabajador, u=Depends(actual), s=Depends(bd)):
    permitir(u)
    t = mio(s, Trabajador, tid, u.org_id)
    t.nombre, t.cargo, t.jornal = d.nombre, d.cargo, d.jornal  # vale para los días que se registren desde ahora
    s.commit()
    return {"ok": True}

def salida(s, u, tipo, monto, cuenta_id, concepto):
    mio(s, Cuenta, cuenta_id, u.org_id)
    m = Movimiento(org_id=u.org_id, creado_por=u.id, tipo=tipo, monto=monto, cuenta_id=cuenta_id, concepto=concepto[:250], estado="aprobado")
    revisar_saldo(s, m); s.add(m); s.flush()
    return m.id

class NuevoAdelanto(BaseModel):
    trabajador_id: int
    cuenta_id: int
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

@rutas.post("/adelantos")
def adelanto(d: NuevoAdelanto, u=Depends(actual), s=Depends(bd)):
    permitir(u); bloquear(s, u)
    t = mio(s, Trabajador, d.trabajador_id, u.org_id)
    s.add(Adelanto(trabajador_id=t.id, dinero_id=salida(s, u, "adelanto", d.monto, d.cuenta_id, f"Adelanto: {t.nombre}"))); s.commit()
    return {"ok": True}

class NuevoPago(BaseModel):
    trabajador_id: int
    cuenta_id: int
    hasta: date
    descuento_pct: Decimal = Field(0, ge=0, le=100)
    patronal_pct: Decimal = Field(0, ge=0, le=100)

@rutas.post("/pagos")
def pagar(d: NuevoPago, u=Depends(actual), s=Depends(bd)):
    permitir(u); bloquear(s, u)
    t = mio(s, Trabajador, d.trabajador_id, u.org_id)
    dias, debe, _ = pendientes(s, t)
    dias = [a for a in dias if a.fecha <= d.hasta]
    ganado = sum((a.monto for a in dias), CERO)
    if not ganado:
        raise HTTPException(400, "No hay días por pagar hasta esa fecha.")
    descuento = c2(ganado * d.descuento_pct / 100)
    adel = max(min(debe, ganado - descuento), CERO)
    liquido = ganado - descuento - adel
    mid = salida(s, u, "sueldo", liquido, d.cuenta_id, f"Pago a {t.nombre} hasta {d.hasta}") if liquido else None
    p = Pago(trabajador_id=t.id, ganado=ganado, adelanto=adel, descuento=descuento, patronal=c2(ganado * d.patronal_pct / 100), dinero_id=mid)
    s.add(p); s.flush()
    for a in dias:
        a.pago_id = p.id
    s.commit()
    return {"ganado": float(ganado), "adelanto": float(adel), "descuento": float(descuento), "liquido": float(liquido)}

class NuevoSub(BaseModel):
    proyecto_id: int
    contratista: str = Field(min_length=2)
    alcance: str = Field(min_length=2)
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    retencion_pct: Decimal = Field(0, ge=0, le=100)

@rutas.post("/subcontratos")
def subcontrato(d: NuevoSub, u=Depends(actual), s=Depends(bd)):
    permitir(u); propio(s, u, d.proyecto_id); s.add(Subcontrato(**d.model_dump())); s.commit()
    return {"ok": True}

def mi_sub(s, u, sid):
    x = s.get(Subcontrato, sid)
    if not x:
        raise HTTPException(404, "Subcontrato no encontrado.")
    propio(s, u, x.proyecto_id)
    return x

class Certificado(BaseModel):
    subcontrato_id: int
    avance: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

@rutas.post("/certificados")
def certificar(d: Certificado, u=Depends(actual), s=Depends(bd)):
    permitir(u, "residente"); bloquear(s, u)
    x = mi_sub(s, u, d.subcontrato_id)
    if sub_saldos(s, x)[0] + d.avance > x.monto:
        raise HTTPException(400, "El avance supera el monto del subcontrato.")
    s.add(SubMov(**d.model_dump())); s.commit()
    return {"ok": True}

class PagoSub(BaseModel):
    subcontrato_id: int
    cuenta_id: int
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

@rutas.post("/pagos-subcontrato")
def pagar_sub(d: PagoSub, u=Depends(actual), s=Depends(bd)):
    permitir(u); bloquear(s, u)
    x = mi_sub(s, u, d.subcontrato_id)
    if sub_saldos(s, x)[1] + d.monto > x.monto:
        raise HTTPException(400, "Los pagos superan el monto del subcontrato.")
    mid = salida(s, u, "subcontrato", d.monto, d.cuenta_id, f"Subcontrato: {x.contratista}")
    s.add(SubMov(subcontrato_id=x.id, dinero_id=mid)); s.commit()
    return {"ok": True}
