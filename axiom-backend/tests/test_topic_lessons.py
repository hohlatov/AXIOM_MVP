"""Раздел «Уроки» (app/api/v1/topic_lessons.py): урок и его токены хранит наш сервер, счёт и зачёт считает он же.
Движок Валентины подменён: его поведение проверяют её тесты, здесь — наша обвязка."""
import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, update

import app.db.session as db_session
from app.api.v1 import practice as practice_api
from app.api.v1 import topic_lessons as api
from app.core import ai_budget, ai_client
from app.core.config import settings
from app.models.practice import PracticeAttempt
from app.models.session import LearningSession
from app.models.user import User

URL = "/api/v1/topic-lessons"


def task(id_, **extra):
    return {"id": id_, "statement": "Вычисли $3+4$.", "skill_id": "s1", "skill": "Сложение", "topic": "Дроби", "difficulty": 1,
            "answer_type": "number", "workspace_type": "short", "requires_solution": False,
            "context_token": f"ctx-{id_}", "practice_branch": "guided", **extra}


def summary(id_, number=6):
    return {"id": id_, "number": number, "title": f"Урок {id_}", "goal": "Научишься.", "minutes": 22,
            "stages": [{"skill_id": "s1", "title": "Сложение"}]}


class FakeEngine:
    """Ответ «7» верный. Урок: разминка, один этап из двух блоков, итог из двух заданий."""

    def __init__(self):
        self.calls = []

    def last(self, path):
        return [p for x, p in self.calls if x == path][-1]

    async def __call__(self, path, payload=None):
        self.calls.append((path, payload))
        if path == "topic_lessons":
            return {"version": 1, "numbers": [{"number": 6, "lessons": [summary("6-1"), summary("6-2")]}]}
        if path == "topic_recommend":
            return {"recommended": {**summary("6-1"), "reasons": ["следующий урок по порядку"], "state": "new"},
                    "alternatives": [{**summary("6-2"), "reasons": [], "state": "new"}], "states": {"6-1": "new", "6-2": "new"}}
        if path == "topic_build":
            if payload["lesson_id"] == "nope":
                raise ai_client.PracticeRejected("Такого урока нет. Выбери урок из списка.")
            return {"lesson_id": payload["lesson_id"], "number": 6, "title": "Сложение дробей", "goal": "Научишься.", "minutes": 22,
                    "part2": False, "opening": {"situation": "a", "question": "b", "answer": "c", "bridge": "d"},
                    "intro": [{"title": "t", "text": "x"}], "model_solution": None, "mistake": "Складывают знаменатели.",
                    "summary": ["Приведи к общему знаменателю."], "warmup": [task("w1")],
                    "stages": [{"skill_id": "s1", "title": "Сложение",
                                "theory": {"title": "Правило", "rule": "Складывай.", "steps": [{"action": "Сложи.", "items": ["раз"]}],
                                           "example": ["$1+1=2$", {"top": "12", "operator": "+", "bottom": "3", "result": "15"}],
                                           "formula": "$a+b$"},
                                "theory_task": None,
                                "worked": {"statement": "Реши.", "solution": "Шаг.\nОтвет: 5", "steps": ["Шаг.", "Ответ: 5"], "answer": "5"},
                                "blocks": [{"level": "basic", "title": "Тренировка", "advance_after": 2, "tasks": [task("b1"), task("b2")]},
                                           {"level": "harder", "title": "Задачи посложнее", "advance_after": 2,
                                            "tasks": [task("h1", requires_solution=True)]}]}],
                    "final": [task("f1"), task("f2")], "next": None}
        if path == "check":
            ok = payload["answer"] == "7"
            return {"correct": ok, "assessment": "correct" if ok else "incorrect", "verdict": "Верно!" if ok else "Пока неверно.",
                    "receipt": f"rc-{len(self.calls)}", "assisted": bool(payload["help_token"]), "help_token": None if ok else "x"}
        if path == "hint":
            return {"hint": "Сложи.", "lesson": {"title": "Правило", "steps": [{"action": "Сложи."}]}, "help_token": "help-1"}
        if path == "ask":
            return {"reply": "Посмотри на знаменатели.", "ai_used": True, "help_token": "help-2"}
        raise AssertionError(path)


@pytest.fixture
def engine(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(ai_client, "practice", fake)
    api._catalogue_cache.update(at=0.0, data=None)
    practice_api._catalogue_cache.update(at=0.0, data=None)
    yield fake
    api._catalogue_cache.update(at=0.0, data=None)


async def begin(client, headers, lesson_id="6-1"):
    r = await client.post(URL, json={"lesson_id": lesson_id}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def answer(client, headers, lesson, task_id, value="7", **extra):
    r = await client.post(f"{URL}/{lesson['id']}/check", json={"task_id": task_id, "answer": value, **extra}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def sessions():
    async with db_session.AsyncSessionLocal() as db:
        return (await db.scalars(select(LearningSession).order_by(LearningSession.started_at))).all()


async def test_needs_login(client, engine):
    assert (await client.get(URL)).status_code == 401


async def test_closed_without_engine_and_for_control(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(User).values(experiment_group="control"))
        await db.commit()
    assert (await client.get(URL, headers=headers)).status_code == 404
    assert (await client.post(URL, json={"lesson_id": "6-1"}, headers=headers)).status_code == 404
    monkeypatch.setattr(settings, "ai_service_mock", True)
    assert (await client.get(URL, headers=headers)).status_code == 404


async def test_recommendation_and_catalogue(client, auth_headers, engine):
    headers, _ = auth_headers
    data = (await client.get(URL, headers=headers)).json()
    assert data["recommended"]["id"] == "6-1" and data["recommended"]["why"] == ["следующий урок по порядку"]
    assert [x["id"] for x in data["alternatives"]] == ["6-2"] and data["current"] is None
    assert engine.last("topic_recommend") == {"attempts": [], "oge": [], "placement": None, "completed": []}
    numbers = (await client.get(f"{URL}/catalogue", headers=headers)).json()["numbers"]
    assert [x["id"] for x in numbers[0]["lessons"]] == ["6-1", "6-2"]


@pytest.mark.parametrize("checked, risk", [(2, False), (5, True)])
async def test_recommendation_gets_geometry_risk_only_when_all_five_are_checked(client, auth_headers, engine, checked, risk):
    headers, _ = auth_headers
    result = {"numbers": [{"number": 15, "status": "strong"}], "geometry": {"checked": checked, "risk": True}}
    async with db_session.AsyncSessionLocal() as db:
        db.add(LearningSession(user_id=(await db.scalar(select(User))).id, subject="math", mode="placement", status="completed",
                               plan={"result": result, "scores": {}}, finished_at=datetime.now(timezone.utc)))
        await db.commit()
    await client.get(URL, headers=headers)
    assert engine.last("topic_recommend")["placement"] == {"numbers": {"15": "strong"}, "geometry_risk": risk}


async def test_lesson_hides_tokens_and_resumes_on_the_same_step(client, auth_headers, engine):
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    text = json.dumps(lesson)
    assert "ctx-" not in text and "skill_id\": \"s1\", \"skill\"" not in text
    stage = lesson["stages"][0]
    assert stage["rule"]["example"][1] == {"top": "12", "operator": "+", "bottom": "3", "result": "15"}
    assert stage["rule"]["steps"][0]["items"] == ["раз"] and stage["rule"]["formula"] == "$a+b$"
    assert stage["worked"]["steps"] == ["Шаг.", "Ответ: 5"] and stage["worked"]["answer"] == ""   # ответ уже в решении
    place = {"step": 3, "index": 1, "results": [True]}
    assert (await client.put(f"{URL}/{lesson['id']}/position", json=place, headers=headers)).status_code == 204
    again = (await client.get(f"{URL}/current", headers=headers)).json()
    assert again["id"] == lesson["id"] and again["position"] == place
    assert (await begin(client, headers))["id"] == lesson["id"]          # тот же урок — продолжение, а не новый
    assert (await client.get(URL, headers=headers)).json()["current"]["step"] == 3


async def test_late_save_does_not_move_the_lesson_back(client, auth_headers, engine):
    """Сохранения места приходят не по порядку: более раннее место не затирает позднее."""
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    assert lesson["position"] == {"step": 0, "index": 0, "results": []}

    async def save(step: int, index: int, results: list[bool]) -> dict:
        place = {"step": step, "index": index, "results": results}
        assert (await client.put(f"{URL}/{lesson['id']}/position", json=place, headers=headers)).status_code == 204
        return (await client.get(f"{URL}/current", headers=headers)).json()["position"]

    kept = {"step": 3, "index": 1, "results": [True]}
    assert await save(3, 1, [True]) == kept
    assert await save(2, 0, []) == kept                  # опоздал прошлый шаг
    assert await save(2, 5, [False] * 5) == kept         # номер задания прошлого шага не важен
    assert await save(3, 0, []) == kept                  # опоздало прошлое задание того же шага
    assert await save(3, 2, [True, False]) == {"step": 3, "index": 2, "results": [True, False]}
    assert await save(4, 0, []) == {"step": 4, "index": 0, "results": []}

    assert (await client.post(f"{URL}/{lesson['id']}/abandon", headers=headers)).status_code == 204
    assert (await begin(client, headers))["position"]["step"] == 0       # новый урок — с начала


async def test_score_is_counted_by_server(client, auth_headers, engine):
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    finish = f"{URL}/{lesson['id']}/finish"
    assert (await client.post(finish, headers=headers)).status_code == 409          # ничего не решено
    assert (await answer(client, headers, lesson, "b1"))["first_try"] is True
    assert (await client.post(finish, headers=headers)).status_code == 409          # итог не решён
    assert (await answer(client, headers, lesson, "f1", "5"))["first_try"] is False
    assert (await answer(client, headers, lesson, "f1"))["first_try"] is False       # верно, но не с первой попытки
    assert (await answer(client, headers, lesson, "f2"))["first_try"] is True
    assert engine.last("check")["context_token"] == "ctx-f2"
    assert (await client.post(finish, headers=headers)).json() == {"correct": 1, "total": 2}
    assert (await client.post(finish, headers=headers)).status_code == 409

    s = (await sessions())[0]
    assert s.status == "completed" and s.plan["outcome"] == "passed" and "lesson" not in s.plan and "tokens" not in s.plan
    async with db_session.AsyncSessionLocal() as db:
        rows = (await db.scalars(select(PracticeAttempt).order_by(PracticeAttempt.created_at))).all()
    assert [(a.task_id, a.assessment) for a in rows] == [("b1", "correct"), ("f1", "incorrect"), ("f1", "correct"), ("f2", "correct")]
    assert all(a.session_id == s.id and a.session_block == "topic" and a.number == 6 for a in rows)

    await client.get(URL, headers=headers)                                           # подбор знает о пройденном уроке и ответах
    sent = engine.last("topic_recommend")
    assert len(sent["attempts"]) == 4 and all(a["ts"] > 0 for a in sent["attempts"])
    assert [(c["lesson_id"], c["correct"], c["total"]) for c in sent["completed"]] == [("6-1", 1, 2)]


async def test_finished_lesson_gives_coins_and_counts_for_quests(client, auth_headers, engine):
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    for t in ("f1", "f2"):
        await answer(client, headers, lesson, t)
    await client.post(f"{URL}/{lesson['id']}/finish", headers=headers)
    game = (await client.get("/api/v1/game", headers=headers)).json()
    assert game["today_stats"]["lessons"] == 1 and game["coins"] > 0


async def test_hint_and_question_make_answer_assisted(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers
    taken = []

    async def take(kind, user_id):
        taken.append(kind)
        return None, 1
    monkeypatch.setattr(ai_budget, "take", take)
    lesson = await begin(client, headers)
    hint = (await client.post(f"{URL}/{lesson['id']}/hint", json={"task_id": "f1"}, headers=headers)).json()
    assert hint["lesson"]["steps"][0]["action"] == "Сложи."
    assert (await answer(client, headers, lesson, "f1"))["first_try"] is False
    ask = await client.post(f"{URL}/{lesson['id']}/ask", json={"task_id": "f2", "question": "Почему?"}, headers=headers)
    assert ask.json() == {"reply": "Посмотри на знаменатели."} and taken == ["chat"]
    assert engine.last("ask")["context_token"] == "ctx-f2"
    assert (await answer(client, headers, lesson, "f2"))["first_try"] is False
    # запись решения части 2 проверяет модель — нужен билет
    await answer(client, headers, lesson, "h1", solution="3+4=7")
    assert taken == ["chat", "skill_check"] and engine.last("check")["solution"] == "3+4=7"


async def test_solution_check_respects_daily_limit(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers

    async def take(kind, user_id):
        return "user", 10
    monkeypatch.setattr(ai_budget, "take", take)
    lesson = await begin(client, headers)
    r = await client.post(f"{URL}/{lesson['id']}/check", json={"task_id": "h1", "answer": "7", "solution": "x"}, headers=headers)
    assert r.status_code == 429
    assert not [p for p, _ in engine.calls if p == "check"]


async def test_other_lesson_replaces_current_and_stays_unpassed(client, auth_headers, engine):
    headers, _ = auth_headers
    first = await begin(client, headers)
    await answer(client, headers, first, "b1")
    second = await begin(client, headers, "6-2")
    assert (await client.get(f"{URL}/current", headers=headers)).json()["id"] == second["id"]
    assert (await client.post(f"{URL}/{second['id']}/abandon", headers=headers)).status_code == 204
    assert (await client.get(f"{URL}/current", headers=headers)).json() is None
    assert [s.status for s in await sessions()] == ["abandoned", "abandoned"]
    await client.get(URL, headers=headers)
    sent = engine.last("topic_recommend")
    assert sent["completed"] == [] and len(sent["attempts"]) == 1           # решённое до смены урока не пропало


async def test_errors(client, auth_headers, engine):
    headers, _ = auth_headers
    assert (await client.post(URL, json={"lesson_id": "nope"}, headers=headers)).status_code == 422
    lesson = await begin(client, headers)
    base = f"{URL}/{lesson['id']}"
    assert (await client.post(f"{base}/check", json={"task_id": "чужое", "answer": "7"}, headers=headers)).status_code == 404
    assert (await client.post(f"{base}/check", json={"task_id": "b1", "answer": " "}, headers=headers)).status_code == 422
    assert (await client.put(f"{base}/position", json={"step": 999}, headers=headers)).status_code == 422


async def test_lesson_is_private(client, auth_headers, engine):
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    client.cookies.clear()
    who = {"email": "other@example.com", "password": "testpassword123"}
    await client.post("/api/v1/auth/register", json={**who, "grade": 9, "parental_consent": True})
    token = (await client.post("/api/v1/auth/login", json=who)).json()["access_token"]
    client.cookies.clear()
    other = {"Authorization": f"Bearer {token}"}
    assert (await client.post(f"{URL}/{lesson['id']}/check", json={"task_id": "b1", "answer": "7"}, headers=other)).status_code == 404


async def test_repeat_with_same_key_is_one_attempt(client, auth_headers, engine):
    headers, _ = auth_headers
    lesson = await begin(client, headers)
    keyed = {**headers, "Idempotency-Key": "6f2b1c9e-6c3a-4c53-9d60-6a3c5b0f1a11"}
    body = {"task_id": "b1", "answer": "7"}
    a = await client.post(f"{URL}/{lesson['id']}/check", json=body, headers=keyed)
    b = await client.post(f"{URL}/{lesson['id']}/check", json=body, headers=keyed)
    assert a.json() == b.json()
    async with db_session.AsyncSessionLocal() as db:
        assert len((await db.scalars(select(PracticeAttempt))).all()) == 1
