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
