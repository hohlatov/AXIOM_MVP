import asyncio
import time
from urllib.parse import parse_qsl

import httpx
import pytest
from sqlalchemy import select, update

import app.db.session as db_session
from app.core import security, vk_oauth
from app.core.config import settings
from app.core.legal import CONSENT_VERSION
from app.core.redis import get_redis
from app.core.security import hash_password
from app.core.vk_oauth import code_challenge
from app.models.user import User


async def _register(client, email, password="testpassword123", grade=9, parental_consent=True):
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "grade": grade, "parental_consent": parental_consent},
    )


async def test_register_creates_user(client):
    resp = await _register(client, "alice@example.com")
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "alice@example.com"
    assert body["grade"] == 9


async def test_register_duplicate_email_conflicts(client):
    await _register(client, "bob@example.com")
    resp = await _register(client, "bob@example.com")
    assert resp.status_code == 409


async def test_login_success(client):
    await _register(client, "carol@example.com")
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "carol@example.com", "password": "testpassword123"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body and "refresh_token" in body


async def test_login_wrong_password(client):
    await _register(client, "dave@example.com")
    resp = await client.post(
        "/api/v1/auth/login", json={"email": "dave@example.com", "password": "wrong"}
    )
    assert resp.status_code == 401


async def test_me_requires_auth(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


async def test_me_returns_current_user(client, auth_headers):
    headers, email = auth_headers
    resp = await client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == email


async def test_password_reset_full_flow(client):
    email = "eve@example.com"
    old_password = "oldpassword123"
    new_password = "newpassword456"
    await _register(client, email, password=old_password)

    resp = await client.post("/api/v1/auth/password-reset/request", json={"email": email})
    assert resp.status_code == 202

    redis = get_redis()
    keys = await redis.keys("pwdreset:*")
    assert len(keys) == 1
    token = keys[0].split(":", 1)[1]

    bad = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "garbage", "new_password": new_password},
    )
    assert bad.status_code == 400

    ok = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": new_password},
    )
    assert ok.status_code == 200

    old_login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": old_password}
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": new_password}
    )
    assert new_login.status_code == 200

    reuse = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "anotherpassword"},
    )
    assert reuse.status_code == 400


async def test_password_reset_unknown_email_still_202(client):
    resp = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
    )
    assert resp.status_code == 202


async def test_register_without_parental_consent_rejected(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "noconsent@example.com", "password": "testpassword123", "grade": 9,
              "parental_consent": False},
    )
    assert resp.status_code == 422


async def test_register_missing_parental_consent_field_rejected(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "noconsent2@example.com", "password": "testpassword123", "grade": 9},
    )
    assert resp.status_code == 422


async def test_register_records_consent_timestamp(client):
    resp = await _register(client, "consenting@example.com")
    assert resp.status_code == 201
    body = resp.json()
    assert body["parental_consent_given"] is True
    assert body["consent_version"] == CONSENT_VERSION   # видно, с какой редакцией /consent согласились


async def test_vk_registration_records_consent_version(client, monkeypatch):
    seen = {}

    async def _fake_exchange_code(code, verifier, device_id, state):
        seen.update(code=code, verifier=verifier, device_id=device_id, state=state)
        return {"user_id": "777001", "email": None}

    monkeypatch.setattr("app.api.v1.auth.exchange_code", _fake_exchange_code)
    state = (await client.get("/api/v1/auth/vk/login")).json()["state"]
    stored_verifier = await get_redis().get(f"vkstate:{state}")
    resp = await client.get("/api/v1/auth/vk/callback",
                            params={"code": "c", "state": state, "device_id": "dev1", "parental_consent": "true"})
    assert resp.status_code == 200
    # PKCE: на обмен уходит тот verifier, что сервер сохранил при старте входа, и device_id из редиректа VK ID
    assert seen == {"code": "c", "verifier": stored_verifier, "device_id": "dev1", "state": state}
    me = await client.get("/api/v1/auth/me")
    assert me.json()["consent_version"] == CONSENT_VERSION


async def test_vk_login_issues_state_and_pkce_challenge(client):
    resp = await client.get("/api/v1/auth/vk/login")
    assert resp.status_code == 200
    body = resp.json()
    state, url = body["state"], body["authorize_url"]
    assert url.startswith("https://id.vk.ru/authorize?") and len(state) >= 32 and f"state={state}" in url
    verifier = await get_redis().get(f"vkstate:{state}")
    assert 43 <= len(verifier) <= 128
    assert f"code_challenge={code_challenge(verifier)}" in url and "code_challenge_method=S256" in url
    assert verifier not in url and "scope=email" in url   # сам verifier браузер не видит


async def test_vk_callback_rejects_unknown_state(client):
    resp = await client.get(
        "/api/v1/auth/vk/callback",
        params={"code": "whatever", "state": "never-issued", "device_id": "d", "parental_consent": "true"},
    )
    assert resp.status_code == 400


async def test_vk_callback_state_is_one_time_use(client, monkeypatch):
    async def _fake_exchange_code(code, verifier, device_id, state):
        raise ValueError("stub — реального обращения к VK в тестах не делаем")

    monkeypatch.setattr("app.api.v1.auth.exchange_code", _fake_exchange_code)

    login_resp = await client.get("/api/v1/auth/vk/login")
    state = login_resp.json()["state"]

    # exchange_code застаблен и падает сразу — важно здесь не то, что вернёт
    # эндпоинт, а что state после первого использования удаляется из Redis.
    await client.get(
        "/api/v1/auth/vk/callback",
        params={"code": "whatever", "state": state, "device_id": "d", "parental_consent": "true"},
    )

    redis = get_redis()
    assert await redis.get(f"vkstate:{state}") is None

    reuse = await client.get(
        "/api/v1/auth/vk/callback",
        params={"code": "whatever", "state": state, "device_id": "d", "parental_consent": "true"},
    )
    assert reuse.status_code == 400


_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _vk_http(monkeypatch, token_reply, info_reply):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        form = dict(parse_qsl(request.content.decode()))
        calls.append((str(request.url), form))
        return httpx.Response(200, json=token_reply if request.url.path == "/oauth2/auth" else info_reply)

    monkeypatch.setattr(vk_oauth.httpx, "AsyncClient",
                        lambda **kw: _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "vk_client_id", "54887574")
    monkeypatch.setattr(settings, "vk_redirect_uri", "https://goaxiom.ru/auth/vk/callback")
    return calls


async def test_vk_exchange_uses_pkce_device_id_and_service_token(monkeypatch):
    calls = _vk_http(monkeypatch, {"access_token": "at", "user_id": 42},
                     {"user": {"user_id": "42", "email": "kid@mail.ru"}})
    monkeypatch.setattr(settings, "vk_service_token", "svc")
    out = await vk_oauth.exchange_code("c0de", "v" * 50, "dev1", "s" * 40)
    assert out == {"user_id": "42", "email": "kid@mail.ru"}
    (token_url, token_form), (info_url, info_form) = calls
    assert token_url == "https://id.vk.ru/oauth2/auth" and info_url == "https://id.vk.ru/oauth2/user_info"
    assert token_form == {"grant_type": "authorization_code", "code": "c0de", "code_verifier": "v" * 50,
                          "device_id": "dev1", "redirect_uri": "https://goaxiom.ru/auth/vk/callback",
                          "client_id": "54887574", "state": "s" * 40, "service_token": "svc"}
    assert info_form == {"client_id": "54887574", "access_token": "at"}


async def test_vk_exchange_without_service_token_and_errors(monkeypatch):
    calls = _vk_http(monkeypatch, {"access_token": "at", "user_id": 42}, {"user": {"user_id": "42"}})
    monkeypatch.setattr(settings, "vk_service_token", "")
    assert (await vk_oauth.exchange_code("c", "v" * 50, "d", "s" * 40)) == {"user_id": "42", "email": None}
    assert "service_token" not in calls[0][1]                      # публичное приложение: только PKCE
    _vk_http(monkeypatch, {"error": "invalid_grant", "error_description": "code expired"}, {})
    with pytest.raises(ValueError, match="code expired"):
        await vk_oauth.exchange_code("c", "v" * 50, "d", "s" * 40)


async def test_refresh_issues_new_working_access_token(client):
    await _register(client, "frank@example.com")
    login = await client.post(
        "/api/v1/auth/login", json={"email": "frank@example.com", "password": "testpassword123"}
    )
    refresh_token = login.json()["refresh_token"]

    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    new_access_token = resp.json()["access_token"]
    assert resp.json()["refresh_token"] == refresh_token  # не ротируется — см. комментарий в auth.py

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "frank@example.com"


async def test_refresh_rejects_access_token(client):
    await _register(client, "grace@example.com")
    login = await client.post(
        "/api/v1/auth/login", json={"email": "grace@example.com", "password": "testpassword123"}
    )
    access_token = login.json()["access_token"]

    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})
    assert resp.status_code == 401


async def test_refresh_rejects_garbage_token(client):
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "not-a-jwt"})
    assert resp.status_code == 401


async def test_vk_callback_requires_state_param(client):
    resp = await client.get(
        "/api/v1/auth/vk/callback",
        params={"code": "whatever", "parental_consent": "true"},
    )
    assert resp.status_code == 422


async def test_email_is_one_account_regardless_of_case(client):
    assert (await _register(client, "Frank@example.com")).json()["email"] == "frank@example.com"
    assert (await _register(client, "FRANK@example.com")).status_code == 409
    resp = await client.post("/api/v1/auth/login", json={"email": "frank@EXAMPLE.com", "password": "testpassword123"})
    assert resp.status_code == 200


async def test_account_saved_with_capitals_before_still_works(client):
    """Адреса, записанные до приведения к нижнему регистру, в базе не переписываются."""
    async with db_session.AsyncSessionLocal() as db:
        db.add(User(email="Grace@example.com", password_hash=hash_password("testpassword123")))
        await db.commit()
    assert (await _register(client, "grace@example.com")).status_code == 409
    resp = await client.post("/api/v1/auth/login", json={"email": "grace@example.com", "password": "testpassword123"})
    assert resp.status_code == 200
    assert (await client.post("/api/v1/auth/password-reset/request", json={"email": "GRACE@example.com"})).status_code == 202
    assert len(await get_redis().keys("pwdreset:*")) == 1


async def test_login_limit_is_not_bypassed_by_case(client):
    await _register(client, "henry@example.com")
    codes = [(await client.post("/api/v1/auth/login", json={"email": e, "password": "wrong"})).status_code
             for e in ("henry@example.com", "Henry@example.com", "HENRY@example.com",
                       "hEnry@example.com", "heNry@example.com", "henRy@example.com")]
    assert codes == [401] * 5 + [429]

def _vk_returns(monkeypatch, user_id, email):
    async def _fake_exchange_code(code, verifier, device_id, state):
        return {"user_id": user_id, "email": email}

    monkeypatch.setattr("app.api.v1.auth.exchange_code", _fake_exchange_code)


async def _vk_login(client):
    client.cookies.clear()
    state = (await client.get("/api/v1/auth/vk/login")).json()["state"]
    return await client.get("/api/v1/auth/vk/callback",
                            params={"code": "c", "state": state, "device_id": "d", "parental_consent": "true"})


async def _reset_password(client, email, new_password):
    assert (await client.post("/api/v1/auth/password-reset/request", json={"email": email})).status_code == 202
    token = (await get_redis().keys("pwdreset:*"))[0].split(":", 1)[1]
    resp = await client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": new_password})
    assert resp.status_code == 200


async def test_vk_does_not_join_an_account_someone_registered_with_that_email(client, monkeypatch):
    """Чужой заранее регистрирует адрес: вход настоящего владельца через VK не должен попасть в этот аккаунт."""
    await _register(client, "ivan@example.com", password="intruder-password")
    _vk_returns(monkeypatch, "777002", "Ivan@Example.com")
    resp = await _vk_login(client)
    assert resp.status_code == 409 and "восстановите" in resp.json()["detail"]
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(User.vk_id).where(User.email == "ivan@example.com")) is None

    await _reset_password(client, "ivan@example.com", "owners-password")   # владелец забирает аккаунт по письму
    old = await client.post("/api/v1/auth/login", json={"email": "ivan@example.com", "password": "intruder-password"})
    assert old.status_code == 401


async def test_first_password_from_email_link_detaches_vk(client, monkeypatch):
    """Чужой занял адрес через VK: владелец почты задаёт пароль — вход того VK пропадает."""
    _vk_returns(monkeypatch, "777003", "julia@example.com")
    assert (await _vk_login(client)).status_code == 200
    assert (await _vk_login(client)).status_code == 200   # повторный вход по привязке
    client.cookies.clear()
    await _reset_password(client, "julia@example.com", "owners-password")
    assert (await _vk_login(client)).status_code == 409


async def test_password_change_keeps_vk_linked_when_there_was_a_password(client):
    await _register(client, "kate@example.com")
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == "kate@example.com").values(vk_id="777004"))
        await db.commit()
    await _reset_password(client, "kate@example.com", "another-password")
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(User.vk_id).where(User.email == "kate@example.com")) == "777004"


@pytest.mark.parametrize("path, slow", [("register", "hash_password"), ("login", "verify_password")])
async def test_password_check_does_not_stop_other_requests(client, monkeypatch, path, slow):
    """Пока сервер считает пароль одного ученика, остальные не ждут: иначе вход класса останавливает занятия."""
    account = {"email": f"slow_{path}@example.com", "password": "testpassword123"}
    form = {**account, "grade": 9, "parental_consent": True}
    if path == "login":
        await client.post("/api/v1/auth/register", json=form)
    real, done = getattr(security, slow), []

    def slowly(*args):
        time.sleep(1)
        done.append("пароль")
        return real(*args)

    monkeypatch.setattr(security, slow, slowly)

    async def enter():
        return await client.post(f"/api/v1/auth/{path}", json=form if path == "register" else account)

    async def other_pupil():
        await asyncio.sleep(0.3)            # пароль уже считается
        await client.get("/health")
        done.append("другой ученик")

    response, _ = await asyncio.gather(enter(), other_pupil())
    assert response.status_code < 300
    assert done == ["другой ученик", "пароль"]
