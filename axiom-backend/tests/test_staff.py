"""Сотрудники, шаг 2 (docs/architecture/admin-panel.md §5): приглашение, роли, снятие, HTTPS, журнал."""
from sqlalchemy import select

import app.db.session as db_session
from app.api.v1 import staff as staff_api
from app.core.config import settings
from app.core.redis import get_redis
from app.models.staff import StaffRole
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email, password=PASSWORD, register=True):
    if register:
        await client.post("/api/v1/auth/register", json={"email": email, "password": password, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"} if resp.status_code == 200 else None


async def invite_token(email):
    redis = get_redis()
    async for key in redis.scan_iter(f"{staff_api.INVITE_PREFIX}*"):
        if email in (await redis.get(key)):
            return key.split(":", 1)[1]
    return None


async def test_invite_accept_login_and_revoke(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:3000")
    sent = []

    async def fake_send(to, subject, body):
        sent.append((to, body))
        return True

    monkeypatch.setattr(staff_api, "send_email", fake_send)
    owner = await login(client, "owner@axiom-mvp.ru")

    resp = await client.post("/api/v1/admin/staff", headers=owner, json={"email": "Valeria@axiom-mvp.ru", "role": "team"})
    assert resp.json() == {"status": "invited", "mail_sent": True}
    token = await invite_token("valeria@axiom-mvp.ru")
    assert sent[0][0] == "valeria@axiom-mvp.ru" and f"/staff/invite?token={token}" in sent[0][1]

    assert (await client.get(f"/api/v1/staff/invite/{token}")).json() == {"email": "valeria@axiom-mvp.ru", "role": "team"}
    assert (await client.post("/api/v1/staff/invite/accept", json={"token": token, "password": "short"})).status_code == 422
    assert (await client.post("/api/v1/staff/invite/accept", json={"token": token, "password": "a-long-staff-pass"})).status_code == 200
    assert (await client.post("/api/v1/staff/invite/accept", json={"token": token, "password": "a-long-staff-pass"})).status_code == 400

    team = await login(client, "valeria@axiom-mvp.ru", "a-long-staff-pass", register=False)
    assert (await client.get("/api/v1/admin/me", headers=team)).json()["role"] == "team"
    assert (await client.get("/api/v1/admin/staff", headers=team)).status_code == 404     # сотрудниками управляет владелец

    listing = (await client.get("/api/v1/admin/staff", headers=owner)).json()
    roles = {s["email"]: (s["role"], s["from_env"]) for s in listing["staff"]}
    assert roles == {"owner@axiom-mvp.ru": ("owner", True), "valeria@axiom-mvp.ru": ("team", False)}
    valeria_id = next(s["user_id"] for s in listing["staff"] if s["email"] == "valeria@axiom-mvp.ru")

    assert (await client.delete(f"/api/v1/admin/staff/{valeria_id}", headers=owner)).status_code == 204
    assert (await client.get("/api/v1/admin/me", headers=team)).status_code == 401   # сессия отозвана сразу

    actions = [e["action"] for e in (await client.get("/api/v1/admin/audit", headers=owner)).json()]
    assert actions == ["staff.revoke", "staff.invite_accepted", "staff.invite"]


async def test_existing_account_gets_role_owner_needs_password_and_self_is_protected(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:3000")
    owner = await login(client, "owner@axiom-mvp.ru")
    await login(client, "valentina@axiom-mvp.ru")

    assert (await client.post("/api/v1/admin/staff", headers=owner,
                              json={"email": "valentina@axiom-mvp.ru", "role": "team"})).json() == {"status": "granted"}
    assert (await client.post("/api/v1/admin/staff", headers=owner,
                              json={"email": "valentina@axiom-mvp.ru", "role": "owner"})).status_code == 403
    assert (await client.post("/api/v1/admin/staff", headers=owner,
                              json={"email": "valentina@axiom-mvp.ru", "role": "owner", "password": PASSWORD})).status_code == 200
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "valentina@axiom-mvp.ru"))
        assert (await db.get(StaffRole, user.id)).role == "owner"
        owner_id = (await db.scalar(select(User).where(User.email == "owner@axiom-mvp.ru"))).id
    assert (await client.post("/api/v1/admin/staff", headers=owner,
                              json={"email": "owner@axiom-mvp.ru", "role": "team"})).status_code == 409
    assert (await client.delete(f"/api/v1/admin/staff/{owner_id}", headers=owner)).status_code == 409


async def test_rights_are_not_granted_over_plain_http(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    monkeypatch.setattr(settings, "frontend_url", "http://176.123.160.47")
    owner = await login(client, "owner@axiom-mvp.ru")
    resp = await client.post("/api/v1/admin/staff", headers=owner, json={"email": "valeria@axiom-mvp.ru", "role": "team"})
    assert resp.status_code == 409 and "HTTPS" in resp.json()["detail"]
    assert (await client.get("/api/v1/admin/staff", headers=owner)).json()["https_ready"] is False
    monkeypatch.setattr(settings, "frontend_url", "https://axiom-mvp.ru")
    assert (await client.get("/api/v1/admin/staff", headers=owner)).json()["https_ready"] is True


async def test_admin_address_in_other_case_gets_neither_account_nor_role(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    assert await login(client, "owner@axiom-mvp.ru")
    resp = await client.post("/api/v1/auth/register", json={
        "email": "Owner@axiom-mvp.ru", "password": "intruder-password", "grade": 9, "parental_consent": True})
    assert resp.status_code == 409
    assert await login(client, "Owner@axiom-mvp.ru", "intruder-password", register=False) is None
