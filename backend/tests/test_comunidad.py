from fastapi.testclient import TestClient
from app.main import app

def test_participar_exige_sesion_rino(monkeypatch):
    monkeypatch.setenv("RINOCOST_URL", "http://127.0.0.1:1")
    c = TestClient(app)
    r = c.post("/api/registro", json={"empresa": "Com", "nombre": "Ana", "correo": "com@x.com", "clave": "12345678"})
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    assert c.post("/api/comunidad/1/llevar").status_code == 409
    assert c.get("/api/comunidad").status_code == 502
