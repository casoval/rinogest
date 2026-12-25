import unittest
from tests.test_api import TestClient, app

class Fin(unittest.TestCase):
    def test_detalle_foto_y_borrado(self):
        with TestClient(app) as c:
            def token(correo, emp):
                return {"Authorization": "Bearer " + c.post("/api/registro", json={"correo": correo, "clave": "12345678", "nombre": "Ana", "empresa": emp}).json()["token"]}
            h, otro = token("fi@a.bo", "Diez"), token("fi2@a.bo", "Once")
            post = lambda ruta, **d: c.post("/api/" + ruta, json=d, headers=h)
            post("finanzas/categorias", nombre="Transporte")
            cat = c.get("/api/finanzas", headers=h).json()["categorias"][0]["id"]
            mid = post("dinero/movimientos", tipo="gasto", monto="50", concepto="flete").json()["id"]
            self.assertEqual(c.put(f"/api/finanzas/detalle/{mid}", json={"categoria_id": cat}, headers=h).status_code, 200)
            self.assertEqual(c.put(f"/api/finanzas/foto/{mid}", json={"data": "data:image/jpeg;base64,AAAA"}, headers=h).status_code, 200)
            self.assertEqual(c.get(f"/api/finanzas/foto/{mid}", headers=otro).status_code, 404)
            self.assertEqual(c.delete(f"/api/finanzas/categorias/{cat}", headers=h).status_code, 409)
