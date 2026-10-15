"""Прогноз ОГЭ без регистрации (app/api/v1/quiz.py, growth-features A1)."""
import asyncio

import pytest_asyncio
from sqlalchemy import delete, func, select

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


async def test_quiz_without_registration_then_claim(client):
    quiz = (await client.post("/api/v1/quiz")).json()          # без входа
    assert len(quiz["tasks"]) == 12 and all(6 <= t["number"] <= 18 for t in quiz["tasks"])
    assert all("correct_answer" not in t and "answer" not in t for t in quiz["tasks"])     # ответ не отдаём
    async with db_session.AsyncSessionLocal() as db:
        answers = {str(t.id): t.correct_answer for t in (await db.scalars(select(TrainerTask).where(
            TrainerTask.id.in_([t["id"] for t in quiz["tasks"]])))).all()}
    for i, t in enumerate(quiz["tasks"]):
        ans = answers[t["id"]] if i < 9 else "-99999"           # 9 из 12 верно
        assert (await client.post(f"/api/v1/quiz/{quiz['id']}/answer", json={"task_id": t["id"], "answer": ans})).json() == {"accepted": True}
    # повторный ответ не меняет результат
    await client.post(f"/api/v1/quiz/{quiz['id']}/answer", json={"task_id": quiz["tasks"][11]["id"], "answer": answers[quiz["tasks"][11]["id"]]})
    res = (await client.get(f"/api/v1/quiz/{quiz['id']}/result")).json()
    assert res["correct"] == 9 and res["part1_estimate"] == 14 and res["grade_hint"] == 3
    assert len(res["strong"]) == 9 and len(res["weak"]) == 3

    await client.post("/api/v1/auth/register", json={"email": "quiz@school.ru", "password": PASSWORD, "grade": 9, "parental_consent": True})
    headers = {"Authorization": f"Bearer {(await client.post('/api/v1/auth/login', json={'email': 'quiz@school.ru', 'password': PASSWORD})).json()['access_token']}"}
    assert (await client.post(f"/api/v1/quiz/{quiz['id']}/claim", headers=headers)).json() == {"claimed": 12}
    assert (await client.post(f"/api/v1/quiz/{quiz['id']}/claim", headers=headers)).json() == {"claimed": 0}   # один раз
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "quiz@school.ru"))
        attempts = (await db.execute(select(TaskAttempt.is_correct, func.count()).where(TaskAttempt.user_id == user.id)
                                     .group_by(TaskAttempt.is_correct))).all()
    assert dict(attempts) == {True: 9, False: 3}
    forecast = (await client.get("/api/v1/progress/oge-forecast", headers=headers)).json()
    assert forecast["sample"] == 12                            # прогноз уже живой
    assert (await client.get("/api/v1/mistakes", headers=headers)).json() == []    # разведка — не в журнал ошибок


async def test_quiz_rejects_foreign_tasks_and_expired_ids(client):
    quiz = (await client.post("/api/v1/quiz")).json()
    async with db_session.AsyncSessionLocal() as db:
        other = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.id.not_in(
            [t["id"] for t in quiz["tasks"]])).limit(1))
    assert (await client.post(f"/api/v1/quiz/{quiz['id']}/answer", json={"task_id": str(other.id), "answer": "1"})).status_code == 404
    assert (await client.get("/api/v1/quiz/not-a-quiz/result")).status_code == 404
