from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column as col
from .db import Base, Proyecto, hoy as hoy_bolivia
from .main import actual, bd
from . import almacen, dinero, personal, planillas

class Vencimiento(Base):
    __tablename__ = "vencimiento"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    concepto: Mapped[str] = col(String(200))
    fecha: Mapped[date]
    hecho: Mapped[bool] = col(default=False)

rutas = APIRouter(prefix="/api/panel")

def jefe(u=Depends(actual)):
    if u.rol not in ("gerente", "administrador"):
        raise HTTPException(403, "Tu rol no ve el panel.")
    return u

@rutas.get("")
def panel(u=Depends(jefe), s=Depends(bd)):
    hoy = hoy_bolivia(); limite = hoy + timedelta(days=30)
    obras, por_cobrar = [], 0.0
    for p in s.scalars(select(Proyecto).where(Proyecto.org_id == u.org_id)):
        a = almacen.ver_avance(p.id, u, s)
        v = planillas.resumen(p.id, u, s)
        liquido = sum(h["liquido"] for h in v["planillas"])
        falta = max(liquido - v["cobrado"], 0); por_cobrar += falta
        # con menos de 5 % de avance la proyección no es fiable
        final = a["gastado"] * 100 / a["fisico"] if a["fisico"] >= 5 else None
        margen = v["contrato_vigente"] - final if final is not None else None
        avisos = []
        if a["financiero"] - a["fisico"] > 10:
            avisos.append("El gasto va por delante del avance")
        if margen is not None and margen < 0:
            avisos.append("A este ritmo la obra daría pérdida")
        if v["por_modificar"]:
            avisos.append("Hay obra ejecutada sin modificatorio")
        if v["ejecutado"] - v["presentado"] - v["por_modificar"] > 0.01:
            avisos.append("Hay obra ejecutada sin presentar en planilla")
        rojo = (margen is not None and margen < 0) or a["financiero"] - a["fisico"] > 10
        obras.append({"id": p.id, "nombre": p.nombre, "semaforo": "Atender" if rojo else "Revisar" if avisos else "En orden",
                      "contrato": v["contrato_vigente"], "fisico": a["fisico"], "financiero": a["financiero"], "base": a["base"], "gastado": a["gastado"], "final": final,
                      "margen": margen, "cobrado": v["cobrado"], "por_cobrar": falta, "avisos": avisos})
    d = dinero.resumen(u, s)
    per = personal.resumen(u, s)
    caja = sum(c["saldo"] for c in d["cuentas"])
    deudas = sum(x["saldo"] for x in d["deudas"] if x["vence"] <= limite)
    jornales = sum(max(t["ganado"] - t["adelanto"], 0) for t in per["gente"])
    subs = sum(max(x["saldo"], 0) for x in per["subcontratos"])
    avisos = [{"id": x.id, "concepto": x.concepto, "fecha": x.fecha, "dias": (x.fecha - hoy).days}
              for x in s.scalars(select(Vencimiento).where(Vencimiento.org_id == u.org_id, Vencimiento.hecho.is_(False)).order_by(Vencimiento.fecha))]
    return {"obras": obras, "vencimientos": avisos, "flujo": {
        "caja": caja, "deudas": deudas, "jornales": jornales, "subcontratos": subs,
        "disponible": caja - deudas - jornales - subs, "por_cobrar": por_cobrar}}

class Nuevo(BaseModel):
    concepto: str = Field(min_length=3, max_length=200)
    fecha: date

@rutas.post("/vencimientos")
def nuevo(d: Nuevo, u=Depends(jefe), s=Depends(bd)):
    s.add(Vencimiento(org_id=u.org_id, **d.model_dump())); s.commit()
    return {"ok": True}

@rutas.post("/vencimientos/{vid}/hecho")
def hecho(vid: int, u=Depends(jefe), s=Depends(bd)):
    x = s.get(Vencimiento, vid)
    if not x or x.org_id != u.org_id:
        raise HTTPException(404, "No encontrado.")
    x.hecho = True; s.commit()
    return {"ok": True}
