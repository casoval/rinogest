import os, tempfile, unittest
os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mktemp())
from fastapi.testclient import TestClient
from app.main import app

class T(unittest.TestCase):
    def setUp(self):
        os.environ["PLAN_INICIAL"] = "empresa"
        self.c = TestClient(app); self.c.__enter__()
        self.g = self.token("registro", {"nombre": "Gere", "empresa": "Demo", "correo": f"g{id(self)}@p.bo", "clave": "12345678"})
        self.api("catalogo/obras", {"nombre": "Obra"})
        self.obra = self.api("catalogo/obras")[0]["id"]
        self.api("dinero/cuentas", {"nombre": "Caja", "inicial": 10000})
        self.cta = self.api("dinero")["cuentas"][0]["id"]
        self.api("almacen/almacenes", {"nombre": "Central"})
        self.alm = self.api("almacen")["almacenes"][0]["id"]
        self.u = {}
        for rol in ("residente", "administrador", "comprador", "almacenero"):
            correo = f"{rol}{id(self)}@p.bo"
            self.api("equipo", {"nombre": rol, "correo": correo, "clave": "12345678", "rol": rol, "obras": [self.obra]})
            self.u[rol] = self.token("ingreso", {"correo": correo, "clave": "12345678"})

    def tearDown(self):
        self.c.__exit__(None, None, None); os.environ.pop("PLAN_INICIAL")

    def token(self, ruta, d):
        return {"Authorization": "Bearer " + self.c.post("/api/" + ruta, json=d).json()["token"]}

    def api(self, ruta, d=None, m=None, rol=None, espera=200):
        r = self.c.request(m or ("POST" if d is not None else "GET"), "/api/" + ruta, json=d, headers=self.u[rol] if rol else self.g)
        self.assertEqual(r.status_code, espera, (ruta, r.text))
        return r.json()

    def pedir(self, urgente=False, precio=50, rol="residente"):
        return self.api("pedidos", {"proyecto_id": self.obra, "nota": "Para muros", "urgente": urgente,
                                    "lineas": [{"nombre": "Cemento", "unidad": "bolsa", "cantidad": 10, "precio": precio}]}, rol=rol)["id"]

    def ver(self, pid, rol=None):
        return [p for p in self.api("pedidos", rol=rol)["pedidos"] if p["id"] == pid][0]

    def comprar(self, pid, cant=10, total=500, rol="comprador", espera=200):
        linea = self.ver(pid)["lineas"][0]["id"]
        self.api(f"pedidos/{pid}/comprar", {"items": [{"linea_id": linea, "cantidad": cant, "total": total}]}, rol=rol, espera=espera)

    def recibir(self, pid, cant, espera=200):
        linea = self.ver(pid)["lineas"][0]["id"]
        self.api(f"pedidos/{pid}/recibir", {"almacen_id": self.alm, "items": [{"linea_id": linea, "cantidad": cant}]}, rol="almacenero", espera=espera)

    def stock(self):
        return [(x["cantidad"], x["valor"]) for x in self.api("almacen")["stock"]]

    def test_recorrido_completo(self):
        pid = self.pedir()
        self.assertEqual(self.ver(pid)["estado"], "aprobacion")
        self.comprar(pid, espera=409)  # sin aprobar
        self.api(f"pedidos/{pid}/decidir/aprobar", {}, rol="residente", espera=409)
        self.api(f"pedidos/{pid}/decidir/aprobar", {})
        comprador = [x for x in self.api("equipo") if x["rol"] == "comprador"][0]["id"]
        self.api(f"pedidos/{pid}/entregar", {"cuenta_id": self.cta, "persona_id": comprador, "monto": 600}, rol="administrador")
        self.comprar(pid, total=600, espera=409)  # más de 10 % sobre lo aprobado
        self.comprar(pid)
        self.assertEqual((self.ver(pid)["estado"], self.stock()), ("recepcion", []))  # aún no llegó
        self.recibir(pid, 3); self.recibir(pid, 8, espera=400); self.recibir(pid, 7)
        self.assertEqual((self.ver(pid)["estado"], self.stock()), ("completado", [(10.0, 500.0)]))
        self.assertIsNone(self.ver(pid, "almacenero")["gastado"])
        self.assertNotIn("Bs", str(self.ver(pid, "almacenero")["historial"]))

    def test_gasto_rechazado_vuelve_a_compra(self):
        pid = self.pedir()
        self.api(f"pedidos/{pid}/decidir/aprobar", {}); self.api(f"pedidos/{pid}/decidir/sin_entrega", {})
        self.comprar(pid)
        gasto = [m for m in self.api("dinero")["movimientos"] if m["tipo"] == "gasto"][0]["id"]
        self.api(f"dinero/movimientos/{gasto}/rechazar", {})
        self.assertEqual(self.ver(pid)["estado"], "compra")
        self.recibir(pid, 1, espera=409)

    def test_observar_montos_y_urgente(self):
        base = {"entrega": False, "comprador": "comprador", "receptor": "almacenero"}
        self.api("pedidos/flujo", {**base, "aprobaciones": [{"rol": "administrador", "desde": 0}, {"rol": "gerente", "desde": 1000}]}, m="PUT")
        chico = self.pedir()
        self.api(f"pedidos/{chico}/decidir/aprobar", {}, rol="administrador")
        self.assertEqual(self.ver(chico)["estado"], "compra")
        grande = self.pedir(precio=200)
        self.api(f"pedidos/{grande}/decidir/aprobar", {}, rol="administrador")
        self.assertEqual((self.ver(grande)["estado"], self.ver(grande)["paso"]), ("aprobacion", "Aprueba: gerente"))
        self.api(f"pedidos/{grande}/decidir/observar", {}, espera=400)
        self.api(f"pedidos/{grande}/decidir/observar", {"nota": "Muy caro"})
        self.api(f"pedidos/{grande}", {"proyecto_id": self.obra, "nota": "Corregido", "lineas": [{"nombre": "Cemento", "unidad": "bolsa", "cantidad": 5, "precio": 50}]}, m="PUT", rol="residente")
        self.assertEqual(self.ver(grande)["paso"], "Aprueba: administrador")
        urgente = self.pedir(urgente=True)
        self.comprar(urgente); self.recibir(urgente, 10)
        self.assertEqual(self.ver(urgente)["estado"], "regularizar")
        self.api(f"pedidos/{urgente}/decidir/aprobar", {}, rol="administrador")
        self.assertEqual(self.ver(urgente)["estado"], "completado")

    def test_exigir_pedido_y_cambio_de_flujo(self):
        pid = self.pedir()
        self.api("pedidos/flujo", {"aprobaciones": [], "entrega": False, "comprador": "comprador", "receptor": "almacenero", "exigir": True}, m="PUT")
        self.assertEqual(self.ver(pid)["estado"], "aprobacion")  # el que estaba en curso no cambia
        self.assertEqual(self.ver(self.pedir())["estado"], "compra")
        prod = self.ver(pid)["lineas"][0]["producto_id"]
        self.api("almacen/movimientos", {"tipo": "compra", "producto_id": prod, "almacen_id": self.alm, "cantidad": 1, "total": 1}, rol="comprador", espera=409)
        self.api(f"catalogo/productos/{prod}", m="DELETE", espera=409)
