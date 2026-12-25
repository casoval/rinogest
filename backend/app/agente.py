import json, os
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .db import Item, Proyecto
from .main import actual, bd
from .almacen import Almacen, Producto
from .dinero import Cuenta
from .personal import Trabajador

rutas = APIRouter(prefix="/api/agente")
J = ("gerente", "administrador")
# acción: (título, ruta, datos fijos, roles, campos). "?" = opcional
ACCIONES = {
    "gasto": ("Gasto de mi fondo", "dinero/movimientos", {"tipo": "gasto"}, (*J, "residente", "comprador", "almacenero"),
              [("monto", "Monto (Bs)", "number"), ("concepto", "Concepto", "text"), ("proyecto_id?", "Obra", "obras")]),
    "compra": ("Compra que ingresa al almacén", "almacen/movimientos", {"tipo": "compra"}, (*J, "residente", "comprador"),
               [("producto_id", "Producto", "productos"), ("almacen_id", "Almacén", "almacenes"), ("cantidad", "Cantidad", "number"), ("total", "Importe total (Bs)", "number"), ("cuenta_id?", "Cuenta (vacío = mi fondo)", "cuentas")]),
    "consumo": ("Consumo en obra", "almacen/movimientos", {"tipo": "consumo"}, (*J, "residente", "almacenero"),
                [("producto_id", "Producto", "productos"), ("almacen_id", "Almacén", "almacenes"), ("cantidad", "Cantidad", "number"), ("item_id?", "Ítem", "items"), ("proyecto_id?", "Obra", "obras")]),
    "avance": ("Avance de obra", "avance", {}, (*J, "residente"),
               [("item_id", "Ítem", "items"), ("cantidad", "Cantidad ejecutada", "number"), ("fecha", "Fecha", "date"), ("nota", "Qué se hizo", "text")]),
    "asistencia": ("Asistencia", "personal/asistencia", {}, (*J, "residente"),
                   [("trabajador_id", "Trabajador", "trabajadores"), ("proyecto_id?", "Obra", "obras"), ("fecha", "Fecha", "date"), ("dias", "Días (1 o 0.5)", "number")]),
}

def catalogos(s, u):
    de = lambda m: s.scalars(select(m).where(m.org_id == u.org_id)).all()
    obras = {p.id: p.nombre for p in de(Proyecto)}
    return {
        "obras": obras,
        "items": {i.id: f"{obras[i.proyecto_id]}: {i.descripcion} ({i.unidad})" for i in s.scalars(select(Item).where(Item.proyecto_id.in_(obras)))},
        "productos": {p.id: f"{p.nombre} ({p.unidad})" for p in de(Producto)},
        "almacenes": {a.id: a.nombre for a in de(Almacen)},
        "cuentas": {c.id: c.nombre for c in de(Cuenta)} if u.rol in J else {},
        "trabajadores": {t.id: t.nombre for t in de(Trabajador)} if u.rol in (*J, "residente") else {},
    }

def pedir_modelo(sistema: str, texto: str) -> dict:
    clave = os.getenv("GEMINI_API_KEY")
    if not clave:
        raise HTTPException(503, "Falta configurar GEMINI_API_KEY en el servidor.")
    from google import genai  # se importa aquí: sin la IA, la app arranca igual
    from google.genai import types
    campos = sorted({c[0].rstrip("?") for a in ACCIONES.values() for c in a[4]})
    esquema = {"type": "object", "required": ["acciones", "mensaje"], "properties": {
        "mensaje": {"type": "string", "description": "Duda o aviso breve en español; vacío si no hay."},
        "acciones": {"type": "array", "items": {"type": "object", "required": ["accion", "datos"], "properties": {
            "accion": {"type": "string", "enum": list(ACCIONES)},
            "datos": {"type": "object", "properties": {c: {"type": "string"} for c in campos}}}}}}}
    funcion = types.FunctionDeclaration(name="proponer", description="Propone registros para que la persona los confirme.",
                                        parameters_json_schema=esquema)
    config = types.GenerateContentConfig(
        system_instruction=sistema, max_output_tokens=2000, temperature=0.1, tools=[types.Tool(function_declarations=[funcion])],
        tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="ANY", allowed_function_names=["proponer"])),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    try:
        r = genai.Client(api_key=clave).models.generate_content(
            model=os.getenv("MODELO_AGENTE", "gemini-3.5-flash-lite"), contents=texto, config=config)
        return dict(next(p.function_call.args for p in r.candidates[0].content.parts if p.function_call))
    except Exception as e:  # el SDK lanza varias clases de error
        print("Error del asistente:", e)
        raise HTTPException(502, "El asistente no respondió. Intenta otra vez.")

class Pedido(BaseModel):
    texto: str = Field(min_length=3, max_length=1500)
    previo: list[dict] = Field(default_factory=list, max_length=10)

@rutas.post("")
def proponer(d: Pedido, u=Depends(actual), s=Depends(bd)):
    permitidas = {k: v for k, v in ACCIONES.items() if u.rol in v[3]}
    if not permitidas:
        raise HTTPException(403, "Tu rol no puede usar el asistente.")
    cat = catalogos(s, u)
    s.close()  # no retener la base de datos mientras responde el modelo
    sistema = (f"Conviertes lo que dicta una persona de una constructora en registros. Hoy es {date.today()}. "
               "Usa solo estas acciones y campos (el ? marca opcional): "
               + json.dumps({k: [c[0] for c in v[4]] for k, v in permitidas.items()})
               + ". Usa los id de estos catálogos: " + json.dumps(cat, ensure_ascii=False)
               + ". No inventes montos, cantidades ni id: si falta un dato, omítelo y pregúntalo en 'mensaje'. "
               "Si hay una propuesta anterior, devuélvela completa con las correcciones.")
    r = pedir_modelo(sistema, json.dumps({"propuesta_anterior": d.previo, "dicho": d.texto}, ensure_ascii=False))
    salida = []
    for a in r.get("acciones", [])[:10]:
        if not isinstance(a, dict) or a.get("accion") not in permitidas or not isinstance(a.get("datos"), dict):
            continue
        titulo, ruta, fijos, _, campos = permitidas[a["accion"]]
        lista = []
        for nombre, etiqueta, tipo in campos:
            n, opcional = nombre.rstrip("?"), nombre.endswith("?")
            valor = a["datos"].get(n, "")
            opciones = None
            if tipo in cat:
                opciones = list(cat[tipo].items())
                valor = next((i for i in cat[tipo] if str(i) == str(valor)), "")
                tipo = "select"
            lista.append({"nombre": n, "etiqueta": etiqueta, "tipo": tipo, "opciones": opciones, "valor": valor, "opcional": opcional})
        salida.append({"accion": a["accion"], "titulo": titulo, "ruta": ruta, "fijos": fijos, "campos": lista, "datos": a["datos"]})
    return {"mensaje": str(r.get("mensaje", "")), "acciones": salida}
