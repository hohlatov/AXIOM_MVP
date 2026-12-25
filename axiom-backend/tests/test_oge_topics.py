"""Подтема задания ОГЭ → урок, похожее задание и название в журнале (app/core/oge_topics.py)."""
import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import delete, select, update

import app.db.session as db_session
from app.api.v1 import topic_lessons as api
from app.api.v1.plan import number_titles
from app.content import oge_import
from app.core import ai_client
from app.core import oge_topics as topics
from app.core.config import settings
from app.models.trainer import OgeContext, OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User
from app.weekly_recap import collect_recap

BANK = oge_import.load_bank()
AI_BACKEND = Path(__file__).resolve().parents[2] / "axiom-ai" / "backend"
CATALOG = AI_BACKEND / "data" / "lessons" / "catalog.json"
DECIMAL, COMMON = "Действия с десятичными дробями", "Действия с обыкновенными дробями"


# --- Таблица -------------------------------------------------------------------------------------------------------

def test_every_bank_subtopic_has_lessons_and_nothing_extra():
    bank = {(t["oge_number"], t["subtopic"]) for t in BANK["tasks"] if t["oge_number"] >= 6}
    assert bank == set(topics.LESSONS_BY_SUBTOPIC)
    assert set(topics.SUBTOPIC_LABELS) <= bank


def test_lessons_exist_in_the_catalogue_under_the_same_number():
    if not CATALOG.exists():
        pytest.skip("axiom-ai не рядом")
    numbers = {x["id"]: x["number"] for x in json.loads(CATALOG.read_text(encoding="utf-8"))["lessons"]}
    for (number, subtopic), ids in topics.LESSONS_BY_SUBTOPIC.items():
        assert ids and len(ids) == len(set(ids)), subtopic
        assert all(numbers.get(id_) == number for id_ in ids), (number, subtopic)


def test_engine_still_words_practice_trouble_the_same_way():
    """По этой фразе узнаём урок, выбранный по ошибкам в упражнениях; если движок её сменит, мы начнём его подменять."""
    engine = AI_BACKEND / "app" / "lessons.py"
    if not engine.exists():
        pytest.skip("axiom-ai не рядом")
    assert topics.PRACTICE_TROUBLE in engine.read_text(encoding="utf-8")


# --- Уточнение урока -----------------------------------------------------------------------------------------------

def lesson(id_):
    return {"id": id_, "number": int(id_.split("-")[0]), "title": f"Урок {id_}", "goal": "Научишься.", "minutes": 20,
            "stages": [{"skill_id": "s", "title": "Шаг"}]}


IDS = {6: [f"6-{i:02}" for i in range(1, 14)], 9: [f"9-{i:02}" for i in range(1, 7)]}
CAT = {n: [lesson(i) for i in ids] for n, ids in IDS.items()}
NEW = {i: "new" for ids in IDS.values() for i in ids}


def pick(id_, *reasons):
    return {**lesson(id_), "state": "new", "reasons": list(reasons)}


def refine(picks, errors, states=NEW):
    return topics.refine_lessons(picks, states, errors, CAT)


def test_decimal_mistake_leads_to_the_decimal_lesson():
    reasons = ("№6: по итогам входной диагностики номер нужно начать с основ", "были ошибки в задании №6 в вариантах ОГЭ")
    out = refine([pick("6-01", *reasons), pick("9-01")], [(6, DECIMAL)])
    assert [p["id"] for p in out] == ["6-08", "9-01"]
    assert out[0]["reasons"] == ["ошибка в задании №6: действия с десятичными дробями"]     # «с основ» было про 6-01
    same = refine([pick("6-01", *reasons)], [(6, COMMON)])[0]["reasons"]
    assert same == ["ошибка в задании №6: действия с обыкновенными дробями", reasons[0]]


def test_common_fractions_and_the_latest_mistake_win():
    assert refine([pick("6-01")], [(6, COMMON)])[0]["id"] == "6-01"
    assert refine([pick("6-01")], [(6, COMMON), (6, DECIMAL)])[0]["id"] == "6-01"
    assert refine([pick("6-01")], [(9, "Квадратные уравнения"), (6, DECIMAL)])[0]["id"] == "6-08"


def test_passed_lesson_gives_way_to_the_next_one_of_the_subtopic():
    assert refine([pick("6-01")], [(6, DECIMAL)], {**NEW, "6-08": "done"})[0]["id"] == "6-09"
    passed = {**NEW, **{i: "mastered" for i in topics.LESSONS_BY_SUBTOPIC[(6, DECIMAL)]}}
    assert refine([pick("6-01", "по порядку")], [(6, DECIMAL)], passed) == [pick("6-01", "по порядку")]


def test_review_and_practice_trouble_are_not_replaced():
    trouble = pick("6-01", "были ошибки в задачах: «Сложение дробей»")
    assert refine([trouble], [(6, DECIMAL)]) == [trouble]
    review = {**pick("6-01", "пора повторить: урок пройден несколько дней назад"), "state": "review"}
    assert refine([review], [(6, DECIMAL)], {**NEW, "6-01": "review"}) == [review]


def test_lesson_is_not_offered_twice():
    out = refine([pick("6-01"), pick("9-01"), pick("6-08", "были ошибки в задачах: «Десятичные»")], [(6, DECIMAL)])
    assert [p["id"] for p in out] == ["6-08", "9-01", "6-01"]
    kept = refine([pick("6-08", "были ошибки в задачах: «Десятичные»"), pick("6-01")], [(6, DECIMAL)])
    assert [p["id"] for p in kept] == ["6-08", "6-01"]


# --- API -----------------------------------------------------------------------------------------------------------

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
    """Как в test_oge.py: банк ОГЭ не должен оставаться для других модулей."""
    asyncio.get_event_loop().run_until_complete(_drop_bank())


@pytest.fixture
def engine(monkeypatch):
    calls = []

    async def fake(path, payload=None):
        calls.append(path)
        if path == "topic_lessons":
            return {"version": 1, "numbers": [{"number": n, "lessons": x} for n, x in CAT.items()]}
        assert path == "topic_recommend" and all(set(x) == {"number", "correct", "ts"} for x in payload["oge"])
        return {"recommended": pick("6-01", "были ошибки в задании №6 в вариантах ОГЭ"), "alternatives": [pick("9-01")], "states": NEW}

    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(ai_client, "practice", fake)
    api._catalogue_cache.update(at=0.0, data=None)
    yield calls
    api._catalogue_cache.update(at=0.0, data=None)


async def bank_task(number, subtopic):
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == number,
                                                         TrainerTask.subtopic_title == subtopic).limit(1))


async def fail(client, headers, task):
    r = await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(task.id), "answer": "-99999"})
    return r.json()["mistake_id"]


async def recommended(client, headers):
    r = await client.get("/api/v1/topic-lessons", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["recommended"]


async def test_recommendation_follows_the_subtopic_of_the_mistake(client, auth_headers, engine):
    headers, _ = auth_headers
    assert (await recommended(client, headers))["id"] == "6-01" and "topic_lessons" not in engine   # ошибок нет
    await fail(client, headers, await bank_task(6, DECIMAL))
    out = await recommended(client, headers)
    assert out["id"] == "6-08" and out["why"] == ["ошибка в задании №6: действия с десятичными дробями"]


async def test_old_mistake_does_not_count(client, auth_headers, engine):
    headers, _ = auth_headers
    await fail(client, headers, await bank_task(6, DECIMAL))
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(TaskAttempt).values(created_at=datetime.now(timezone.utc) - timedelta(days=31)))
        await db.commit()
    assert (await recommended(client, headers))["id"] == "6-01"


async def test_without_the_catalogue_the_engine_choice_stays(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers
    await fail(client, headers, await bank_task(6, DECIMAL))

    async def down():
        raise HTTPException(status_code=503)

    monkeypatch.setattr(api, "_catalogue", down)
    assert (await recommended(client, headers))["id"] == "6-01"


async def test_errors_are_own_recent_and_scored(client, auth_headers):
    """Чужие ошибки, решения части 2 без оценки и на полный балл в подбор не попадают."""
    headers, _ = auth_headers
    await fail(client, headers, await bank_task(6, DECIMAL))
    now = datetime.now(timezone.utc)
    async with db_session.AsyncSessionLocal() as db:
        me = await db.scalar(select(User))
        other = User(id=uuid.uuid4(), email="other@example.com", password_hash="x", grade=9)
        db.add(other)
        await db.flush()
        foreign = await bank_task(9, "Линейные уравнения")
        db.add(TaskAttempt(user_id=other.id, task_id=foreign.id, submitted_answer="1", is_correct=False))
        for minutes, subtopic, score in ((1, "Уравнения", 1), (2, "Неравенства", 2), (3, "Системы уравнений", None)):
            db.add(OgeSubmission(user_id=me.id, task_id=(await bank_task(20, subtopic)).id, work={}, result={}, score=score,
                                 max_score=2, created_at=now + timedelta(minutes=minutes)))
        await db.commit()
        assert await api._oge_errors(db, me) == [(20, "Уравнения"), (6, DECIMAL)]


async def test_old_part_two_submission_does_not_count(client, auth_headers):
    """Срок давности действует и для решений части 2, а не только для кратких ответов."""
    now = datetime.now(timezone.utc)
    async with db_session.AsyncSessionLocal() as db:
        me = await db.scalar(select(User))
        for days, subtopic in ((31, "Уравнения"), (29, "Неравенства")):
            db.add(OgeSubmission(user_id=me.id, task_id=(await bank_task(20, subtopic)).id, work={}, result={}, score=0,
                                 max_score=2, created_at=now - timedelta(days=days)))
        await db.commit()
        assert await api._oge_errors(db, me) == [(20, "Неравенства")]


async def test_analog_prefers_a_fresh_task_over_a_repeat_from_the_subtopic(client, auth_headers):
    headers, _ = auth_headers
    task = await bank_task(6, DECIMAL)
    mistake = await fail(client, headers, task)
    async with db_session.AsyncSessionLocal() as db:
        me = await db.scalar(select(User))
        for t in await db.scalars(select(TrainerTask).where(TrainerTask.subtopic_title == DECIMAL, TrainerTask.id != task.id)):
            db.add(TaskAttempt(user_id=me.id, task_id=t.id, submitted_answer="1", is_correct=False))
        await db.commit()
    out = (await client.post(f"/api/v1/mistakes/{mistake}/review", headers=headers)).json()["analog_task"]
    async with db_session.AsyncSessionLocal() as db:
        assert (await db.get(TrainerTask, uuid.UUID(out["id"]))).subtopic_title == COMMON


async def test_analog_is_from_the_same_subtopic_or_at_least_the_number(client, auth_headers):
    headers, _ = auth_headers
    task = await bank_task(6, DECIMAL)
    mistake = await fail(client, headers, task)

    async def analog():
        out = (await client.post(f"/api/v1/mistakes/{mistake}/review", headers=headers)).json()["analog_task"]
        async with db_session.AsyncSessionLocal() as db:
            return await db.get(TrainerTask, uuid.UUID(out["id"]))

    assert {(await analog()).subtopic_title for _ in range(8)} == {DECIMAL}
    rest = update(TrainerTask).where(TrainerTask.subtopic_title == DECIMAL, TrainerTask.id != task.id)
    async with db_session.AsyncSessionLocal() as db:      # в подтеме больше ничего нет
        await db.execute(rest.values(disabled_at=datetime.now(timezone.utc)))
        await db.commit()
    try:
        other = await analog()
    finally:
        async with db_session.AsyncSessionLocal() as db:
            await db.execute(rest.values(disabled_at=None))
            await db.commit()
    assert other.oge_number == 6 and other.subtopic_title == COMMON


async def test_journal_plan_and_recap_use_clear_names(client, auth_headers):
    headers, _ = auth_headers
    await fail(client, headers, await bank_task(6, DECIMAL))
    await fail(client, headers, await bank_task(12, "Линейные уравнения"))
    async with db_session.AsyncSessionLocal() as db:
        plain = await db.scalar(select(TrainerTask).where(TrainerTask.source == "bank").limit(1))
    await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": str(plain.id), "answer": "-99999"})
    rows = (await client.get("/api/v1/mistakes", headers=headers)).json()
    assert [(m["oge_number"], m["subtopic"]) for m in rows] == [
        (None, None), (12, "Выразить величину из формулы"), (6, DECIMAL)]
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        user.created_at = datetime.now(timezone.utc) - timedelta(days=30)      # новичку итог недели не собираем
        recap = await collect_recap(db, user, datetime.now(timezone.utc))
        titles = await number_titles(db)
    assert recap.mistake_topics == [plain.topic, "№12 · Выразить величину из формулы", f"№6 · {DECIMAL}"]
    assert titles[6] == "Дроби" and titles[9] == "Уравнения"

