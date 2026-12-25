import unittest
from tests.test_api import TestClient, app

class Cat(unittest.TestCase):
    def test_obra_categoria_y_producto(self):
        with TestClient(app) as c:
            t = c.post("/api/registro", json={"correo": "ca@a.bo", "clave": "12345678", "nombre": "Ana", "empresa": "Nueve"}).json()["token"]
            h = {"Authorization": "Bearer " + t}
            post = lambda ruta, **d: c.post("/api/catalogo" + ruta, json=d, headers=h)
            get = lambda ruta="": c.get("/api/catalogo" + ruta, headers=h).json()
            self.assertEqual(post("/obras", nombre="Puente", cliente="Alcaldía").status_code, 200)
            self.assertEqual(get("/obras")[0]["cliente"], "Alcaldía")
            post("/categorias", nombre="Cementos"); cid = get()["categorias"][0]["id"]
            post("/productos", nombre="Cemento", unidad="bolsa", categoria_id=cid, minimo="10")
            p = get()["productos"][0]
            self.assertEqual((p["categoria"], p["bajo"]), ("Cementos", True))
            self.assertEqual(c.delete(f"/api/catalogo/categorias/{cid}", headers=h).status_code, 409)
            self.assertEqual(c.delete(f"/api/catalogo/productos/{p['id']}", headers=h).status_code, 200)
