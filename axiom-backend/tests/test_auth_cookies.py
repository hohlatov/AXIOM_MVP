"""
Сессия в httpOnly-cookie (docs/security/session-cookies.md, technical-debt.md H4): атрибуты cookie, защита от CSRF,
обновление и выход. Заголовок Authorization: Bearer остаётся рабочим для скриптов и прежних тестов.
"""
import pytest

from app.core.config import settings

FRONT = "http://localhost:3000"  # FRONTEND_URL в tests/conftest.py
CSRF = {"X-Requested-With": "axiom"}
PASSWORD = "testpassword123"


async def register_and_login(client, email="cookie@example.com"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    return await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})


def set_cookies(resp):
    """{имя: полная строка Set-Cookie} — по нижнему регистру, чтобы проверять атрибуты."""
    return {h.split("=", 1)[0]: h.lower() for h in resp.headers.get_list("set-cookie")}


# --- что ставит вход --------------------------------------------------------------------------------


async def test_login_sets_httponly_session_cookies(client):
    resp = await register_and_login(client)
    assert resp.status_code == 200
    cookies = set_cookies(resp)

    access = cookies["axiom_access"]
    assert "httponly" in access and "samesite=lax" in access and "path=/;" in access + ";"
    assert f"max-age={settings.access_token_expire_minutes * 60}" in access

    refresh = cookies["axiom_refresh"]
    assert "httponly" in refresh and "samesite=lax" in refresh and "path=/api/v1/auth" in refresh  # уходит только на auth-эндпоинты
    assert f"max-age={settings.refresh_token_expire_days * 86400}" in refresh

    marker = cookies["axiom_session"]
    assert "httponly" not in marker  # маркер читает фронтенд: по нему решает, пробовать ли refresh
    assert marker.startswith("axiom_session=1")


async def test_secure_flag_follows_frontend_scheme(client, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://axiom.example.com")
    resp = await register_and_login(client, "secure@example.com")
    assert all("secure" in v for v in set_cookies(resp).values())


async def test_secure_flag_can_be_forced_off_or_on(client, monkeypatch):
    monkeypatch.setattr(settings, "cookie_secure", True)
    resp = await register_and_login(client, "forced@example.com")
    assert all("secure" in v for v in set_cookies(resp).values())


async def test_login_body_still_has_tokens_for_scripts(client):
    body = (await register_and_login(client, "body@example.com")).json()
    assert body["access_token"] and body["refresh_token"]


async def test_failed_login_sets_no_cookies(client):
    resp = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword1"})
    assert resp.status_code == 401 and not resp.headers.get_list("set-cookie")


# --- что даёт cookie ----------------------------------------------------------------------------------


async def test_cookie_alone_authenticates_reads(client):
    await register_and_login(client)
    me = await client.get("/api/v1/auth/me")  # без заголовка Authorization: сессию несёт cookie клиента
    assert me.status_code == 200 and me.json()["email"] == "cookie@example.com"


async def test_garbage_cookie_is_401(client):
    client.cookies.set("axiom_access", "not-a-jwt")
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_refresh_token_in_the_access_cookie_is_rejected(client):
    tokens = (await register_and_login(client, "swap@example.com")).json()
    client.cookies.clear()
    client.cookies.set("axiom_access", tokens["refresh_token"])  # токен другого типа
    assert (await client.get("/api/v1/auth/me")).status_code == 401


# --- CSRF: изменяющие запросы с cookie --------------------------------------------------------------


async def test_state_changing_request_with_cookie_needs_the_csrf_header(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/feedback", json={"message": "тест"})
    assert resp.status_code == 403 and "CSRF" in resp.json()["detail"]


async def test_state_changing_request_with_cookie_and_header_is_ok(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/feedback", json={"message": "тест"}, headers=CSRF)
    assert resp.status_code == 201


async def test_header_with_foreign_origin_is_rejected(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/feedback", json={"message": "тест"}, headers={**CSRF, "Origin": "https://evil.example"})
    assert resp.status_code == 403 and "Origin" in resp.json()["detail"]


async def test_header_with_own_origin_is_ok(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/feedback", json={"message": "тест"}, headers={**CSRF, "Origin": FRONT})
    assert resp.status_code == 201


async def test_wrong_csrf_header_value_is_rejected(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/feedback", json={"message": "тест"}, headers={"X-Requested-With": "XMLHttpRequest"})
    assert resp.status_code == 403


async def test_reads_with_cookie_do_not_need_the_header(client):
    await register_and_login(client)
    assert (await client.get("/api/v1/path")).status_code == 200


async def test_bearer_needs_no_csrf_header_even_with_cookies_present(client):
    tokens = (await register_and_login(client)).json()
    client.cookies.clear()
    resp = await client.post("/api/v1/feedback", json={"message": "тест"}, headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert resp.status_code == 201


async def test_bearer_wins_over_cookie(client):
    first = (await register_and_login(client, "first@example.com")).json()
    await register_and_login(client, "second@example.com")  # теперь в cookie клиента — второй ученик
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert me.json()["email"] == "first@example.com"


# --- обновление и выход ---------------------------------------------------------------------------------


async def test_refresh_by_cookie_gives_a_new_access_cookie(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert resp.status_code == 200
    assert "axiom_access" in set_cookies(resp)
    assert "axiom_refresh" not in set_cookies(resp)  # refresh-cookie остаётся прежней


async def test_refresh_by_cookie_needs_the_csrf_header(client):
    await register_and_login(client)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 403


async def test_refresh_with_body_still_works_without_cookies(client):
    tokens = (await register_and_login(client)).json()
    client.cookies.clear()
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200 and resp.json()["access_token"]


async def test_failed_cookie_refresh_clears_the_session_cookies(client):
    client.cookies.set("axiom_refresh", "garbage", path="/api/v1/auth")
    resp = await client.post("/api/v1/auth/refresh", headers=CSRF)
    assert resp.status_code == 401
    cleared = set_cookies(resp)
    assert {"axiom_access", "axiom_refresh", "axiom_session"} <= set(cleared)
    assert all("max-age=0" in v for v in cleared.values())  # фронтенд перестаёт пробовать обновление


async def test_refresh_without_any_token_is_401(client):
    assert (await client.post("/api/v1/auth/refresh", headers=CSRF)).status_code == 401


async def test_logout_clears_cookies_and_ends_the_session(client):
    await register_and_login(client)
    resp = await client.post("/api/v1/auth/logout", headers=CSRF)
    assert resp.status_code == 204
    cleared = set_cookies(resp)
    assert {"axiom_access", "axiom_refresh", "axiom_session"} <= set(cleared)
    assert all("max-age=0" in v for v in cleared.values())
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_logout_with_cookie_but_without_csrf_header_is_rejected(client):
    await register_and_login(client)
    assert (await client.post("/api/v1/auth/logout")).status_code == 403  # иначе чужой сайт разлогинивал бы ученика


async def test_logout_without_session_is_fine(client):
    assert (await client.post("/api/v1/auth/logout")).status_code == 204


# --- аналитика: cookie без заголовка — анонимное событие, а не 403 ---------------------------------------


async def test_event_with_cookie_but_without_header_is_accepted_as_anonymous(client):
    await register_and_login(client)
    body = {"event_name": "dashboard_viewed", "anonymous_id": "anon-1", "properties": {}, "occurred_at": "2026-10-08T00:00:00Z"}
    resp = await client.post("/api/v1/events", json=body)
    assert resp.status_code == 202


@pytest.mark.parametrize("path", ["/api/v1/trainer/submit", "/api/v1/lessons", "/api/v1/placement"])
async def test_every_write_endpoint_enforces_csrf_for_cookies(client, path):
    await register_and_login(client)
    resp = await client.post(path, json={"task_id": "00000000-0000-0000-0000-000000000000", "answer": "1", "topic": "Проценты"})
    assert resp.status_code == 403
