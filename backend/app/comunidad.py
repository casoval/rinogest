"""Comunidad común: se usa la de RinoCost, con la sesión Rino de cada persona. Aquí no se guarda nada."""
import json, os, urllib.error, urllib.parse, urllib.request
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from .main import actual

rutas = APIRouter(prefix="/api/comunidad")

def rinocost(pedido: Request, ruta: str, datos=None, metodo=None):
    base, token = os.getenv("RINOCOST_URL", "").rstrip("/"), pedido.cookies.get("rc_sesion", "")
    if not base:
        raise HTTPException(503, "La conexión con RinoCost no está configurada.")
    cab = {"Content-Type": "application/json"}
    if token and token.replace("-", "").replace("_", "").isalnum():
        cab["Cookie"] = f"rc_sesion={token}"
    elif datos is not None:
        raise HTTPException(409, "Para participar, inicia sesión en RinoCost y vuelve a intentar.")
    cuerpo = None if datos is None else json.dumps(datos).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{base}/api/comunidad{ruta}", cuerpo, cab, method=metodo), timeout=30) as r:
            texto = r.read()
            return json.loads(texto) if texto else {"ok": True}
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read())["detail"]
        except (ValueError, KeyError):
            detalle = None
        # un 401 de RinoCost no debe cerrar la sesión de RinoGest
        raise HTTPException(409 if e.code == 401 else e.code, detalle if isinstance(detalle, str) else "RinoCost no aceptó la acción. Comprueba tu sesión.")
    except (OSError, ValueError):
        raise HTTPException(502, "No se pudo conectar con RinoCost.")

class Comentario(BaseModel):
    texto: str = Field(min_length=1, max_length=5000)

class Estrellas(BaseModel):
    estrellas: int = Field(ge=1, le=5)

@rutas.get("")
def lista(pedido: Request, q: str = "", tipo: str = "", pagina: int = 1, u=Depends(actual)):
    return rinocost(pedido, "/publicaciones?" + urllib.parse.urlencode({"q": q, "tipo": tipo, "pagina": pagina}))

@rutas.get("/{pid}")
def ver(pid: int, pedido: Request, u=Depends(actual)):
    return rinocost(pedido, f"/publicaciones/{pid}")

@rutas.post("/{pid}/llevar")
def llevar(pid: int, pedido: Request, u=Depends(actual)):
    return rinocost(pedido, f"/publicaciones/{pid}/llevar", {"destino": "nueva"}, "POST")

@rutas.post("/{pid}/comentarios")
def comentar(pid: int, d: Comentario, pedido: Request, u=Depends(actual)):
    return rinocost(pedido, f"/publicaciones/{pid}/comentarios", d.model_dump(), "POST")

@rutas.put("/{pid}/calificacion")
def calificar(pid: int, d: Estrellas, pedido: Request, u=Depends(actual)):
    return rinocost(pedido, f"/publicaciones/{pid}/calificacion", d.model_dump(), "PUT")
