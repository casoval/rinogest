import hashlib, hmac, os, secrets
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Literal
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from .db import Base, Item, Organizacion, Proyecto, Sesion, Session, Usuario, engine

PLANES = {"gratuito": (1, 1), "profesional": (5, 5), "empresa": (15, 15), "corporativo": (40, 40)}  # usuarios, proyectos
Rol = Literal["gerente", "administrador", "residente", "comprador", "almacenero", "contratista"]

@asynccontextmanager
async def vida(_):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title="RinoGest", lifespan=vida)

def bd():
    with Session() as s:
        yield s

def cifrar(clave: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(16)
    return sal + "$" + hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), 600_000).hex()

def actual(authorization: str = Header(""), s=Depends(bd)) -> Usuario:
    ses = s.get(Sesion, authorization.removeprefix("Bearer "))
    if not ses:
        raise HTTPException(401, "Inicia sesión.")
    return s.get(Usuario, ses.usuario_id)

def gerente(u=Depends(actual)):
    if u.rol != "gerente":
        raise HTTPException(403, "Solo el gerente puede hacer esto.")
    return u

class Acceso(BaseModel):
    correo: str = Field(pattern=r"^\S+@\S+\.\S+$")
    clave: str = Field(min_length=8)

class Registro(Acceso):
    nombre: str = Field(min_length=2)
    empresa: str = Field(min_length=2)

class Miembro(Acceso):
    nombre: str = Field(min_length=2)
    rol: Rol

class NuevoProyecto(BaseModel):
    nombre: str = Field(min_length=2)

class NuevoItem(BaseModel):
    descripcion: str = Field(min_length=2)
    unidad: str = Field(min_length=1)
    cantidad: Decimal = Field(gt=0)
    precio: Decimal = Field(ge=0)

def crear_usuario(s, org_id, d, rol):
    correo = d.correo.lower()
    if s.scalar(select(Usuario).where(Usuario.correo == correo)):
        raise HTTPException(409, "Ese correo ya está registrado.")
    u = Usuario(org_id=org_id, nombre=d.nombre, correo=correo, clave=cifrar(d.clave), rol=rol)
    s.add(u); s.flush()
    return u

def abrir(s, u):
    t = secrets.token_hex(32)
    s.add(Sesion(token=t, usuario_id=u.id)); s.commit()
    return {"token": t}

def con_tope(s, modelo, u, i, que):
    org = s.get(Organizacion, u.org_id, with_for_update=True)
    tope = PLANES[org.plan][i]
    if s.scalar(select(func.count()).select_from(modelo).where(modelo.org_id == org.id)) >= tope:
        raise HTTPException(403, f"Tu plan permite {tope} {que}.")

def propio(s, u, pid) -> Proyecto:
    p = s.get(Proyecto, pid)
    if not p or p.org_id != u.org_id:
        raise HTTPException(404, "Proyecto no encontrado.")
    return p

@app.post("/api/registro")
def registro(d: Registro, s=Depends(bd)):
    org = Organizacion(nombre=d.empresa, plan=os.getenv("PLAN_INICIAL", "gratuito")); s.add(org); s.flush()
    return abrir(s, crear_usuario(s, org.id, d, "gerente"))

@app.post("/api/ingreso")
def ingreso(d: Acceso, s=Depends(bd)):
    u = s.scalar(select(Usuario).where(Usuario.correo == d.correo.lower()))
    if not u or not hmac.compare_digest(u.clave, cifrar(d.clave, u.clave.split("$")[0])):
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    return abrir(s, u)

@app.get("/api/yo")
def yo(u=Depends(actual), s=Depends(bd)):
    o = s.get(Organizacion, u.org_id)
    return {"id": u.id, "nombre": u.nombre, "rol": u.rol, "empresa": o.nombre, "plan": o.plan}

@app.get("/api/equipo")
def equipo(u=Depends(gerente), s=Depends(bd)):
    return [{"id": x.id, "nombre": x.nombre, "rol": x.rol} for x in s.scalars(select(Usuario).where(Usuario.org_id == u.org_id))]

@app.post("/api/equipo")
def agregar(d: Miembro, u=Depends(gerente), s=Depends(bd)):
    con_tope(s, Usuario, u, 0, "usuario(s)")
    crear_usuario(s, u.org_id, d, d.rol); s.commit()
    return {"ok": True}

@app.get("/api/proyectos")
def proyectos(u=Depends(actual), s=Depends(bd)):
    return [{"id": p.id, "nombre": p.nombre} for p in s.scalars(select(Proyecto).where(Proyecto.org_id == u.org_id))]

@app.post("/api/proyectos")
def nuevo(d: NuevoProyecto, u=Depends(gerente), s=Depends(bd)):
    con_tope(s, Proyecto, u, 1, "proyecto(s)")
    s.add(Proyecto(org_id=u.org_id, nombre=d.nombre)); s.commit()
    return {"ok": True}

@app.get("/api/proyectos/{pid}/items")
def items(pid: int, u=Depends(actual), s=Depends(bd)):
    propio(s, u, pid)
    # el contratista todavía no tiene ítems asignados: no ve precios
    if u.rol in ("contratista", "almacenero"):
        raise HTTPException(403, "Tu rol no ve el presupuesto.")
    return [{"id": i.id, "descripcion": i.descripcion, "unidad": i.unidad, "cantidad": float(i.cantidad), "precio": float(i.precio)}
            for i in s.scalars(select(Item).where(Item.proyecto_id == pid))]

@app.post("/api/proyectos/{pid}/items")
def nuevo_item(pid: int, d: NuevoItem, u=Depends(actual), s=Depends(bd)):
    propio(s, u, pid)
    if u.rol not in ("gerente", "residente"):
        raise HTTPException(403, "Tu rol no puede editar el presupuesto.")
    s.add(Item(proyecto_id=pid, **d.model_dump())); s.commit()
    return {"ok": True}

from .dinero import rutas  # noqa: E402
app.include_router(rutas)
from .almacen import rutas as rutas_almacen  # noqa: E402
app.include_router(rutas_almacen)
from .planillas import rutas as rutas_planillas  # noqa: E402
app.include_router(rutas_planillas)
from .personal import rutas as rutas_personal  # noqa: E402
app.include_router(rutas_personal)
from .agente import rutas as rutas_agente  # noqa: E402
app.include_router(rutas_agente)
from .panel import rutas as rutas_panel  # noqa: E402
app.include_router(rutas_panel)
from .catalogo import rutas as rutas_catalogo  # noqa: E402
app.include_router(rutas_catalogo)
from .finanzas import rutas as rutas_finanzas  # noqa: E402
app.include_router(rutas_finanzas)
