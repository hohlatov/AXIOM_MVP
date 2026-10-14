"""Шаг 4 (docs/architecture/admin-panel.md §6.1, §6.5): ученики и запросы по данным, обзор, сводка сообщений."""
import json
from datetime import datetime, timezone

from sqlalchemy import select

import app.db.session as db_session
from app import digest
from app.core.config import settings
from app.core.redis import get_redis
from app.models.staff import AdminAuditLog, StaffRole
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email, register=True):
    if register:
        await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"} if resp.status_code == 200 else resp


async def setup(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valeria@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        team_user = await db.scalar(select(User).where(User.email == "valeria@axiom-mvp.ru"))
        db.add(StaffRole(user_id=team_user.id, role="team"))
        pupil_user = await db.scalar(select(User).where(User.email == "pupil@school.ru"))
        task = await db.scalar(select(TrainerTask).limit(1))
        db.add(TaskAttempt(user_id=pupil_user.id, task_id=task.id, submitted_answer="5", is_correct=False))
        await db.commit()
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "unclear", "task_id": str(task.id)})
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "ai_wrong", "context": {"answer": "2+2=5"}})
    return owner, team, pupil, pupil_user.id


async def test_search_card_export_and_access(client, monkeypatch):
    owner, team, pupil, pupil_id = await setup(client, monkeypatch)
    assert (await client.get("/api/v1/admin/users?q=pupil@school.ru", headers=team)).status_code == 404   # только владелец
    found = (await client.get("/api/v1/admin/users?q=PUPIL@school.ru", headers=owner)).json()
    assert [u["id"] for u in found] == [str(pupil_id)]
    assert (await client.get("/api/v1/admin/users?q=pupil", headers=owner)).json() == []      # только точная почта

    card = (await client.get(f"/api/v1/admin/users/{pupil_id}", headers=owner)).json()
    assert card["counts"]["attempts"] == 1 and card["counts"]["feedback"] == 2 and card["consent_version"]
    assert card["staff_role"] is None and card["blocked"] is False

    resp = await client.get(f"/api/v1/admin/users/{pupil_id}/export", headers=owner)
    assert resp.status_code == 200 and "attachment" in resp.headers["content-disposition"]
    data = resp.json()
    assert data["account"]["email"] == "pupil@school.ru" and "password_hash" not in data["account"]
    assert len(data["attempts"]) == 1 and data["attempts"][0]["submitted_answer"] == "5"
    assert len(data["feedback"]) == 2 and data["tasks_answered"]

    async with db_session.AsyncSessionLocal() as db:
        log = (await db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at))).all()
    assert [e.action for e in log] == ["users.view", "users.export"]
    assert log[1].details == {"email": "p***@school.ru"}      # почта в журнале замаскирована


async def test_block_unblock_and_delete_by_request(client, monkeypatch):
    owner, _, pupil, pupil_id = await setup(client, monkeypatch)
    base = f"/api/v1/admin/users/{pupil_id}"
    assert (await client.post(f"{base}/block", headers=owner, json={"reason": "просьба родителя"})).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=pupil)).status_code == 401       # сессия закрыта сразу
    blocked = await login(client, "pupil@school.ru", register=False)
    assert blocked.status_code == 403 and "заблокирован" in blocked.json()["detail"]
    assert (await client.post(f"{base}/unblock", headers=owner)).status_code == 204
    assert isinstance(await login(client, "pupil@school.ru", register=False), dict)

    assert (await client.post(f"{base}/delete", headers=owner, json={"reason": "запрос", "password": "wrong"})).status_code == 403
    assert (await client.post(f"{base}/delete", headers=owner, json={"reason": "запрос родителя от 14.10", "password": PASSWORD})).status_code == 204
    async with db_session.AsyncSessionLocal() as db:
        assert await db.get(User, pupil_id) is None
        team_user = await db.scalar(select(User).where(User.email == "valeria@axiom-mvp.ru"))
    # сотрудника так не удалить
    assert (await client.post(f"/api/v1/admin/users/{team_user.id}/delete", headers=owner,
                              json={"reason": "проверка", "password": PASSWORD})).status_code == 409


async def test_overview_by_role(client, monkeypatch, tmp_path):
    owner, team, pupil, _ = await setup(client, monkeypatch)
    (tmp_path / "axiom-2026-10-14.sql.gz").write_bytes(b"x" * 2048)
    (tmp_path / "selfcheck.json").write_text(json.dumps({"checked_at": "2026-10-14T10:00:00+03:00", "problems": []}))
    monkeypatch.setattr(settings, "backups_dir", str(tmp_path))
    monkeypatch.setattr(settings, "app_version", "abc1234")

    full = (await client.get("/api/v1/admin/overview", headers=owner)).json()
    assert full["students"]["total"] == 1 and full["students"]["active_7d"] == 1     # сотрудники — не ученики
    assert full["feedback_new"] == {"tasks": 1, "ai": 1, "general": 0}
    assert full["ai_today"]["limit"] == settings.ai_daily_limit_global
    system = full["system"]
    assert system["checks"] == {"db": "ok", "redis": "ok"} and system["version"] == "abc1234"
    assert system["backup"]["file"] == "axiom-2026-10-14.sql.gz" and system["selfcheck"]["problems"] == []

    team_view = (await client.get("/api/v1/admin/overview", headers=team)).json()
    assert "system" not in team_view and "feedback_new" in team_view and "ai_today" in team_view
    assert (await client.get("/api/v1/admin/overview", headers=pupil)).status_code == 404


async def test_daily_digest_once_a_day_to_owner_and_team(client, monkeypatch):
    await setup(client, monkeypatch)
    sent = []

    async def fake_send(to, subject, body):
        sent.append((to, subject, body))
        return True

    early = datetime(2026, 10, 14, 4, 0, tzinfo=timezone.utc)      # 07:00 по Москве — рано
    assert await digest.run_digest(early, send=fake_send) == 0
    morning = datetime(2026, 10, 14, 7, 0, tzinfo=timezone.utc)    # 10:00 по Москве
    assert await digest.run_digest(morning, send=fake_send) == 2
    assert {s[0] for s in sent} == {"owner@axiom-mvp.ru", "valeria@axiom-mvp.ru"}
    assert "сообщения учеников: 2" in sent[0][1] and "/admin/feedback" in sent[0][2] and "2+2=5" not in sent[0][2]
    assert await digest.run_digest(morning, send=fake_send) == 0    # второй раз за день — нет
    await get_redis().delete(digest.SENT_KEY)
