from unittest.mock import patch
from tests import test_pedidos as base

class Vinculo(base.T):
    def test_biblioteca_comun(self):
        from app import vinculo
        r = {"id": 1, "nombre": "Cemento RC", "unidad": "kg", "tipo": "material"}
        leer = lambda pedido, ruta: [{"id": 9, "nombre": "Mi biblioteca"}] if not ruta else [dict(r)]
        with patch.object(vinculo, "leer", leer):
            self.api("rinocost/vinculos/9", {})
            cid = self.api("rinocost/catalogo")[0]["id"]
            pid = self.api(f"rinocost/catalogo/{cid}/usar", {})["producto_id"]
            self.assertEqual(self.api("rinocost/catalogo"), [])
            r["nombre"] = "Cemento IP30"
            self.api("rinocost/sincronizar", {})
            self.assertIn("Cemento IP30", [p["nombre"] for p in self.api("catalogo")["productos"] if p["id"] == pid])
