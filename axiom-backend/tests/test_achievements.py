"""Достижения «№N ОГЭ освоен» (app/api/v1/achievements.py, growth-features R6)."""
import asyncio

import pytest_asyncio
from sqlalchemy import delete, select

import app.db.session as db_session
from app.content import oge_import
from app.models.trainer import OgeContext, TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"


@pytest_asyncio.fixture(autouse=True)
async def oge_bank(_setup_database):
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)


async def _drop_bank():
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source == "oge"))
        await db.execute(delete(OgeContext))
        await db.commit()


def teardown_module():
    asyncio.get_event_loop().run_until_complete(_drop_bank())


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def answer(email, number, correct):
    """Ответы на задание варианта ОГЭ с номером number (часть 1 — по одному баллу)."""
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        task = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == number).limit(1))
        for ok in correct:
            db.add(TaskAttempt(user_id=user.id, task_id=task.id, submitted_answer="1", is_correct=ok))
            await db.commit()     # по одному — у попыток разное время, порядок важен для «последний ответ верный»


async def test_mastered_number_becomes_achievement_and_stays(client):
    headers = await login(client, "ach@school.ru")
    assert (await client.get("/api/v1/progress/achievements", headers=headers)).json() == {"total": 25, "earned": []}

    await answer("ach@school.ru", 9, [True] * 4)
    data = (await client.get("/api/v1/progress/achievements", headers=headers)).json()
    assert [(a["number"], a["new"]) for a in data["earned"]] == [(9, True)] and data["earned"][0]["title"]

    assert (await client.post("/api/v1/progress/achievements/seen", headers=headers)).status_code == 204
    assert [a["new"] for a in (await client.get("/api/v1/progress/achievements", headers=headers)).json()["earned"]] == [False]

    # номер «просел» (последний ответ неверный) — прогноз это покажет, а достижение остаётся одно
    await answer("ach@school.ru", 9, [False])
    forecast = (await client.get("/api/v1/progress/oge-forecast", headers=headers)).json()
    assert next(n for n in forecast["numbers"] if n["number"] == 9)["state"] == "learning"
    assert [a["number"] for a in (await client.get("/api/v1/progress/achievements", headers=headers)).json()["earned"]] == [9]


async def test_achievements_are_private(client):
    await login(client, "one@school.ru")
    await answer("one@school.ru", 7, [True] * 3)
    other = await login(client, "two@school.ru")
    assert (await client.get("/api/v1/progress/achievements", headers=other)).json()["earned"] == []
    client.cookies.clear()     # вход по cookie из login() — без них анонимно
    assert (await client.get("/api/v1/progress/achievements")).status_code == 401
