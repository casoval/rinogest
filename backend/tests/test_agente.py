import unittest
from unittest.mock import patch
from tests.test_api import TestClient, app

class Ag(unittest.TestCase):
    def test_propone_sin_guardar(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "ag@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Siete"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            falso = {"mensaje": "", "acciones": [{"accion": "gasto", "datos": {"monto": 300, "concepto": "vaciado", "proyecto_id": 999999}}, {"accion": "borrar", "datos": {}}]}
            with patch("app.agente.pedir_modelo", return_value=falso):
                r = c.post("/api/agente", json={"texto": "pagué 300"}, headers=h).json()
            self.assertEqual(len(r["acciones"]), 1)
            self.assertEqual(r["acciones"][0]["campos"][2]["valor"], "")  # descarta un id ajeno
            self.assertEqual(c.get("/api/dinero", headers=h).json()["movimientos"], [])

class Gemini(unittest.TestCase):
    def test_lee_la_llamada_a_funcion(self):
        from types import SimpleNamespace as N
        from app.agente import pedir_modelo
        parte = N(function_call=N(args={"mensaje": "", "acciones": []}))
        resp = N(candidates=[N(content=N(parts=[parte]))])
        with patch.dict("os.environ", {"GEMINI_API_KEY": "falsa"}), patch("google.genai.Client") as cliente:
            cliente.return_value.models.generate_content.return_value = resp
            self.assertEqual(pedir_modelo("s", "t"), {"mensaje": "", "acciones": []})
