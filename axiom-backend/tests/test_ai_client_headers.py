from app.core import ai_client
from app.core.config import settings


def test_service_token_header_sent_only_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "ai_service_token", "")
    assert ai_client._headers() == {}
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")
    assert ai_client._headers() == {"X-Service-Token": "s3cret"}
