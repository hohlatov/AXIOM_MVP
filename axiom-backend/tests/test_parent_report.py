"""Отчёт родителю (app/parent_report.py, growth-features A2): почта, подтверждение, недельное письмо, отписка."""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

import app.db.session as db_session
from app import parent_report
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"
SUNDAY_EVENING = datetime(2026, 10, 18, 16, 0, tzinfo=timezone.utc)   # 19:00 по Москве, воскресенье


async def login(client, email="pupil@school.ru"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def capture(monkeypatch):
    sent = []

    async def fake_send(to, subject, body):
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(parent_report, "send_email", fake_send)
    return sent


def token_from(body: str) -> str:
    link = next(word for word in body.split() if "token=" in word)
    return parse_qs(urlparse(link).query)["token"][0]


async def test_link_confirm_report_and_unsubscribe(client, monkeypatch):
    sent = capture(monkeypatch)
    headers = await login(client)
    assert (await client.post("/api/v1/parent", headers=headers, json={"email": "pupil@school.ru"})).status_code == 422
    out = (await client.post("/api/v1/parent", headers=headers, json={"email": "Mama@Mail.ru"})).json()
    assert out == {"email": "mama@mail.ru", "confirmed": False}
    to, subject, body = sent[-1]
    assert to == "mama@mail.ru" and "/parent/confirm?token=" in body

    # без подтверждения отчёт не уходит
    assert await parent_report.run_parent_reports(SUNDAY_EVENING) == 0
    assert (await client.post("/api/v1/parent/confirm", json={"token": "x" * 40})).status_code == 400
    assert (await client.post("/api/v1/parent/confirm", json={"token": token_from(body)})).status_code == 200
    assert (await client.get("/api/v1/parent", headers=headers)).json()["confirmed"] is True

    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "pupil@school.ru"))
        task = await db.scalar(select(TrainerTask).limit(1))
        for i in range(4):
            db.add(TaskAttempt(user_id=user.id, task_id=task.id, submitted_answer="1", is_correct=i % 2 == 0,
                               created_at=SUNDAY_EVENING - timedelta(days=i)))
        await db.commit()

    saturday = SUNDAY_EVENING - timedelta(days=1)
    assert await parent_report.run_parent_reports(saturday) == 0          # не воскресенье
    assert await parent_report.run_parent_reports(SUNDAY_EVENING) == 1
    assert await parent_report.run_parent_reports(SUNDAY_EVENING + timedelta(hours=1)) == 0   # раз в неделю
    to, subject, body = sent[-1]
    assert to == "mama@mail.ru" and "4 дн. занятий" in subject
    assert "решено заданий: 4, верно — 50 %" in body and "/parent/unsubscribe?token=" in body
    assert "pupil@school.ru" not in body           # в отчёте — только учебные числа

    assert (await client.post("/api/v1/parent/unsubscribe", json={"token": token_from(body)})).status_code == 200
    assert (await client.get("/api/v1/parent", headers=headers)).json() == {"email": None, "confirmed": False}
    assert await parent_report.run_parent_reports(SUNDAY_EVENING + timedelta(days=7)) == 0


async def test_new_parent_email_invalidates_old_links_and_needs_new_confirmation(client, monkeypatch):
    sent = capture(monkeypatch)
    headers = await login(client)
    await client.post("/api/v1/parent", headers=headers, json={"email": "mama@mail.ru"})
    old_token = token_from(sent[-1][2])
    await client.post("/api/v1/parent", headers=headers, json={"email": "papa@mail.ru"})
    assert (await client.post("/api/v1/parent/confirm", json={"token": old_token})).status_code == 400   # старая почта
    assert (await client.post("/api/v1/parent/confirm", json={"token": token_from(sent[-1][2])})).status_code == 200
    assert (await client.delete("/api/v1/parent", headers=headers)).json() == {"email": None, "confirmed": False}


async def test_report_without_activity_suggests_starting(client, monkeypatch):
    sent = capture(monkeypatch)
    headers = await login(client)
    await client.post("/api/v1/parent", headers=headers, json={"email": "mama@mail.ru"})
    await client.post("/api/v1/parent/confirm", json={"token": token_from(sent[-1][2])})
    assert await parent_report.run_parent_reports(SUNDAY_EVENING) == 1
    assert "занятий не было" in sent[-1][1] and "Пятиминутк" in sent[-1][2]


async def test_parent_registers_child_and_confirms_report(client, monkeypatch):
    """«Я родитель» (growth-features A7): регистрация ребёнка родителем — почта родителя ждёт подтверждения."""
    sent = capture(monkeypatch)
    same = await client.post("/api/v1/auth/register", json={"email": "kid@school.ru", "password": PASSWORD, "grade": 9,
                                                          "parental_consent": True, "parent_email": "KID@school.ru"})
    assert same.status_code == 422
    resp = await client.post("/api/v1/auth/register", json={"email": "kid@school.ru", "password": PASSWORD, "grade": 9,
                                                          "parental_consent": True, "parent_email": "Mama@Mail.ru"})
    assert resp.status_code == 201
    assert sent[-1][0] == "mama@mail.ru" and "/parent/confirm?token=" in sent[-1][2]
    kid = await login(client, "kid@school.ru")
    assert (await client.get("/api/v1/parent", headers=kid)).json() == {"email": "mama@mail.ru", "confirmed": False}
    assert (await client.post("/api/v1/parent/confirm", json={"token": token_from(sent[-1][2])})).status_code == 200
    assert (await client.get("/api/v1/parent", headers=kid)).json()["confirmed"] is True
