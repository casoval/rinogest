from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Numeric, String, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Item
from .main import actual, bd, gerente, propio
from .dinero import Cuenta, Movimiento, bloquear, mio

class Modificacion(Base):
    __tablename__ = "modificacion"
    id: Mapped[int] = col(primary_key=True)
    item_id: Mapped[int] = col(ForeignKey("item.id"), index=True)
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))  # aumento (+) o disminución (-)
    documento: Mapped[str] = col(String(200))
    fecha: Mapped[date]
    creado_por: Mapped[int] = col(ForeignKey("usuario.id"))

class Planilla(Base):
    __tablename__ = "planilla"
    id: Mapped[int] = col(primary_key=True)
    proyecto_id: Mapped[int] = col(ForeignKey("proyecto.id"), index=True)
    numero: Mapped[int]
    fecha: Mapped[date]
    amortizacion: Mapped[Decimal] = col(Numeric(18, 2))
    retencion: Mapped[Decimal] = col(Numeric(18, 2))
    multa: Mapped[Decimal] = col(Numeric(18, 2))
    anulada: Mapped[bool] = col(default=False)

class Linea(Base):
    __tablename__ = "planilla_linea"
    id: Mapped[int] = col(primary_key=True)
    planilla_id: Mapped[int] = col(ForeignKey("planilla.id"), index=True)
    item_id: Mapped[int] = col(ForeignKey("item.id"))
    cantidad: Mapped[Decimal] = col(Numeric(18, 4))

rutas = APIRouter(prefix="/api/proyectos/{pid}")
CERO = Decimal(0)

def vigente(s, item):
    return item.cantidad + sum((m.cantidad for m in s.scalars(select(Modificacion).where(Modificacion.item_id == item.id))), CERO)

def estado(s, pid):
    from .almacen import Avance
    items = s.scalars(select(Item).where(Item.proyecto_id == pid).order_by(Item.id)).all()
    planillas = s.scalars(select(Planilla).where(Planilla.proyecto_id == pid, Planilla.anulada.is_(False)).order_by(Planilla.numero)).all()
    lineas = s.scalars(select(Linea).where(Linea.planilla_id.in_([p.id for p in planillas]))).all()
    filas = {i.id: {"item": i, "vigente": vigente(s, i),
                    "ejecutado": sum((a.cantidad for a in s.scalars(select(Avance).where(Avance.item_id == i.id))), CERO),
                    "presentado": sum((l.cantidad for l in lineas if l.item_id == i.id), CERO)} for i in items}
    return filas, planillas, lineas

def dinero2(x):
    return Decimal(x).quantize(Decimal("0.01"))

def cobrado(s, pid, tipo):
    return sum((m.monto for m in s.scalars(select(Movimiento).where(
        Movimiento.proyecto_id == pid, Movimiento.tipo == tipo, Movimiento.estado == "aprobado"))), CERO)

def ver(u):
    if u.rol not in ("gerente", "administrador", "residente"):
        raise HTTPException(403, "Tu rol no ve las planillas.")

@rutas.get("/planillas")
def resumen(pid: int, u=Depends(actual), s=Depends(bd)):
    ver(u); propio(s, u, pid)
    filas, planillas, lineas = estado(s, pid)
    valor = lambda c: sum((f[c] * f["item"].precio for f in filas.values()), CERO)
    anticipo, cobros = cobrado(s, pid, "anticipo"), cobrado(s, pid, "cobro")
    amortizado = sum((p.amortizacion for p in planillas), CERO)
    descontado = amortizado + sum((p.retencion + p.multa for p in planillas), CERO)
    previo, hojas = {}, []
    for p in planillas:
        detalle, bruto = [], CERO
        for i, f in filas.items():
            actual_ = sum((l.cantidad for l in lineas if l.planilla_id == p.id and l.item_id == i), CERO)
            antes = previo.get(i, CERO); previo[i] = antes + actual_
            importe = dinero2(actual_ * f["item"].precio); bruto += importe
            detalle.append({"item": f["item"].descripcion, "unidad": f["item"].unidad, "contrato": float(f["vigente"]),
                            "precio": float(f["item"].precio), "anterior": float(antes), "actual": float(actual_),
                            "acumulado": float(previo[i]), "saldo": float(f["vigente"] - previo[i]), "importe": float(importe)})
        hojas.append({"id": p.id, "numero": p.numero, "fecha": p.fecha, "lineas": detalle, "bruto": float(bruto),
                      "amortizacion": float(p.amortizacion), "retencion": float(p.retencion), "multa": float(p.multa),
                      "liquido": float(bruto - p.amortizacion - p.retencion - p.multa)})
    return {
        "items": [{"id": i, "nombre": f["item"].descripcion, "original": float(f["item"].cantidad), "vigente": float(f["vigente"]),
                   "ejecutado": float(f["ejecutado"]), "presentado": float(f["presentado"]),
                   "disponible": float(max(min(f["ejecutado"], f["vigente"]) - f["presentado"], CERO))} for i, f in filas.items()],
        "planillas": hojas,
        "contrato_original": float(sum((f["item"].cantidad * f["item"].precio for f in filas.values()), CERO)),
        "contrato_vigente": float(valor("vigente")), "ejecutado": float(valor("ejecutado")),
        "presentado": float(valor("presentado")), "cobrado": float(cobros), "anticipo_saldo": float(anticipo - amortizado),
        "por_modificar": float(sum((max(f["ejecutado"] - f["vigente"], CERO) * f["item"].precio for f in filas.values()), CERO)),
        "por_ejecutar_cobrado": float(max(cobros + descontado - valor("ejecutado"), CERO)),
    }

class NuevaModificacion(BaseModel):
    item_id: int
    cantidad: Decimal = Field(max_digits=14, decimal_places=4)
    documento: str = Field(min_length=3, max_length=200)
    fecha: date

@rutas.post("/modificaciones")
def modificar(pid: int, d: NuevaModificacion, u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u); propio(s, u, pid)
    f = estado(s, pid)[0].get(d.item_id)
    if not f:
        raise HTTPException(400, "Elige un ítem de esta obra.")
    if d.cantidad == 0 or f["vigente"] + d.cantidad < max(f["presentado"], CERO):
        raise HTTPException(400, "La cantidad vigente no puede quedar por debajo de lo ya presentado.")
    s.add(Modificacion(creado_por=u.id, **d.model_dump())); s.commit()
    return {"ok": True}

class NuevaPlanilla(BaseModel):
    fecha: date
    cantidades: dict[int, Decimal]
    anticipo_pct: Decimal = Field(0, ge=0, le=100)
    retencion_pct: Decimal = Field(0, ge=0, le=100)
    multa: Decimal = Field(0, ge=0, max_digits=14, decimal_places=2)

@rutas.post("/planillas")
def emitir(pid: int, d: NuevaPlanilla, u=Depends(actual), s=Depends(bd)):
    if u.rol not in ("gerente", "residente"):
        raise HTTPException(403, "Tu rol no puede emitir planillas.")
    bloquear(s, u); propio(s, u, pid)
    filas, planillas, _ = estado(s, pid)
    pedidas = {i: c for i, c in d.cantidades.items() if c}
    if not pedidas:
        raise HTTPException(400, "Anota al menos una cantidad.")
    bruto = CERO
    for i, c in pedidas.items():
        f = filas.get(i)
        if not f or c < 0 or c != c.quantize(Decimal("0.0001")):
            raise HTTPException(400, "Revisa las cantidades.")
        tope = min(f["ejecutado"], f["vigente"]) - f["presentado"]
        if c > tope:
            raise HTTPException(400, f"{f['item'].descripcion}: puedes presentar hasta {float(max(tope, CERO)):g} (ejecutado y dentro del contrato).")
        bruto += dinero2(c * f["item"].precio)
    pendiente = cobrado(s, pid, "anticipo") - sum((p.amortizacion for p in planillas), CERO)
    amort = max(min(dinero2(bruto * d.anticipo_pct / 100), pendiente), CERO)
    ret = dinero2(bruto * d.retencion_pct / 100)
    if amort + ret + d.multa > bruto:
        raise HTTPException(400, "Los descuentos superan el importe de la planilla.")
    ultimo = max((p.numero for p in s.scalars(select(Planilla).where(Planilla.proyecto_id == pid))), default=0)
    p = Planilla(proyecto_id=pid, numero=ultimo + 1, fecha=d.fecha, amortizacion=amort, retencion=ret, multa=d.multa)
    s.add(p); s.flush()
    s.add_all(Linea(planilla_id=p.id, item_id=i, cantidad=c) for i, c in pedidas.items()); s.commit()
    return {"numero": p.numero}

@rutas.post("/planillas/{plid}/anular")
def anular(pid: int, plid: int, u=Depends(gerente), s=Depends(bd)):
    bloquear(s, u); propio(s, u, pid)
    planillas = estado(s, pid)[1]
    if not planillas or planillas[-1].id != plid:
        raise HTTPException(409, "Solo se puede anular la última planilla.")
    planillas[-1].anulada = True; s.commit()
    return {"ok": True}

class NuevoCobro(BaseModel):
    tipo: str = Field(pattern="^(cobro|anticipo)$")
    cuenta_id: int
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    concepto: str = Field(min_length=2)

@rutas.post("/cobros")
def cobrar(pid: int, d: NuevoCobro, u=Depends(actual), s=Depends(bd)):
    if u.rol not in ("gerente", "administrador"):
        raise HTTPException(403, "Tu rol no puede registrar cobros.")
    bloquear(s, u); propio(s, u, pid); mio(s, Cuenta, d.cuenta_id, u.org_id)
    s.add(Movimiento(org_id=u.org_id, creado_por=u.id, proyecto_id=pid, **d.model_dump())); s.commit()
    return {"ok": True}
