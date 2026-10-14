"""Админ-панель, шаг 1 (docs/architecture/admin-panel.md §4): роли и права, журнал, сотрудники вне метрик."""
from sqlalchemy import select

import app.db.session as db_session
from app.core.config import settings
from app.models.feedback import Feedback
from app.models.staff import StaffRole
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def grant(email, role):
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        db.add(StaffRole(user_id=user.id, role=role))
        await db.commit()


async def test_roles_and_permissions(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valeria@axiom-mvp.ru")
    viewer = await login(client, "viewer@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    await grant("valeria@axiom-mvp.ru", "team")
    await grant("viewer@axiom-mvp.ru", "viewer")

    me = lambda h: client.get("/api/v1/admin/me", headers=h)  # noqa: E731
    assert (await me(pupil)).status_code == 404
    assert (await me(owner)).json()["role"] == "owner"                     # аварийный владелец из ADMIN_EMAILS
    team_me = (await me(team)).json()
    assert team_me["role"] == "team" and "content.edit" in team_me["permissions"] and "ai.settings" in team_me["permissions"]
    assert "users.manage" not in team_me["permissions"] and "audit.read" not in team_me["permissions"]
    assert (await me(viewer)).json()["permissions"] == ["metrics.read"]

    for headers, metrics, feedback, audit in ((owner, 200, 200, 200), (team, 200, 200, 404), (viewer, 200, 404, 404),
                                              (pupil, 404, 404, 404)):
        assert (await client.get("/api/v1/admin/metrics", headers=headers)).status_code == metrics
        assert (await client.get("/api/v1/admin/feedback", headers=headers)).status_code == feedback
        assert (await client.get("/api/v1/admin/audit", headers=headers)).status_code == audit

    # ссылка «Админка» во фронтенде строится по /auth/me
    assert (await client.get("/api/v1/auth/me", headers=team)).json()["staff_role"] == "team"
    assert (await client.get("/api/v1/auth/me", headers=pupil)).json()["staff_role"] is None


async def test_triage_is_audited_and_staff_are_not_students(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valentina@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    await grant("valentina@axiom-mvp.ru", "team")

    await client.post("/api/v1/feedback", headers=pupil, json={"category": "ai_wrong", "context": {"answer": "2+2=5"}})
    item = (await client.get("/api/v1/admin/feedback", headers=team)).json()[0]
    assert (await client.patch(f"/api/v1/admin/feedback/{item['id']}", headers=team, json={"status": "done"})).status_code == 204
    # повтор того же статуса — не действие, в журнал не пишется
    assert (await client.patch(f"/api/v1/admin/feedback/{item['id']}", headers=team, json={"status": "done"})).status_code == 204

    log = (await client.get("/api/v1/admin/audit", headers=owner)).json()
    assert len(log) == 1
    assert log[0]["actor_email"] == "valentina@axiom-mvp.ru" and log[0]["action"] == "feedback.status"
    assert log[0]["target_id"] == item["id"] and log[0]["details"] == {"from": "new", "to": "done"}
    async with db_session.AsyncSessionLocal() as db:
        assert (await db.get(Feedback, item["id"])).status == "done"

    metrics = (await client.get("/api/v1/admin/metrics", headers=owner)).json()
    assert metrics["students"] == 1 and metrics["excluded_accounts"] == 2   # владелец и команда — не ученики
