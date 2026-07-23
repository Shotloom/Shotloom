from fastapi.testclient import TestClient
from shotloom_api.main import TOKEN, app


def test_health_open() -> None:
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_v1_status_requires_token() -> None:
    with TestClient(app) as client:
        assert client.get("/v1/status").status_code == 401
        resp = client.get("/v1/status", headers={"Authorization": f"Bearer {TOKEN}"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
