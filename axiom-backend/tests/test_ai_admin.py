"""Шаг 5 (docs/architecture/admin-panel.md §6.7): раздел ИИ — расход, флаги и лимиты из админки, сообщения об ответах."""
import csv
import io

from sqlalchemy import select

import app.db.session as db_session
from app.core import ai_budget, ai_client, runtime_settings
from app.core.config import settings
from app.models.staff import AppSetting, StaffRole
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def setup(client, monkeypatch):
    for key in runtime_settings.SPECS:      # изменения из админки пишутся в общий settings — вернуть после теста
        monkeypatch.setattr(settings, key, getattr(settings, key))
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valentina@axiom-mvp.ru")
    viewer = await login(client, "viewer@axiom-mvp.ru")
    async with db_session.AsyncSessionLocal() as db:
        for email, role in (("valentina@axiom-mvp.ru", "team"), ("viewer@axiom-mvp.ru", "viewer")):
            user = await db.scalar(select(User).where(User.email == email))
            db.add(StaffRole(user_id=user.id, role=role))
        await db.commit()
    return owner, team, viewer


async def test_team_switches_grading_and_limits_with_audit(client, monkeypatch):
    owner, team, viewer = await setup(client, monkeypatch)
    monkeypatch.setattr(settings, "ai_service_mock", False)
    assert (await client.get("/api/v1/admin/ai", headers=viewer)).status_code == 404
    page = (await client.get("/api/v1/admin/ai", headers=team)).json()
    keys = {s["key"]: s for s in page["settings"]}
    assert keys["oge_ai_grading_enabled"]["overridden"] is False and len(page["usage"]) == 14

    original = settings.oge_ai_grading_enabled
    assert (await client.patch("/api/v1/admin/ai/settings", headers=team,
                               json={"key": "oge_ai_grading_enabled", "value": not original})).status_code == 204
    assert ai_client.grading_uses_model() is (not original)          # действует сразу, без перезапуска
    assert (await client.patch("/api/v1/admin/ai/settings", headers=team,
                               json={"key": "ai_daily_limit_chat_per_user", "value": 3})).status_code == 204
    assert ai_budget.user_limit("chat") == 3
    for bad in ({"key": "ai_daily_limit_chat_per_user", "value": 5000}, {"key": "ai_daily_limit_chat_per_user", "value": True},
                {"key": "oge_ai_grading_enabled", "value": 1}, {"key": "jwt_secret", "value": 1}):
        assert (await client.patch("/api/v1/admin/ai/settings", headers=team, json=bad)).status_code == 422, bad

    page = (await client.get("/api/v1/admin/ai", headers=team)).json()
    chat = next(s for s in page["settings"] if s["key"] == "ai_daily_limit_chat_per_user")
    assert chat["value"] == 3 and chat["overridden"] is True and page["limits"]["chat"] == 3

    assert (await client.patch("/api/v1/admin/ai/settings", headers=team,
                               json={"key": "ai_daily_limit_chat_per_user", "value": None})).status_code == 204
    assert ai_budget.user_limit("chat") == runtime_settings.env_default("ai_daily_limit_chat_per_user")
    log = (await client.get("/api/v1/admin/audit", headers=owner)).json()
    assert [e["action"] for e in log] == ["ai.setting"] * 3
    assert log[-1]["details"] == {"from": original, "to": not original, "reset": False}


async def test_saved_settings_are_applied_at_startup(client, monkeypatch):
    await setup(client, monkeypatch)
    async with db_session.AsyncSessionLocal() as db:
        db.add(AppSetting(key="ai_daily_limit_hint_per_user", value=7))
        db.add(AppSetting(key="ai_daily_limit_theory_per_user", value="испорчено"))   # остаётся значение из .env
        await db.commit()
        theory_before = settings.ai_daily_limit_theory_per_user
        assert await runtime_settings.load(db) == 1
    assert settings.ai_daily_limit_hint_per_user == 7 and settings.ai_daily_limit_theory_per_user == theory_before


async def test_feedback_type_filter_and_csv_without_author(client, monkeypatch):
    owner, team, _ = await setup(client, monkeypatch)
    pupil = await login(client, "pupil@school.ru")
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "ai_wrong", "message": "посчитал неверно",
                                                               "context": {"question": "сколько 2+2", "answer": "5"}})
    await client.post("/api/v1/feedback", headers=pupil, json={"message": "кнопка не нажимается"})
    ai = (await client.get("/api/v1/admin/feedback?type=ai", headers=team)).json()
    general = (await client.get("/api/v1/admin/feedback?type=general", headers=team)).json()
    assert [i["category"] for i in ai] == ["ai_wrong"] and [i["message"] for i in general] == ["кнопка не нажимается"]

    resp = await client.get("/api/v1/admin/feedback/export.csv?type=ai", headers=team)
    assert resp.status_code == 200 and resp.text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(resp.text.lstrip("﻿")), delimiter=";"))
    assert rows[1][1] == "ai_wrong" and rows[1][5] == "сколько 2+2" and rows[1][6] == "5"
    assert "pupil@school.ru" not in resp.text
