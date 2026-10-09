"""/health — готовность backend (technical-debt.md, L5): по нему ждут CI, стенд для коллег и мониторинг."""
import asyncio

import pytest

import app.main as main


async def test_healthy_when_db_and_redis_answer(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "redis": "ok"}


def _broken(message="secret-host:6379 refused"):
    async def check():
        raise ConnectionError(message)
    return check


@pytest.mark.parametrize("broken", ["db", "redis"])
async def test_unavailable_dependency_gives_503_without_details(client, monkeypatch, broken):
    checks = dict(main.HEALTH_CHECKS)
    checks[broken] = _broken()
    monkeypatch.setattr(main, "HEALTH_CHECKS", checks)

    resp = await client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded" and body[broken] == "fail"
    assert all(v == "ok" for k, v in body.items() if k not in ("status", broken))
    assert "secret-host" not in resp.text  # адрес и текст ошибки наружу не уходят


async def test_hanging_dependency_times_out_instead_of_hanging_the_probe(client, monkeypatch):
    async def hang():
        await asyncio.sleep(10)
    monkeypatch.setattr(main, "HEALTH_CHECKS", {**main.HEALTH_CHECKS, "redis": hang})
    monkeypatch.setattr(main, "HEALTH_CHECK_TIMEOUT_SECONDS", 0.05)

    resp = await asyncio.wait_for(client.get("/health"), 2)
    assert resp.status_code == 503 and resp.json()["redis"] == "fail"
