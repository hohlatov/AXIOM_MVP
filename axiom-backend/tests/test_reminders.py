"""Напоминания о пятиминутке (app/reminders.py, app/api/v1/reminders.py): кому и когда пишем, отписка."""
import uuid
from datetime import date, datetime, timezone
from types import SimpleNamespace

from sqlalchemy import select

import app.db.session as db_session
from app import reminders
from app.api.v1.daily import MODE
from app.models.session import LearningSession
from app.models.user import User

PASSWORD = "testpassword123"
# 2026-10-13 — вторник; 14:00 UTC = 17:00 по Москве
TUESDAY_17_MSK = datetime(2026, 10, 13, 14, 0, tzinfo=timezone.utc)


def u(**kw):
    base = dict(reminders_enabled=True, email="a@b.c", timezone="Europe/Moscow", reminder_hour=17,
                last_reminder_date=None, study_days=None)
    return SimpleNamespace(**{**base, **kw})


def test_is_due_rules():
    assert reminders.is_due(u(), TUESDAY_17_MSK)
    assert not reminders.is_due(u(reminder_hour=18), TUESDAY_17_MSK)                 # не тот час
    assert not reminders.is_due(u(study_days="0,2,4"), TUESDAY_17_MSK)                # вторник (1) не день занятий
    assert reminders.is_due(u(study_days="1,3"), TUESDAY_17_MSK)
    assert not reminders.is_due(u(last_reminder_date=date(2026, 10, 13)), TUESDAY_17_MSK)   # сегодня уже писали
    assert not reminders.is_due(u(email=None), TUESDAY_17_MSK)
    assert not reminders.is_due(u(reminders_enabled=False), TUESDAY_17_MSK)
    assert reminders.is_due(u(timezone="Asia/Novosibirsk", reminder_hour=21), TUESDAY_17_MSK)  # 14 UTC = 21 в Новосибирске


def test_unsubscribe_token_roundtrip_and_tampering():
    uid = uuid.uuid4()
    token = reminders.unsubscribe_token(uid)
    assert reminders.read_unsubscribe_token(token) == uid
    assert reminders.read_unsubscribe_token(token + "x") is None
    assert reminders.read_unsubscribe_token("garbage") is None


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_run_once_sends_once_a_day_and_skips_a_finished_daily(client):
    headers = await login(client, "remind@example.com")
    assert (await client.patch("/api/v1/reminders", headers=headers, json={"enabled": True, "hour": 17})).json()["enabled"]
    sent = []

    async def fake_send(to, daily_link, unsub_link, streak):
        sent.append((to, daily_link, unsub_link, streak))
        return True

    assert await reminders.run_once(TUESDAY_17_MSK, fake_send) == 1
    to, daily_link, unsub_link, _ = sent[0]
    assert to == "remind@example.com" and daily_link.endswith("/daily") and "/api/v1/reminders/unsubscribe?token=" in unsub_link
    assert await reminders.run_once(TUESDAY_17_MSK, fake_send) == 0          # второй раз за день — нет

    headers2 = await login(client, "remind-done@example.com")
    await client.patch("/api/v1/reminders", headers=headers2, json={"enabled": True, "hour": 17})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "remind-done@example.com"))
        db.add(LearningSession(user_id=user.id, subject="math", mode=MODE, status="completed",
                               plan={"date": "2026-10-13", "tasks": [], "answers": {}}))
        await db.commit()
    assert await reminders.run_once(TUESDAY_17_MSK, fake_send) == 0          # пятиминутка уже решена — не пишем


async def test_settings_api_and_one_click_unsubscribe(client):
    headers = await login(client, "remind-api@example.com")
    state = (await client.get("/api/v1/reminders", headers=headers)).json()
    assert state == {"enabled": False, "hour": 17, "channel": "email", "has_email": True, "mail_ready": False}
    assert (await client.patch("/api/v1/reminders", headers=headers, json={"hour": 23})).status_code == 422   # ночью не пишем
    await client.patch("/api/v1/reminders", headers=headers, json={"enabled": True, "hour": 8})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "remind-api@example.com"))
    page = await client.get(f"/api/v1/reminders/unsubscribe?token={reminders.unsubscribe_token(user.id)}")
    assert page.status_code == 200 and "отключены" in page.text
    assert (await client.get("/api/v1/reminders", headers=headers)).json()["enabled"] is False
    assert (await client.get("/api/v1/reminders/unsubscribe?token=bad")).status_code == 400


async def test_account_without_email_cannot_enable(client):
    headers = await login(client, "remind-noemail@example.com")
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "remind-noemail@example.com"))
        user.email = None
        user.vk_id = "vk-test-1"
        await db.commit()
    assert (await client.patch("/api/v1/reminders", headers=headers, json={"enabled": True})).status_code == 422
