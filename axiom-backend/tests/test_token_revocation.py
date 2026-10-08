"""
Серверный отзыв сессий (docs/security/session-cookies.md): сброс пароля увеличивает User.token_version,
и все ранее выданные токены (в том числе украденные) перестают приниматься.
"""
import uuid
from datetime import datetime, timedelta, timezone

from jose import jwt

from app.core.config import settings
from app.core.redis import get_redis

PASSWORD = "testpassword123"
CSRF = {"X-Requested-With": "axiom"}


async def _login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200
    return resp.json()


async def _reset_password(client, email, new_password="brandnewpass456"):
    await client.post("/api/v1/auth/password-reset/request", json={"email": email})
    token = (await get_redis().keys("pwdreset:*"))[0].split(":", 1)[1]
    resp = await client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": new_password})
    assert resp.status_code == 200


def _me(client, access):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})


def _forge(user_id, token_type, **claims):
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "type": token_type, "iat": now, "exp": now + timedelta(minutes=5), **claims}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


async def test_tokens_work_until_password_reset(client):
    tokens = await _login(client, "keep@example.com")
    assert (await _me(client, tokens["access_token"])).status_code == 200
    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200


async def test_password_reset_revokes_old_access_token(client):
    tokens = await _login(client, "stolen@example.com")
    await _reset_password(client, "stolen@example.com")

    resp = await _me(client, tokens["access_token"])
    assert resp.status_code == 401


async def test_password_reset_revokes_old_refresh_token(client):
    tokens = await _login(client, "stolen2@example.com")
    await _reset_password(client, "stolen2@example.com")

    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 401


async def test_cookie_session_revoked_and_cookies_cleared(client):
    await _login(client, "cookie_revoked@example.com")  # httpx-клиент держит cookie
    await _reset_password(client, "cookie_revoked@example.com")

    resp = await client.post("/api/v1/auth/refresh", headers={**CSRF, "Origin": settings.frontend_url})
    assert resp.status_code == 401
    cleared = " ".join(resp.headers.get_list("set-cookie")).lower()
    assert "axiom_refresh" in cleared and "max-age=0" in cleared  # фронтенд перестаёт пробовать обновление


async def test_new_login_after_reset_works(client):
    await _login(client, "again@example.com")
    await _reset_password(client, "again@example.com", new_password="brandnewpass456")

    login = await client.post("/api/v1/auth/login", json={"email": "again@example.com", "password": "brandnewpass456"})
    assert login.status_code == 200
    assert (await _me(client, login.json()["access_token"])).status_code == 200


async def test_second_reset_revokes_session_from_first_reset(client):
    await _login(client, "twice@example.com")
    await _reset_password(client, "twice@example.com", new_password="firstnewpass123")
    login = await client.post("/api/v1/auth/login", json={"email": "twice@example.com", "password": "firstnewpass123"})
    between = login.json()["access_token"]
    assert (await _me(client, between)).status_code == 200

    await _reset_password(client, "twice@example.com", new_password="secondnewpass123")
    assert (await _me(client, between)).status_code == 401


async def test_token_without_version_claim_counts_as_version_zero(client):
    """Токены, выданные до появления версий, не должны разлогинить всех при выкатке."""
    tokens = await _login(client, "legacy@example.com")
    user_id = jwt.get_unverified_claims(tokens["access_token"])["sub"]
    legacy = _forge(user_id, "access")  # без claim "ver"
    assert (await _me(client, legacy)).status_code == 200


async def test_token_with_wrong_version_rejected(client):
    tokens = await _login(client, "wrongver@example.com")
    user_id = jwt.get_unverified_claims(tokens["access_token"])["sub"]
    assert (await _me(client, _forge(user_id, "access", ver=1))).status_code == 401
    assert (await _me(client, _forge(user_id, "access", ver=0))).status_code == 200


async def test_unknown_user_token_rejected(client):
    assert (await _me(client, _forge(str(uuid.uuid4()), "access", ver=0))).status_code == 401
