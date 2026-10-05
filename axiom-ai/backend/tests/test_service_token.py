from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_open_without_token_configured(monkeypatch):
    monkeypatch.delenv("AXIOM_SERVICE_TOKEN", raising=False)
    assert client.get("/api/skills/catalogue").status_code == 200


def test_token_required_when_configured(monkeypatch):
    monkeypatch.setenv("AXIOM_SERVICE_TOKEN", "s3cret")
    assert client.get("/api/skills/catalogue").status_code == 401
    assert client.get("/api/skills/catalogue", headers={"X-Service-Token": "wrong"}).status_code == 401
    assert client.get("/api/skills/catalogue", headers={"X-Service-Token": "s3cret"}).status_code == 200
    assert client.post("/api/exam/new").status_code == 401


def test_health_stays_open_for_healthchecks(monkeypatch):
    monkeypatch.setenv("AXIOM_SERVICE_TOKEN", "s3cret")
    assert client.get("/api/health").status_code == 200


def test_every_path_is_guarded_not_only_api(monkeypatch):
    monkeypatch.setenv("AXIOM_SERVICE_TOKEN", "s3cret")
    assert client.get("/v1/assistant/chat").status_code == 401
    assert client.get("/docs").status_code == 401
    assert client.get("/nonexistent").status_code == 401
    assert client.get("/v1/assistant/chat", headers={"X-Service-Token": "s3cret"}).status_code == 404
