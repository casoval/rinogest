from unittest.mock import patch
from tests import test_pedidos as base

class CuentaRino(base.T):
    def test_primera_entrada(self):
        from app import cuenta_rino
        d = {"correo": "nueva@ejemplo.com", "clave": "clave-rino-123"}
        with patch.object(cuenta_rino, "consultar", return_value={"nombre": "Ana", "gratuita": "rinocost"}):
            self.api("ingreso", d, espera=403)
        with patch.object(cuenta_rino, "consultar", return_value={"nombre": "Ana", "gratuita": "rinogest"}):
            self.api("ingreso", d)
        with patch.object(cuenta_rino, "consultar", return_value=None):
            self.api("ingreso", d, espera=401)

    def test_sesion_compartida(self):
        from app import cuenta_rino
        with patch.object(cuenta_rino, "por_sesion", return_value=None):
            self.api("ingreso-unico", {}, espera=401)
        with patch.object(cuenta_rino, "por_sesion", return_value={"correo": "luis@ejemplo.com", "nombre": "Luis", "gratuita": "rinogest"}):
            self.api("ingreso-unico", {})
