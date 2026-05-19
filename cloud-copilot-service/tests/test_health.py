from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json().get("status") == "ok"


def test_liveness():
    assert client.get("/live").status_code == 200


def test_readiness():
    assert client.get("/ready").status_code == 200
