from unittest.mock import patch
from tests import test_pedidos as base

class Plataforma(base.T):
    def test_solo_admin(self):
        from app import cuenta_rino
        with patch.object(cuenta_rino, "por_sesion", return_value={"admin": False}):
            self.api("plataforma/empresas", espera=403)
        with patch.object(cuenta_rino, "por_sesion", return_value={"admin": True}):
            self.assertTrue(self.api("plataforma/empresas"))
