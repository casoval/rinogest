"""Cuenta única Rino: RinoCost guarda las cuentas (RINOCOST_URL en el .env; sin ella queda apagado)."""
import json, logging, os, urllib.request
from http.cookiejar import CookieJar

def consultar(correo: str, clave: str) -> dict | None:
    """Datos de la cuenta si la contraseña es correcta y el correo está verificado."""
    base = os.getenv("RINOCOST_URL", "").rstrip("/")
    if not base:
        return None
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    def pedir(ruta, datos=None):
        cuerpo = None if datos is None else json.dumps(datos).encode()
        with web.open(urllib.request.Request(f"{base}/api/auth/{ruta}", cuerpo, {"Content-Type": "application/json"}), timeout=8) as r:
            return r.read()
    try:
        u = json.loads(pedir("login", {"correo": correo, "clave": clave}))
        # solo correos comprobados: si no, alguien podría registrar el correo de otra persona
        if u.get("correo_verificado") is not True or str(u.get("correo", "")).lower() != correo:
            return None
        u["gratuita"] = json.loads(pedir("apps")).get("gratuita")
    except (OSError, ValueError) as e:
        logging.info("RinoCost no validó el acceso: %s", e)
        return None
    try:
        pedir("logout", {})  # no dejar sesiones abiertas
    except OSError:
        pass
    return u

def por_sesion(token: str) -> dict | None:
    """Cuenta de la sesión ya abierta en Rino (cookie compartida de casoval.com)."""
    base = os.getenv("RINOCOST_URL", "").rstrip("/")
    if not base or not token or not token.replace("-", "").replace("_", "").isalnum():
        return None
    def leer(ruta):
        with urllib.request.urlopen(urllib.request.Request(f"{base}/api/auth/{ruta}", headers={"Cookie": f"rc_sesion={token}"}), timeout=8) as r:
            return json.loads(r.read())
    try:
        u = leer("yo")
        if u.get("correo_verificado") is not True:
            return None
        u["gratuita"] = leer("apps").get("gratuita")
    except (OSError, ValueError) as e:
        logging.info("Sesión Rino no válida: %s", e)
        return None
    return u
