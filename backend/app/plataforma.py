"""Vista del administrador de Casoval sobre todas las empresas. Entra con la sesión Rino (cookie compartida)."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from . import cuenta_rino
from .db import Organizacion, Proyecto, Usuario, UsuarioBaja
from .main import PLANES, bd

ORIGEN = "https://casoval.com"

def admin(pedido: Request):
    if pedido.method != "GET" and pedido.headers.get("origin") != ORIGEN:
        raise HTTPException(403, "Origen no permitido.")
    cuenta = cuenta_rino.por_sesion(pedido.cookies.get("rc_sesion", ""))
    if not cuenta or cuenta.get("admin") is not True:
        raise HTTPException(403, "Solo el administrador de Casoval.")

rutas = APIRouter(prefix="/api/plataforma", dependencies=[Depends(admin)])

@rutas.get("/empresas")
def empresas(s=Depends(bd)):
    bajas = select(UsuarioBaja.__table__.primary_key.columns.values()[0])
    r = []
    for o in s.scalars(select(Organizacion).order_by(Organizacion.id.desc())):
        usuarios = s.scalar(select(func.count()).select_from(Usuario).where(Usuario.org_id == o.id, Usuario.id.not_in(bajas)))
        proyectos = s.scalar(select(func.count()).select_from(Proyecto).where(Proyecto.org_id == o.id))
        maxu, maxp = PLANES.get(o.plan, (0, 0))
        r.append({"id": o.id, "nombre": o.nombre, "plan": o.plan, "usuarios": usuarios, "max_usuarios": maxu,
                  "proyectos": proyectos, "max_proyectos": maxp})
    return r

class Plan(BaseModel):
    plan: Literal["gratuito", "basico", "profesional", "empresa"]

@rutas.put("/empresas/{oid}")
def cambiar(oid: int, d: Plan, s=Depends(bd)):
    o = s.get(Organizacion, oid)
    if not o:
        raise HTTPException(404, "No encontrada.")
    o.plan = d.plan; s.commit()
    return {"ok": True}
