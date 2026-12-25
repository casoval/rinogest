import unittest
from tests.test_api import TestClient, app

class Per(unittest.TestCase):
    def test_jornal_adelanto_y_subcontrato(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "pe@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Seis"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            post = lambda ruta, **d: c.post("/api/" + ruta, json=d, headers=h)
            get = lambda ruta: c.get("/api/" + ruta, headers=h).json()
            post("proyectos", nombre="Obra"); pid = get("proyectos")[0]["id"]
            post("dinero/cuentas", nombre="Caja", inicial="5000"); cta = get("dinero")["cuentas"][0]["id"]
            post("personal/trabajadores", nombre="Juan", cargo="albañil", jornal="150")
            tid = get("personal")["gente"][0]["id"]
            for f in ("2026-12-22", "2026-12-23"):
                self.assertEqual(post("personal/asistencia", trabajador_id=tid, proyecto_id=pid, fecha=f, dias="1").status_code, 200)
            self.assertEqual(post("personal/asistencia", trabajador_id=tid, fecha="2026-12-23", dias="0.5").status_code, 400)
            post("personal/adelantos", trabajador_id=tid, cuenta_id=cta, monto="100")
            adel = get("dinero")["movimientos"][0]["id"]
            r = post("personal/pagos", trabajador_id=tid, cuenta_id=cta, hasta="2026-12-24").json()
            self.assertEqual(r["liquido"], 200)
            self.assertEqual(post(f"dinero/movimientos/{adel}/anular").status_code, 409)
            pago = get("dinero")["movimientos"][0]["id"]
            post(f"dinero/movimientos/{pago}/anular")
            self.assertEqual(get("personal")["gente"][0]["ganado"], 300)
            post("personal/subcontratos", proyecto_id=pid, contratista="Luis", alcance="pintura", monto="1000", retencion_pct="10")
            sid = get("personal")["subcontratos"][0]["id"]
            post("personal/certificados", subcontrato_id=sid, avance="500")
            post("personal/pagos-subcontrato", subcontrato_id=sid, cuenta_id=cta, monto="200")
            self.assertEqual(get("personal")["subcontratos"][0]["saldo"], 250)
            self.assertEqual(get(f"proyectos/{pid}/avance")["gastado"], 800)
