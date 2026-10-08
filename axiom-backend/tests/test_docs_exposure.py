"""Документация API не должна быть открыта по умолчанию (technical-debt.md, H2)."""
from app.main import docs_kwargs


async def test_docs_and_schema_are_closed_by_default(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert (await client.get(path)).status_code == 404, path


async def test_health_stays_open_for_probes(client):
    resp = await client.get("/health")
    assert resp.status_code == 200 and resp.json() == {"status": "ok"}


def test_docs_urls_follow_the_flag():
    assert docs_kwargs(False) == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert docs_kwargs(True) == {}
