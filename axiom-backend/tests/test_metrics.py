"""Метрики пилота (app/api/v1/metrics.py): доступ только админу, тестовые аккаунты не считаются, формулы."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import app.db.session as db_session
from app.api.v1 import metrics
from app.api.v1.metrics import Attempt, Knowledge, MistakeRow, Student, build_metrics
from app.core.config import settings
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"
NOW = datetime(2026, 10, 14, 12, tzinfo=timezone.utc)


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_metrics_hidden_from_students_and_without_admins(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "")
    headers = await login(client, "boss@axiom-mvp.ru")
    assert (await client.get("/api/v1/admin/metrics", headers=headers)).status_code == 404   # никому, пока не задано
    monkeypatch.setattr(settings, "admin_emails", "Boss@Axiom-MVP.ru")
    student = await login(client, "pupil@school.ru")
    assert (await client.get("/api/v1/admin/metrics", headers=student)).status_code == 404
    client.cookies.clear()
    assert (await client.get("/api/v1/admin/metrics")).status_code == 401


async def test_metrics_count_real_students_only(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "boss@axiom-mvp.ru")
    admin = await login(client, "boss@axiom-mvp.ru")
    await login(client, "pupil@school.ru")
    await login(client, "e2e_probe@example.com")   # тестовый — не считается
    async with db_session.AsyncSessionLocal() as db:
        pupil = await db.scalar(select(User).where(User.email == "pupil@school.ru"))
        task = await db.scalar(select(TrainerTask).limit(1))
        for correct in (False, True, True):
            db.add(TaskAttempt(user_id=pupil.id, task_id=task.id, submitted_answer="1", is_correct=correct))
        await db.commit()

    body = (await client.get("/api/v1/admin/metrics", headers=admin)).json()
    assert body["students"] == 1 and body["excluded_accounts"] == 2   # админ и @example.com
    funnel = {f["step"]: f["count"] for f in body["funnel"]}
    assert funnel == {"registered": 1, "goal_set": 0, "first_attempt": 1, "attempts_10": 0, "active_7d": 1}
    assert body["activity"]["attempts_7d"] == 3 and body["activity"]["by_block"] == {"trainer": 3}
    assert "pupil@school.ru" not in str(body)   # только агрегаты
    future = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    assert (await client.get(f"/api/v1/admin/metrics?since={future}", headers=admin)).json()["students"] == 0


def _student(days_ago, goal=False):
    created = NOW - timedelta(days=days_ago)
    return Student(uuid.uuid4(), created, created if goal else None)


def test_retention_counts_only_finished_windows():
    old, fresh, gone = _student(20), _student(1), _student(20)
    attempts = [
        Attempt(old.id, old.created_at + timedelta(hours=30), True, None, "Проценты"),   # день 1
        Attempt(old.id, old.created_at + timedelta(days=8), True, None, "Проценты"),     # неделя 2
        Attempt(gone.id, gone.created_at + timedelta(minutes=5), True, None, "Проценты"),
        Attempt(fresh.id, fresh.created_at + timedelta(hours=2), True, None, "Проценты"),
    ]
    out = build_metrics([old, fresh, gone], attempts, [], [], NOW)
    # fresh зарегистрировался сутки назад: окно «день 1» ещё не закрыто — его нет в знаменателе
    assert out["retention"]["day_1"] == {"eligible": 2, "returned": 1, "rate": 0.5}
    assert out["retention"]["week_2"] == {"eligible": 2, "returned": 1, "rate": 0.5}


def test_learning_curve_mistakes_blocks_and_mastery():
    s = _student(30, goal=True)
    attempts = []
    for i in range(12):   # в теме: первые 5 — половина неверных, дальше всё верно
        attempts.append(Attempt(s.id, s.created_at + timedelta(days=i), i >= 5 or i % 2 == 0,
                                ["focus", "oge", "skills", "daily"][i % 4], "Уравнения"))
    mistakes = [MistakeRow(s.id, s.created_at, s.created_at + timedelta(days=3)), MistakeRow(s.id, s.created_at, None)]
    knowledge = [Knowledge(s.id, "Уравнения", 0.9, 12), Knowledge(s.id, "Проценты", 0.3, 2)]
    out = build_metrics([s], attempts, mistakes, knowledge, NOW)

    curve = {c["attempt_from"]: c for c in out["learning_curve"]}
    assert curve[1]["attempts"] == 5 and curve[1]["accuracy"] == 0.6
    assert curve[6]["accuracy"] == 1.0 and curve[11]["attempts"] == 2 and curve[21]["accuracy"] is None
    assert out["mistakes"] == {"created": 2, "fixed": 1, "fixed_rate": 0.5, "median_days_to_fix": 3.0}
    assert out["activity"]["by_block"] == {"lesson": 3, "oge": 3, "skills": 3, "daily": 3}
    # «Уравнения»: умение 0.9, 12 попыток, верный ответ спустя 11 дней после первого — «Освоено»
    assert out["mastery"]["topics_by_state"]["mastered"] == 1 and out["mastery"]["topics_by_state"]["intro"] == 1
    assert out["mastery"]["students_with_confident_topic"] == 1
    assert len(out["weekly"]) == metrics.WEEKS and out["weekly"][-1]["week_start"] == "2026-10-12"
