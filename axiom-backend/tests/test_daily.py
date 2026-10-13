"""«Пятиминутка» (app/api/v1/daily.py): 5 заданий в день — ошибки, повторение, слабые номера ОГЭ; серия дней."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest_asyncio
from sqlalchemy import delete, select, update

import app.db.session as db_session
from app.api.v1.daily import MODE, local_today
from app.content import oge_import
from app.models.knowledge import KnowledgeState
from app.models.session import LearningSession
from app.models.trainer import OgeContext, TrainerTask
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


async def login(client, email="daily@example.com"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def user_by(email) -> User:
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(User).where(User.email == email))


async def test_new_student_gets_five_checkable_tasks_fixed_for_the_day(client):
    headers = await login(client)
    first = (await client.get("/api/v1/daily", headers=headers)).json()
    assert len(first["tasks"]) == 5 and first["done"] == 0 and first["streak"] == 0
    for t in first["tasks"]:
        assert t["answered"] is None and "correct_answer" not in t
        if t["source"] == "oge":
            assert 6 <= t["oge_number"] <= 19                 # без блока 1–5 и без части 2
    again = (await client.get("/api/v1/daily", headers=headers)).json()
    assert [t["id"] for t in again["tasks"]] == [t["id"] for t in first["tasks"]]


async def test_answers_count_once_and_completion_starts_a_streak(client):
    headers = await login(client)
    tasks = (await client.get("/api/v1/daily", headers=headers)).json()["tasks"]
    first = (await client.post("/api/v1/daily/answer", headers=headers, json={"task_id": tasks[0]["id"], "answer": "-99999"})).json()
    assert first["is_correct"] is False and first["correct_answer"] and first["done"] == 1
    assert (await client.post("/api/v1/daily/answer", headers=headers,
                              json={"task_id": tasks[0]["id"], "answer": "1"})).status_code == 409
    assert (await client.post("/api/v1/daily/answer", headers=headers,
                              json={"task_id": str(uuid.uuid4()), "answer": "1"})).status_code == 409
    for t in tasks[1:]:
        last = (await client.post("/api/v1/daily/answer", headers=headers, json={"task_id": t["id"], "answer": "-99999"})).json()
    assert last["completed"] is True and last["streak"] == 1
    state = (await client.get("/api/v1/daily", headers=headers)).json()
    assert state["completed"] and all(t["answered"] is False for t in state["tasks"])


async def test_open_mistake_brings_an_analog_of_the_same_number(client):
    email = "daily-mistake@example.com"
    headers = await login(client, email)
    async with db_session.AsyncSessionLocal() as db:
        t9 = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == 9).limit(1))
    await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t9.id), "answer": "-99999"})
    tasks = (await client.get("/api/v1/daily", headers=headers)).json()["tasks"]
    mistakes = [t for t in tasks if t["reason"] == "mistake"]
    assert mistakes and mistakes[0]["oge_number"] == 9 and mistakes[0]["id"] != str(t9.id)


async def test_stale_confident_topic_comes_back_for_review(client):
    email = "daily-review@example.com"
    headers = await login(client, email)
    user = await user_by(email)
    async with db_session.AsyncSessionLocal() as db:
        topic = await db.scalar(select(TrainerTask.topic).where(TrainerTask.source == "oge", TrainerTask.oge_number == 12).limit(1))
        db.add(KnowledgeState(user_id=user.id, subject="math", topic=topic, ability_score=0.9, attempts_count=5))
        await db.commit()
        await db.execute(update(KnowledgeState).where(KnowledgeState.user_id == user.id)
                         .values(updated_at=datetime.now(timezone.utc) - timedelta(days=10)))
        await db.commit()
    tasks = (await client.get("/api/v1/daily", headers=headers)).json()["tasks"]
    assert any(t["reason"] == "review" and t["topic"] == topic for t in tasks)


async def test_streak_counts_consecutive_days_and_breaks_on_a_gap(client):
    email = "daily-streak@example.com"
    headers = await login(client, email)
    user = await user_by(email)
    today = local_today(user)
    async with db_session.AsyncSessionLocal() as db:
        for days_ago in (1, 2, 4):                        # вчера, позавчера и с разрывом — 4 дня назад
            db.add(LearningSession(user_id=user.id, subject="math", mode=MODE, status="completed",
                                   plan={"date": (today - timedelta(days=days_ago)).isoformat(), "tasks": [], "answers": {}}))
        await db.commit()
    assert (await client.get("/api/v1/daily", headers=headers)).json()["streak"] == 2   # сегодня ещё не сделал — не рвётся
