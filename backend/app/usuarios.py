from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from .db import Asignacion, Proyecto, Sesion, SesionVence, Usuario, UsuarioBaja
from .main import Miembro, Rol, actual, bd, cifrar, coincide, con_tope, crear_usuario, gerente

rutas = APIRouter(prefix="/api")

def cerrar_sesiones(s, uid, salvo=""):
    for x in s.scalars(select(Sesion).where(Sesion.usuario_id == uid, Sesion.token != salvo)):
        s.execute(delete(SesionVence).where(SesionVence.token == x.token))
        s.delete(x)

def asignar(s, u, uid, obras):
    validas = set(s.scalars(select(Proyecto.id).where(Proyecto.org_id == u.org_id)))
    if not set(obras) <= validas:
        raise HTTPException(400, "Obra no encontrada.")
    s.execute(delete(Asignacion).where(Asignacion.usuario_id == uid))
    s.add_all(Asignacion(proyecto_id=p, usuario_id=uid) for p in set(obras))

@rutas.get("/equipo")
def equipo(u=Depends(actual), s=Depends(bd)):
    if u.rol not in ("gerente", "administrador"):
        raise HTTPException(403, "Tu rol no ve el equipo.")
    bajas = set(s.scalars(select(UsuarioBaja.usuario_id)))
    obras: dict[int, list] = {}
    q = select(Asignacion).join(Usuario, Asignacion.usuario_id == Usuario.id).where(Usuario.org_id == u.org_id)
    for a in s.scalars(q):
        obras.setdefault(a.usuario_id, []).append(a.proyecto_id)
    return [{"id": x.id, "nombre": x.nombre, "correo": x.correo, "rol": x.rol, "activo": x.id not in bajas, "obras": obras.get(x.id, [])}
            for x in s.scalars(select(Usuario).where(Usuario.org_id == u.org_id).order_by(Usuario.id))]

class Alta(Miembro):
    obras: list[int] = []

@rutas.post("/equipo")
def agregar(d: Alta, u=Depends(gerente), s=Depends(bd)):
    con_tope(s, Usuario, u, 0, "usuario(s)")
    x = crear_usuario(s, u.org_id, d, d.rol)
    asignar(s, u, x.id, d.obras); s.commit()
    return {"ok": True}

class Cambio(BaseModel):
    nombre: str = Field(min_length=2)
    rol: Rol
    activo: bool = True
    obras: list[int] = []
    clave: str | None = Field(None, min_length=8)

@rutas.put("/equipo/{uid}")
def editar(uid: int, d: Cambio, u=Depends(gerente), s=Depends(bd)):
    x = s.get(Usuario, uid)
    if not x or x.org_id != u.org_id:
        raise HTTPException(404, "Persona no encontrada.")
    if x.id == u.id and (d.rol != x.rol or not d.activo):
        raise HTTPException(409, "No puedes cambiar tu propio rol ni desactivarte.")
    baja = s.get(UsuarioBaja, x.id)
    if d.activo and baja:
        con_tope(s, Usuario, u, 0, "usuario(s)")
        s.delete(baja)
    elif not d.activo and not baja:
        s.add(UsuarioBaja(usuario_id=x.id))
    x.nombre, x.rol = d.nombre, d.rol
    if d.clave:
        x.clave = cifrar(d.clave)
    if x.id != u.id and (d.clave or not d.activo):
        cerrar_sesiones(s, x.id)
    asignar(s, u, x.id, d.obras); s.commit()
    return {"ok": True}

class Clave(BaseModel):
    actual: str
    nueva: str = Field(min_length=8)

@rutas.post("/mi-clave")
def mi_clave(d: Clave, authorization: str = Header(""), u=Depends(actual), s=Depends(bd)):
    x = s.get(Usuario, u.id)
    if not coincide(x, d.actual):
        raise HTTPException(400, "La contraseña actual no coincide.")
    x.clave = cifrar(d.nueva)
    cerrar_sesiones(s, x.id, authorization.removeprefix("Bearer ")); s.commit()  # la sesión en uso sigue
    return {"ok": True}
