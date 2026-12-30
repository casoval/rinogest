from fastapi.testclient import TestClient
from app import vinculo
from app.main import app

def test_importar_copia_sin_repetir(monkeypatch):
    monkeypatch.setattr(vinculo, "leer", lambda pedido, ruta: [{"id": 1, "nombre": "Cemento IP-30", "unidad": "bls", "tipo": next(iter(vinculo.TIPOS)), "codigo": "C1"}])
    c = TestClient(app)
    r = c.post("/api/registro", json={"empresa": "Bib", "nombre": "Ana", "correo": "bib@x.com", "clave": "12345678"})
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    assert c.post("/api/rinocost/importar/5").json() == {"nuevos": 1}
    assert c.post("/api/rinocost/importar/5").json() == {"nuevos": 0}
    assert c.get("/api/rinocost/insumos").json() == []
