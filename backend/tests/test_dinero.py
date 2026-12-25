import unittest
from tests.test_api import TestClient, app, os

class D(unittest.TestCase):
    def test_fondo_y_aprobacion(self):
        os.environ["PLAN_INICIAL"] = "profesional"
        with TestClient(app) as c:
            def token(ruta, **d):
                return {"Authorization": "Bearer " + c.post("/api/" + ruta, json={"clave": "12345678", **d}).json()["token"]}
            g = token("registro", nombre="Gerente", empresa="Tres", correo="g@a.bo")
            c.post("/api/equipo", json={"nombre": "Resi", "correo": "r@a.bo", "clave": "12345678", "rol": "residente"}, headers=g)
            r = token("ingreso", correo="r@a.bo")
            c.post("/api/dinero/cuentas", json={"nombre": "Caja", "inicial": "1000"}, headers=g)
            ver = lambda h: c.get("/api/dinero", headers=h).json()
            mov = lambda h, **d: c.post("/api/dinero/movimientos", json={"concepto": "prueba", **d}, headers=h)
            ids = {"cuenta_id": ver(g)["cuentas"][0]["id"], "persona_id": c.get("/api/yo", headers=r).json()["id"]}
            self.assertEqual(mov(g, tipo="entrega", monto="1500", **ids).status_code, 400)
            self.assertEqual(mov(g, tipo="entrega", monto="600", **ids).status_code, 200)
            self.assertEqual(mov(r, tipo="gasto", monto="200").json()["estado"], "pendiente")
            self.assertEqual(ver(r)["fondos"][0]["saldo"], 600)
            mid = ver(g)["movimientos"][0]["id"]
            self.assertEqual(c.post(f"/api/dinero/movimientos/{mid}/aprobar", headers=r).status_code, 403)
            self.assertEqual(c.post(f"/api/dinero/movimientos/{mid}/aprobar", headers=g).status_code, 200)
            self.assertEqual(ver(r)["fondos"][0]["saldo"], 400)
            self.assertEqual(ver(g)["cuentas"][0]["saldo"], 400)
        del os.environ["PLAN_INICIAL"]
