"""Итог недели ученику (app/weekly_recap.py, app/api/v1/recap.py, письмо в app/reminders.py; growth-features R5)."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select

import app.db.session as db_session
from app import reminders
from app.models.progress import Mistake
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.weekly_recap import Recap, render_email, week_bounds

PASSWORD = "testpassword123"
# 2026-10-19 — понедельник; 14:00 UTC = 17:00 по Москве
MONDAY_17_MSK = datetime(2026, 10, 19, 14, 0, tzinfo=timezone.utc)
LAST_WEEK = datetime(2026, 10, 14, 9, 0, tzinfo=timezone.utc)      # среда прошлой недели


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_week_bounds_are_last_full_week_in_local_time():
    start, end = week_bounds(SimpleNamespace(timezone="Europe/Moscow"), MONDAY_17_MSK)
    assert (start.date(), end.date()) == (date(2026, 10, 12), date(2026, 10, 19))
    # воскресенье 23:30 по Москве — это ещё неделя 5–12 октября
    start, _ = week_bounds(SimpleNamespace(timezone="Europe/Moscow"), datetime(2026, 10, 18, 20, 30, tzinfo=timezone.utc))
    assert start.date() == date(2026, 10, 5)


def test_email_is_kind_and_lists_mistakes():
    r = Recap(week_start=date(2026, 10, 12), active_days=2, goal_days=3, answers=10, correct=7, forecast=14, forecast_before=11,
              new_numbers=[9], fixed_mistakes=1, mistake_topics=["Дроби", "Проценты"])
    subject, body = render_email(r, "https://x/daily", "https://x/mistakes", "https://x/unsub")
    assert "2 дн. занятий" in subject
    assert "2 дн. из 3" in body and "70 %" in body and "№9" in body and "11 → 14" in body and "• Дроби" in body
    assert "отста" not in body.lower()
    _, body = render_email(Recap(week_start=date(2026, 10, 12), active_days=0, goal_days=None, answers=0, correct=0,
                                 forecast=None, forecast_before=None), "d", "m", "u")
    assert "Начни с пятиминутки" in body and "Журнал ошибок" not in body


async def test_recap_endpoint_and_monday_email_instead_of_reminder(client):
    headers = await login(client, "recap@example.com")
    await client.patch("/api/v1/reminders", headers=headers, json={"enabled": True, "hour": 17})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "recap@example.com"))
        user.created_at = datetime(2026, 10, 1, tzinfo=timezone.utc)     # с нами не первую неделю
        task = await db.scalar(select(TrainerTask).limit(1))
        for ok in (True, True, False):
            a = TaskAttempt(user_id=user.id, task_id=task.id, submitted_answer="1", is_correct=ok, created_at=LAST_WEEK)
            db.add(a)
            await db.flush()
        db.add(Mistake(user_id=user.id, task_id=task.id, subject="math", topic="Дроби", submitted_answer="1", attempt_id=a.id))
        await db.commit()

    recap = (await client.get("/api/v1/progress/recap", headers=headers)).json()
    assert recap["mistake_topics"] == ["Дроби"] and not recap["empty"]

    reminders_sent, recaps = [], []

    async def fake_reminder(*args):
        reminders_sent.append(args)
        return True

    async def fake_recap(to, subject, body):
        recaps.append((to, subject, body))
        return True

    assert await reminders.run_once(MONDAY_17_MSK, fake_reminder, fake_recap) == 1
    assert not reminders_sent and recaps[0][0] == "recap@example.com"
    assert "1 дн. занятий" in recaps[0][1] and "/daily" in recaps[0][2] and "/api/v1/reminders/unsubscribe?token=" in recaps[0][2]
    assert await reminders.run_once(MONDAY_17_MSK, fake_reminder, fake_recap) == 0         # одно письмо в день
    assert await reminders.run_once(MONDAY_17_MSK + timedelta(days=1), fake_reminder, fake_recap) == 1   # вторник — обычное
    assert len(reminders_sent) == 1 and len(recaps) == 1


async def test_new_this_week_gets_no_recap_but_the_usual_reminder(client):
    headers = await login(client, "fresh@example.com")
    await client.patch("/api/v1/reminders", headers=headers, json={"enabled": True, "hour": 17})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "fresh@example.com"))
        user.created_at = datetime(2026, 10, 19, 8, 0, tzinfo=timezone.utc)   # зарегистрировался в понедельник утром
        await db.commit()
    reminders_sent, recaps = [], []

    async def fake_reminder(*args):
        reminders_sent.append(args)
        return True

    async def fake_recap(*args):
        recaps.append(args)
        return True

    assert await reminders.run_once(MONDAY_17_MSK, fake_reminder, fake_recap) == 1
    assert len(reminders_sent) == 1 and recaps == []
    assert (await client.get("/api/v1/progress/recap", headers=headers)).json()["empty"] is True
