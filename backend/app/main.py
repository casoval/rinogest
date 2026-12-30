import hashlib, hmac, os, secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from decimal import Decimal
from typing import Literal
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from types import SimpleNamespace
from sqlalchemy import func, select
from . import cuenta_rino
from .db import Base, Item, Organizacion, Proyecto, Sesion, Session, Usuario, engine, Asignacion, SesionVence, UsuarioBaja, ahora

PLANES = {"gratuito": (1, 1), "basico": (3, 25), "profesional": (7, 100), "empresa": (15, 500),
          "corporativo": (40, 500)}  # usuarios, proyectos
Rol = Literal["gerente", "administrador", "residente", "comprador", "almacenero", "contratista"]

@asynccontextmanager
async def vida(_):
    if os.getenv("AUTO_CREATE_DB", "1") == "1":  # en el servidor: 0, y manda Alembic
        Base.metadata.create_all(engine)
    yield

app = FastAPI(title="RinoGest", lifespan=vida)
# solo la web de Casoval puede llamar desde otro dominio (panel de administración)
app.add_middleware(CORSMiddleware, allow_origins=["https://casoval.com"], allow_credentials=True, allow_methods=["GET", "PUT"], allow_headers=["Content-Type"])

def bd():
    with Session() as s:
        yield s

def cifrar(clave: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(16)
    return sal + "$" + hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), 600_000).hex()

def actual(authorization: str = Header(""), s=Depends(bd)) -> Usuario:
    token = authorization.removeprefix("Bearer ")
    ses, v = s.get(Sesion, token), s.get(SesionVence, token)
    if not ses or not v or v.vence < ahora() or s.get(UsuarioBaja, ses.usuario_id):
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
    costo: Decimal | None = Field(None, ge=0)

def crear_usuario(s, org_id, d, rol):
    correo = d.correo.lower()
    if s.scalar(select(Usuario).where(Usuario.correo == correo)):
        raise HTTPException(409, "Ese correo ya está registrado.")
    u = Usuario(org_id=org_id, nombre=d.nombre, correo=correo, clave=cifrar(d.clave), rol=rol)
    s.add(u); s.flush()
    return u

def alta_unica(s, correo, cuenta):
    if "rinogest" not in (cuenta.get("activas") or [cuenta.get("gratuita")]):
        raise HTTPException(403, "Primero elige RinoGest en casoval.com/apps.")
    nombre = str(cuenta.get("nombre") or correo)[:100]
    org = Organizacion(nombre=nombre, plan="gratuito"); s.add(org); s.flush()
    return crear_usuario(s, org.id, SimpleNamespace(nombre=nombre, correo=correo, clave=secrets.token_urlsafe(32)), "gerente")

def abrir(s, u):
    t = secrets.token_hex(32)
    s.add_all([Sesion(token=t, usuario_id=u.id), SesionVence(token=t, vence=ahora() + timedelta(days=30))]); s.commit()
    return {"token": t}

def con_tope(s, modelo, u, i, que):
    org = s.get(Organizacion, u.org_id, with_for_update=True)
    tope = PLANES[org.plan][i]
    q = select(func.count()).select_from(modelo).where(modelo.org_id == org.id)
    if modelo is Usuario:
        q = q.where(Usuario.id.not_in(select(UsuarioBaja.usuario_id)))
    if s.scalar(q) >= tope:
        raise HTTPException(403, f"Tu plan permite {tope} {que}.")

JEFES = ("gerente", "administrador")

def visibles(s, u):
    """Obras que puede ver: los jefes todas; los demás, solo las asignadas."""
    q = select(Proyecto).where(Proyecto.org_id == u.org_id).order_by(Proyecto.id)
    if u.rol not in JEFES:
        q = q.where(Proyecto.id.in_(select(Asignacion.proyecto_id).where(Asignacion.usuario_id == u.id)))
    return s.scalars(q).all()

def propio(s, u, pid) -> Proyecto:
    p = s.get(Proyecto, pid)
    if not p or p.org_id != u.org_id or (u.rol not in JEFES and not s.get(Asignacion, (pid, u.id))):
        raise HTTPException(404, "Proyecto no encontrado.")
    return p

@app.post("/api/registro")
def registro(d: Registro, s=Depends(bd)):
    if os.getenv("REGISTRO_ABIERTO", "1") != "1":
        raise HTTPException(403, "El registro está cerrado. Pide tu usuario al gerente.")
    org = Organizacion(nombre=d.empresa, plan=os.getenv("PLAN_INICIAL", "gratuito")); s.add(org); s.flush()
    return abrir(s, crear_usuario(s, org.id, d, "gerente"))

FALLOS: dict[str, list] = {}  # en memoria: se reinicia con el servidor

def coincide(u, clave):
    return hmac.compare_digest(u.clave, cifrar(clave, u.clave.split("$")[0]))

@app.post("/api/ingreso")
def ingreso(d: Acceso, s=Depends(bd)):
    correo, limite = d.correo.lower(), ahora() - timedelta(minutes=15)
    recientes = [x for x in FALLOS.get(correo, []) if x > limite]
    if len(recientes) >= 8:
        raise HTTPException(429, "Demasiados intentos. Espera 15 minutos.")
    u = s.scalar(select(Usuario).where(Usuario.correo == correo))
    cuenta = None
    if not u or not coincide(u, d.clave):
        cuenta = cuenta_rino.consultar(correo, d.clave)
    if not u and cuenta:  # primera entrada con la cuenta única
        u = alta_unica(s, correo, cuenta)
    elif not u or not (cuenta or coincide(u, d.clave)) or s.get(UsuarioBaja, u.id):
        FALLOS[correo] = recientes + [ahora()]
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    FALLOS.pop(correo, None)
    return abrir(s, u)

@app.post("/api/ingreso-unico")
def ingreso_unico(pedido: Request, s=Depends(bd)):
    cuenta = cuenta_rino.por_sesion(pedido.cookies.get("rc_sesion", ""))
    if not cuenta:
        raise HTTPException(401, "No hay una sesión Rino abierta.")
    correo = str(cuenta["correo"]).lower()
    u = s.scalar(select(Usuario).where(Usuario.correo == correo)) or alta_unica(s, correo, cuenta)
    if s.get(UsuarioBaja, u.id):
        raise HTTPException(401, "Tu usuario está dado de baja.")
    return abrir(s, u)

@app.post("/api/salir")
def salir(authorization: str = Header(""), u=Depends(actual), s=Depends(bd)):
    token = authorization.removeprefix("Bearer ")
    s.delete(s.get(SesionVence, token)); s.delete(s.get(Sesion, token)); s.commit()
    return {"ok": True}

@app.get("/api/yo")
def yo(u=Depends(actual), s=Depends(bd)):
    o = s.get(Organizacion, u.org_id)
    return {"id": u.id, "nombre": u.nombre, "rol": u.rol, "empresa": o.nombre, "plan": o.plan}

@app.get("/api/proyectos")
def proyectos(u=Depends(actual), s=Depends(bd)):
    return [{"id": p.id, "nombre": p.nombre} for p in visibles(s, u)]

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
    from .presupuesto import extras
    return [{"id": i.id, "descripcion": i.descripcion, "unidad": i.unidad, "cantidad": float(i.cantidad), "precio": float(i.precio),
             **extras(s, i.id, u.rol in JEFES)}
            for i in s.scalars(select(Item).where(Item.proyecto_id == pid).order_by(Item.id))]

@app.post("/api/proyectos/{pid}/items")
def nuevo_item(pid: int, d: NuevoItem, u=Depends(actual), s=Depends(bd)):
    propio(s, u, pid)
    if u.rol not in ("gerente", "residente"):
        raise HTTPException(403, "Tu rol no puede editar el presupuesto.")
    from .presupuesto import poner_costo
    i = Item(proyecto_id=pid, **d.model_dump(exclude={"costo"})); s.add(i); s.flush()
    if u.rol == "gerente":
        poner_costo(s, i.id, d.costo)
    s.commit()
    return {"ok": True}

from .dinero import rutas  # noqa: E402
app.include_router(rutas)
from .almacen import rutas as rutas_almacen  # noqa: E402
app.include_router(rutas_almacen)
from .comprobantes import rutas as rutas_comprobantes  # noqa: E402
app.include_router(rutas_comprobantes)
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
from .usuarios import rutas as rutas_usuarios  # noqa: E402
app.include_router(rutas_usuarios)
from .presupuesto import rutas as rutas_presupuesto  # noqa: E402
app.include_router(rutas_presupuesto)
from .pedidos import rutas as rutas_pedidos  # noqa: E402
app.include_router(rutas_pedidos)

from .plataforma import rutas as rutas_plataforma  # noqa: E402
app.include_router(rutas_plataforma)

from .vinculo import rutas as rutas_vinculo  # noqa: E402
app.include_router(rutas_vinculo)
from .comunidad import rutas as rutas_comunidad  # noqa: E402
app.include_router(rutas_comunidad)
