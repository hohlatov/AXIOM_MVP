"""Сводка учителю раз в неделю (app/teacher_report.py, growth-features A3)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import app.db.session as db_session
from app import teacher_report
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"
MONDAY_MORNING = datetime(2026, 10, 19, 6, 30, tzinfo=timezone.utc)    # 09:30 МСК, понедельник


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_weekly_summary_to_teacher(client):
    teacher = await login(client, "teacher@school.ru")
    cls = (await client.post("/api/v1/classes", headers=teacher, json={"name": "9А"})).json()
    await client.post(f"/api/v1/classes/{cls['id']}/assignments", headers=teacher, json={"title": "Вариант на дом"})
    for email, name in (("anya@school.ru", "Аня К."), ("boris@school.ru", "Борис")):
        student = await login(client, email)
        await client.post("/api/v1/classes/join", headers=student, json={"code": cls["code"], "display_name": name})
    async with db_session.AsyncSessionLocal() as db:
        anya = await db.scalar(select(User).where(User.email == "anya@school.ru"))
        task = await db.scalar(select(TrainerTask).limit(1))
        db.add(TaskAttempt(user_id=anya.id, task_id=task.id, submitted_answer="1", is_correct=True,
                           created_at=datetime.now(timezone.utc) - timedelta(hours=1)))
        await db.commit()

    sent = []

    async def fake_send(to, subject, body):
        sent.append((to, subject, body))
        return True

    assert await teacher_report.run_teacher_reports(MONDAY_MORNING - timedelta(days=1), send=fake_send) == 0   # воскресенье
    now = datetime.now(timezone.utc)
    monday = now + timedelta(days=(7 - now.weekday()) % 7)
    monday = monday.replace(hour=6, minute=30)                       # ближайший понедельник, 09:30 МСК
    assert await teacher_report.run_teacher_reports(monday, send=fake_send) == 1
    assert await teacher_report.run_teacher_reports(monday + timedelta(hours=2), send=fake_send) == 0   # раз в неделю
    to, subject, body = sent[0]
    assert to == "teacher@school.ru" and "9А" in body
    assert "занимались на неделе — 1" in body and "Не занимались: Борис." in body
    assert "Задание «Вариант на дом»: сделали 0 из 2" in body
    assert "anya@school.ru" not in body and "/teacher" in body
