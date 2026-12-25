import base64, io, os, pathlib, tempfile, unittest
os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp())
from fastapi.testclient import TestClient
from openpyxl import Workbook
from app.main import app

MUESTRA = (pathlib.Path(__file__).parent / "datos" / "muestra_rinocost.xlsx").read_bytes()
b64 = lambda x: base64.b64encode(x).decode()

class T(unittest.TestCase):
    def setUp(self):
        os.environ["PLAN_INICIAL"] = "empresa"
        self.c = TestClient(app); self.c.__enter__()
        self.correo = f"g{id(self)}@a.bo"
        self.g = self.alta(self.correo)

    def tearDown(self):
        self.c.__exit__(None, None, None); os.environ.pop("PLAN_INICIAL")

    def alta(self, correo):
        t = self.c.post("/api/registro", json={"nombre": "Ana", "empresa": "Demo", "correo": correo, "clave": "12345678"}).json()["token"]
        return {"Authorization": "Bearer " + t}

    def api(self, ruta, d=None, m=None, h=None, espera=200):
        r = self.c.request(m or ("POST" if d is not None else "GET"), "/api/" + ruta, json=d, headers=h or self.g)
        self.assertEqual(r.status_code, espera, (ruta, r.text))
        return r.json()

    def persona(self, rol, obras=()):
        correo = f"{rol}{id(self)}@a.bo"
        self.api("equipo", {"nombre": rol, "correo": correo, "clave": "12345678", "rol": rol, "obras": list(obras)})
        t = self.api("ingreso", {"correo": correo, "clave": "12345678"})["token"]
        uid = [x["id"] for x in self.api("equipo") if x["correo"] == correo][0]
        return uid, {"Authorization": "Bearer " + t}

    def obra(self, nombre="Obra"):
        self.api("catalogo/obras", {"nombre": nombre})
        return self.api("catalogo/obras")[-1]["id"]

    def test_importar_rinocost(self):
        p = self.obra()
        v = self.api(f"proyectos/{p}/importar", {"data": b64(MUESTRA)})
        self.assertEqual((v["items"], v["con_costo"], v["sin_precio"]), (3, 1, 1))
        self.assertEqual(self.api(f"proyectos/{p}/items"), [])  # la vista previa no guarda
        self.api(f"proyectos/{p}/importar", {"data": b64(MUESTRA), "confirmar": True})
        muro = self.api(f"proyectos/{p}/items")[0]
        self.assertEqual((muro["precio"], muro["modulo"]), (113.66, "M01 - OBRA GRUESA"))
        self.assertAlmostEqual(muro["costo"], 91.1195, places=3)  # sin gastos generales, utilidad ni IT
        self.api(f"proyectos/{p}/importar", {"data": b64(MUESTRA), "confirmar": True}, espera=409)
        self.api(f"proyectos/{p}/importar", {"data": b64(MUESTRA), "confirmar": True, "reemplazar": True})
        self.assertEqual(len(self.api(f"proyectos/{p}/items")), 3)

    def test_importar_planilla_propia_y_gasto_contra_costo(self):
        p = self.obra(); w = Workbook(); h = w.active
        h.append(["Descripción", "Unidad", "Cantidad", "Precio unitario", "Costo"])
        h.append(["Muro", "m2", "1.000,50", "100", 60])
        h.append(["Mala", "m2", "abc", 1, 1])
        b = io.BytesIO(); w.save(b)
        v = self.api(f"proyectos/{p}/importar", {"data": b64(b.getvalue()), "confirmar": True})
        self.assertEqual((v["items"], v["costo"], len(v["omitidas"])), (1, 60030.0, 1))
        a = self.api(f"proyectos/{p}/avance")
        self.assertEqual(a["base"], "costo")
        self.api(f"proyectos/{p}/importar", {"data": b64(b"no es excel")}, espera=400)

    def test_permisos_por_obra_y_usuarios(self):
        a, b = self.obra("Obra A"), self.obra("Obra B")
        uid, r = self.persona("residente", [a])
        self.assertEqual([x["id"] for x in self.api("catalogo/obras", h=r)], [a])
        self.api(f"proyectos/{b}/items", h=r, espera=404)
        self.api("equipo", h=r, espera=403)
        _, k = self.persona("contratista")
        self.assertEqual(self.api("proyectos", h=k), [])
        self.api("finanzas", h=k, espera=403)
        self.api("finanzas/proveedores", {"nombre": "Falso"}, h=k, espera=403)
        self.api(f"equipo/{uid}", {"nombre": "Resi", "rol": "residente", "activo": False, "obras": [a]}, m="PUT")
        self.api("yo", h=r, espera=401)
        self.api("ingreso", {"correo": f"residente{id(self)}@a.bo", "clave": "12345678"}, espera=401)

    def test_sesion_y_clave(self):
        self.api("mi-clave", {"actual": "mala", "nueva": "abcdefgh"}, espera=400)
        self.api("mi-clave", {"actual": "12345678", "nueva": "abcdefgh"})
        self.api("salir", {})
        self.api("yo", espera=401)
        for _ in range(8):
            self.api("ingreso", {"correo": self.correo, "clave": "incorrecta"}, espera=401)
        self.api("ingreso", {"correo": self.correo, "clave": "abcdefgh"}, espera=429)

    def test_anulaciones_y_asistencia(self):
        p = self.obra(); self.api("dinero/cuentas", {"nombre": "Caja", "inicial": 1000})
        cta = self.api("dinero")["cuentas"][0]["id"]
        uid, r = self.persona("residente", [p])
        e = self.api("dinero/movimientos", {"tipo": "entrega", "monto": 600, "concepto": "fondo", "cuenta_id": cta, "persona_id": uid})
        x = self.api("dinero/movimientos", {"tipo": "gasto", "monto": 500, "concepto": "gasto"}, h=r)
        self.api(f"dinero/movimientos/{x['id']}/aprobar", {})
        self.api(f"dinero/movimientos/{e['id']}/anular", {}, espera=409)
        self.api(f"proyectos/{p}/cobros", {"tipo": "cobro", "cuenta_id": cta, "monto": 2000, "concepto": "cobro"})
        self.api("dinero/movimientos", {"tipo": "gasto", "monto": 2300, "concepto": "grande", "cuenta_id": cta})
        cobro = [m for m in self.api("dinero")["movimientos"] if m["tipo"] == "cobro"][0]
        self.api(f"dinero/movimientos/{cobro['id']}/anular", {}, espera=409)
        self.api("personal/trabajadores", {"nombre": "Juan", "cargo": "Peon", "jornal": 150})
        t = self.api("personal")["gente"][0]["id"]
        d = {"trabajador_id": t, "proyecto_id": p, "fecha": "2999-01-01", "dias": 1}
        self.api("personal/asistencia", d, espera=400)
        self.api("personal/asistencia", {**d, "fecha": "2026-01-05"})
        aid = self.api("personal")["gente"][0]["asistencias"][0]["id"]
        self.api(f"personal/asistencia/{aid}", m="DELETE")
        self.assertEqual(self.api("personal")["gente"][0]["ganado"], 0)
