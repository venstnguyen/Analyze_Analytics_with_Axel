from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_mandate_validation() -> None:
    with TestClient(app) as client:
        response = client.post("/api/v1/mandates", json={"mandate": "short"})

    assert response.status_code == 422