import os, tempfile, unittest
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp()
from fastapi.testclient import TestClient
from app.main import app

class T(unittest.TestCase):
    def test_topes_y_aislamiento(self):
        with TestClient(app) as c:
            def alta(x):
                t = c.post("/api/registro", json={"nombre": "Ana", "empresa": x, "correo": f"{x}@a.bo", "clave": "12345678"}).json()["token"]
                return {"Authorization": "Bearer " + t}
            a, b = alta("uno"), alta("dos")
            self.assertEqual(c.post("/api/proyectos", json={"nombre": "Obra"}, headers=a).status_code, 200)
            self.assertEqual(c.post("/api/proyectos", json={"nombre": "Otra"}, headers=a).status_code, 403)
            pid = c.get("/api/proyectos", headers=a).json()[0]["id"]
            self.assertEqual(c.get(f"/api/proyectos/{pid}/items", headers=b).status_code, 404)
            self.assertEqual(c.get("/api/proyectos", headers=b).json(), [])
            self.assertEqual(c.get("/api/proyectos").status_code, 401)
