from tests import test_pedidos as base

class Almacenes(base.T):
    def test_prestamo_y_retorno(self):
        self.api("catalogo/productos", {"nombre": "Taladro", "unidad": "pza", "tipo": "herramienta"})
        pid = [p for p in self.api("catalogo")["productos"] if p["nombre"] == "Taladro"][0]["id"]
        self.api("almacen/almacenes", {"nombre": "Depósito 2"})
        alm = self.api("almacen")["almacenes"][-1]["id"]
        def mover(tipo, n, espera=200, **x):
            self.api("almacen/movimientos", {"tipo": tipo, "producto_id": pid, "almacen_id": alm, "cantidad": n, **x}, espera=espera)
        mover("ingreso", 2, nota="Saldo inicial", total=500)
        mover("consumo", 1, espera=400)
        mover("prestamo", 1, espera=400)
        mover("prestamo", 1, persona="Juan")
        mover("retorno", 2, espera=400, persona="Juan")
        mover("retorno", 1, persona="juan")

    def test_comprobante_completo_o_nada(self):
        self.api("catalogo/productos", {"nombre": "Cemento", "unidad": "bolsa"})
        pid = [p for p in self.api("catalogo")["productos"] if p["nombre"] == "Cemento"][0]["id"]
        self.api("almacen/almacenes", {"nombre": "Depósito 3"})
        alm = self.api("almacen")["almacenes"][-1]["id"]
        def nota(clase, motivo, *cant, espera=200, **x):
            return self.api("almacen/comprobantes", {"clase": clase, "motivo": motivo, "fecha": "2026-01-10", "almacen_id": alm,
                "lineas": [{"producto_id": pid, "cantidad": n} for n in cant], **x}, espera=espera)
        nota("entrada", "ingreso", 10, observaciones="Saldo inicial")
        nota("salida", "baja", 6, 6, persona="Ana", espera=400)
        self.assertEqual(len(self.api("almacen/comprobantes")), 1)
        c = nota("salida", "baja", 4, 3, persona="Ana")
        self.assertEqual(c["codigo"], "NS-000001")
        self.api(f"almacen/comprobantes/{c['id']}/anular", {"motivo": "Error"})
        self.assertTrue(self.api("almacen/comprobantes")[0]["anulado"])
