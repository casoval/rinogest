import unittest
from tests.test_api import TestClient, app

class P(unittest.TestCase):
    def test_planilla_modificatorio_y_cobro(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "pl@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Cinco"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            post = lambda ruta, **d: c.post("/api/" + ruta, json=d, headers=h)
            get = lambda ruta: c.get("/api/" + ruta, headers=h).json()
            post("proyectos", nombre="Obra"); base = f"proyectos/{get('proyectos')[0]['id']}/"
            post(base + "items", descripcion="Muro", unidad="m2", cantidad="100", precio="100")
            item = get(base + "items")[0]["id"]
            post("dinero/cuentas", nombre="Banco", inicial="0")
            cuenta = get("dinero")["cuentas"][0]["id"]
            post(base + "cobros", tipo="anticipo", cuenta_id=cuenta, monto="2000", concepto="Anticipo")
            post("avance", item_id=item, cantidad="120", fecha="2026-12-24", nota="muro")
            emitir = lambda q: post(base + "planillas", fecha="2026-12-24", cantidades={item: q}, anticipo_pct="20", retencion_pct="7")
            self.assertEqual(emitir("110").status_code, 400)  # excede el contrato
            post(base + "modificaciones", item_id=item, cantidad="20", documento="CM 1", fecha="2026-12-24")
            self.assertEqual(emitir("121").status_code, 400)  # excede lo ejecutado
            self.assertEqual(emitir("110").status_code, 200)
            r = get(base + "planillas")
            self.assertEqual((r["planillas"][0]["liquido"], r["anticipo_saldo"], r["contrato_vigente"]), (8230, 0, 12000))
            post(base + "cobros", tipo="cobro", cuenta_id=cuenta, monto="20000", concepto="Pago")
            self.assertGreater(get(base + "planillas")["por_ejecutar_cobrado"], 0)
            self.assertEqual(get("dinero")["cuentas"][0]["saldo"], 22000)
