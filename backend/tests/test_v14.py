from tests import test_pedidos as base

class V14(base.T):
    def mov(self, tipo, cantidad, **k):
        ids = self.api("almacen")
        cat = self.api("catalogo")
        return self.api("almacen/movimientos", {"tipo": tipo, "cantidad": cantidad, "almacen_id": ids["almacenes"][0]["id"],
                                                "producto_id": cat["productos"][0]["id"], **k})

    def test_credito_devolucion_conteo(self):
        if not self.api("almacen")["almacenes"]:
            self.api("almacen/almacenes", {"nombre": "Central"})
        if not self.api("catalogo")["productos"]:
            self.api("almacen/productos", {"nombre": "Cemento", "unidad": "bolsa"})
        obra = self.api("proyectos")[0]["id"]
        self.mov("credito", 10, total=600, acreedor="Ferretería", vence="2027-01-31")
        self.assertEqual(self.api("dinero")["deudas"][-1]["saldo"], 600)
        self.mov("consumo", 4, proyecto_id=obra)
        self.mov("devolucion", 1, proyecto_id=obra)
        self.assertEqual(self.api(f"proyectos/{obra}/avance")["gastado"], 180)
        self.mov("conteo", 5, nota="Conteo de fin de año")
        self.assertEqual(self.stock(), [(5.0, 300.0)])
