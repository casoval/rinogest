import unittest
from tests.test_api import TestClient, app

class Pan(unittest.TestCase):
    def test_proyeccion_flujo_y_vencimiento(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "pa@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Ocho"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            post = lambda ruta, **d: c.post("/api/" + ruta, json=d, headers=h)
            get = lambda ruta: c.get("/api/" + ruta, headers=h).json()
            post("proyectos", nombre="Obra"); pid = get("proyectos")[0]["id"]
            post(f"proyectos/{pid}/items", descripcion="Muro", unidad="m2", cantidad="100", precio="100")
            item = get(f"proyectos/{pid}/items")[0]["id"]
            post("dinero/cuentas", nombre="Caja", inicial="10000"); cta = get("dinero")["cuentas"][0]["id"]
            post("dinero/movimientos", tipo="gasto", monto="6000", concepto="compra", cuenta_id=cta, proyecto_id=pid)
            post("avance", item_id=item, cantidad="40", fecha="2026-12-24", nota="muro")
            post("panel/vencimientos", concepto="Boleta", fecha="2027-01-10")
            r = get("panel")
            o = r["obras"][0]
            self.assertEqual((o["final"], o["margen"], o["semaforo"]), (15000, -5000, "Atender"))
            self.assertEqual(r["flujo"]["disponible"], 4000)
            self.assertEqual(len(r["vencimientos"]), 1)
