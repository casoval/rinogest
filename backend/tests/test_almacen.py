import unittest
from tests.test_api import TestClient, app

class A(unittest.TestCase):
    def test_compra_consumo_y_avance(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "al@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Cuatro"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            post = lambda ruta, **d: c.post("/api/" + ruta, json=d, headers=h)
            get = lambda ruta: c.get("/api/" + ruta, headers=h).json()
            post("proyectos", nombre="Obra")
            pid = get("proyectos")[0]["id"]
            post(f"proyectos/{pid}/items", descripcion="Muro", unidad="m2", cantidad="100", precio="100")
            post("almacen/almacenes", nombre="Central")
            post("almacen/productos", nombre="Cemento", unidad="bolsa")
            x = get("almacen")
            ids = {"almacen_id": x["almacenes"][0]["id"], "producto_id": x["productos"][0]["id"]}
            item = x["items"][0]["id"]
            post("dinero/cuentas", nombre="Caja", inicial="1000")
            cuenta = get("dinero")["cuentas"][0]["id"]
            mov = lambda tipo, q, **d: post("almacen/movimientos", tipo=tipo, cantidad=q, **ids, **d)
            self.assertEqual(mov("compra", "10", total="500", cuenta_id=cuenta).status_code, 200)
            self.assertEqual(mov("consumo", "11", item_id=item).status_code, 400)
            self.assertEqual(mov("consumo", "4", item_id=item).status_code, 200)
            self.assertEqual(post("avance", item_id=item, cantidad="40", fecha="2026-12-24", nota="muro").status_code, 200)
            a = get(f"proyectos/{pid}/avance")
            self.assertEqual((a["fisico"], a["gastado"], a["financiero"]), (40, 200, 2))
            self.assertEqual(get("dinero")["cuentas"][0]["saldo"], 500)
            gid = get("dinero")["movimientos"][0]["id"]
            self.assertEqual(post(f"dinero/movimientos/{gid}/anular").status_code, 409)
