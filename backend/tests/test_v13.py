from tests import test_pedidos as base

class V13(base.T):
    def flujo(self, desde=0, entrega=False):
        self.api("pedidos/flujo", {"aprobaciones": [{"rol": "gerente", "desde": desde}], "entrega": entrega,
                                   "comprador": "comprador", "receptor": "almacenero"}, m="PUT")

    def test_umbral_por_gasto_real(self):
        self.flujo(5000)
        self.comprar(self.pedir(precio=10), total=9000, espera=409)

    def test_rechazo_tras_recibir(self):
        self.flujo()
        p = self.pedir()
        self.api(f"pedidos/{p}/decidir/aprobar", {})
        self.comprar(p); self.recibir(p, 10)
        mid = [m for m in self.api("dinero")["movimientos"] if m["estado"] == "pendiente"][0]["id"]
        self.api(f"dinero/movimientos/{mid}/rechazar", {}, espera=409)
        self.api(f"pedidos/{p}/decidir/anular_recepcion", {"nota": "Error"})
        self.api(f"dinero/movimientos/{mid}/rechazar", {})
        self.assertEqual(self.stock(), [])

    def test_por_devolver(self):
        self.flujo(entrega=True)
        p = self.pedir()
        self.api(f"pedidos/{p}/decidir/aprobar", {})
        quien = [x for x in self.api("equipo") if x["rol"] == "comprador"][0]["id"]
        self.api(f"pedidos/{p}/entregar", {"cuenta_id": self.cta, "persona_id": quien, "monto": 500}, rol="administrador")
        self.api(f"pedidos/{p}/decidir/anular", {"nota": "No va"}, rol="residente")
        self.assertIn("500.00", self.ver(p)["aviso"])
