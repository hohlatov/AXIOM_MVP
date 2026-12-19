"""Практика по шагам (app/api/v1/practice.py): наш сервер хранит её токены, проверяет доступ и пишет попытки.
Движок Валентины подменён: его поведение проверяют её тесты, здесь — наша обвязка."""
import pytest
from sqlalchemy import func, select

import app.db.session as db_session
from app.api.v1 import practice as practice_api
from app.core import ai_budget, ai_client
from app.core.config import settings
from app.models.practice import PracticeAttempt, PracticeState


class FakeEngine:
    """Движок с двумя номерами из открытых (6 с ветками, 7 без) и одним закрытым (9). Ответ «7» верный."""

    def __init__(self):
        self.calls: list[tuple[str, dict | None]] = []
        self.n = 0
        self.ai_used = False
        self.visual = None

    async def __call__(self, path, payload=None):
        self.calls.append((path, payload))
        if path == "catalogue":
            return {"numbers": [
                {"number": 6, "levels": [1, 2, 3], "branches": [{"id": "ordinary", "title": "Обыкновенные дроби", "stages": 14},
                                                                 {"id": "decimal", "title": "Десятичные дроби", "stages": 6},
                                                                 {"id": "mixed", "title": "Вместе", "stages": 7}]},
                {"number": 7, "levels": [1, 2, 3]},
                {"number": 9, "levels": [1, 2, 3], "branches": [{"id": "linear", "title": "Линейные"}]},
            ]}
        if path == "next":
            self.n += 1
            return {"id": f"card-{self.n}", "statement": "Вычисли $3+4$.", "graph_spec": self.visual,
                    "options": ["прямая", "парабола"], "unit_help": "Ответ дай числом.", "skill_id": "same_denominator", "skill": "Сложение",
                    "topic": "Дроби", "difficulty": payload["difficulty"], "answer_type": "number", "workspace_type": "short",
                    "context_token": f"ctx-{self.n}", "practice_branch": payload["branch"], "reason": ""}
        if path == "check":
            correct = payload["answer"] == "7"
            return {"correct": correct, "assessment": "correct" if correct else "incorrect",
                    "verdict": "Верно!" if correct else "Пока неверно.", "hint": "" if correct else "1. Сложи.",
                    "receipt": f"rc-{len(self.calls)}", "help_token": None if correct else "help-1",
                    "assisted": bool(payload.get("help_token")), "ai_used": self.ai_used,
                    **({} if correct else {"lesson": {"title": "Сложение", "steps": [{"action": "Сложи.", "detail": "Числа."}],
                                                      "rule": "Складывай.", "example": ["$1+1=2$"]}})}
        if path == "hint":
            return {"hint": "1. Сложи.", "lesson": {"title": "Сложение", "steps": [{"action": "Сложи."}]},
                    "help_token": "help-2", "ai_used": self.ai_used}
        if path == "progress":
            done = sum(1 for _ in payload["receipts"])
            return {"title": "Обыкновенные дроби", "percent": min(100, done), "completed_stages": 0, "current_stage": 1,
                    "remedial": False, "progress_token": f"pt-{done}",
                    "stages": [{"id": "same_denominator", "title": "Одинаковые знаменатели", "fraction": 0.5,
                                "completed": False, "current": True}]}
        if path == "blitz_catalogue":
            return {"task_ids": [f"oge-6-{i}" for i in range(1, 6)], "mastery_claim": False}
        if path == "blitz_tasks":
            return {"tasks": [{"id": f"oge-6-{i}", "condition": f"Вычислите: $${i}$$.", "answer": "секрет",
                               "subtopic_id": "1.2.6" if i <= 3 else "1.3.6"} for i in range(0, 6)]}
        if path == "blitz":
            assert [a["task_id"] for a in payload["answers"]] == [f"oge-6-{i}" for i in range(1, 6)]
            return {"results": [{"task_id": a["task_id"], "correct": a["answer"] == "1", "skipped": not a["answer"]}
                                for a in payload["answers"]]}
        raise AssertionError(path)


@pytest.fixture
def engine(monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "practice_numbers", "6,7,8")      # №9 остаётся закрытым
    monkeypatch.setattr(ai_client, "practice", fake)
    practice_api._catalogue_cache.update(at=0.0, data=None)
    practice_api._blitz_cache.update(at=0.0, data=None)
    yield fake
    practice_api._catalogue_cache.update(at=0.0, data=None)
    practice_api._blitz_cache.update(at=0.0, data=None)


async def test_closed_in_demo_mode(client, auth_headers):
    headers, _ = auth_headers
    assert (await client.get("/api/v1/practice/catalogue", headers=headers)).status_code == 404


async def test_needs_login(client, engine):
    assert (await client.get("/api/v1/practice/catalogue")).status_code == 401


async def test_catalogue_shows_only_open_numbers(client, auth_headers, engine):
    headers, _ = auth_headers
    data = (await client.get("/api/v1/practice/catalogue", headers=headers)).json()
    assert [n["number"] for n in data["numbers"]] == [6, 7]
    assert [b["id"] for b in data["numbers"][0]["branches"]] == ["ordinary", "decimal", "mixed"]
    assert data["numbers"][1]["branches"] == []
    assert (await client.get("/api/v1/practice/9/progress", headers=headers)).status_code == 404
    assert (await client.get("/api/v1/practice/6/progress?branch=nope", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/practice/7/progress?branch=ordinary", headers=headers)).status_code == 422


async def test_task_hides_tokens_and_resumes(client, auth_headers, engine):
    headers, _ = auth_headers
    task = (await client.post("/api/v1/practice/6/next", json={"branch": "decimal", "difficulty": 2}, headers=headers)).json()
    assert task["id"] == "card-1" and task["difficulty"] == 2
    assert task["options"] == ["прямая", "парабола"] and task["unit_help"] == "Ответ дай числом."
    assert "context_token" not in task and "skill_id" not in task
    assert engine.calls[-1][1]["branch"] == "decimal"
    progress = (await client.get("/api/v1/practice/6/progress?branch=decimal", headers=headers)).json()
    assert progress["task"]["id"] == "card-1" and "skill_id" not in progress["task"]
    # другая ветка — своё состояние
    other = (await client.get("/api/v1/practice/6/progress?branch=ordinary", headers=headers)).json()
    assert other["task"] is None


async def test_wrong_then_right_keeps_receipts_and_marks_help(client, auth_headers, engine):
    headers, _ = auth_headers
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    assert engine.calls[-1][1]["branch"] is None          # у №7 веток нет

    wrong = (await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": " 5 "}, headers=headers)).json()
    assert wrong["correct"] is False and wrong["hint"] == "1. Сложи."
    assert wrong["lesson"]["steps"] == [{"action": "Сложи.", "detail": "Числа.", "items": []}]
    assert wrong["progress"]["task"]["id"] == task["id"]   # задание остаётся, можно исправить

    right = (await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "7"}, headers=headers)).json()
    check_payload = [p for path, p in engine.calls if path == "check"][-1]
    assert check_payload["help_token"] == "help-1" and check_payload["context_token"] == "ctx-1"
    assert right["correct"] is True and right["progress"]["task"] is None

    async with db_session.AsyncSessionLocal() as db:
        state = await db.scalar(select(PracticeState))
        attempts = (await db.scalars(select(PracticeAttempt).order_by(PracticeAttempt.created_at))).all()
    assert len(state.receipts) == 2 and state.progress_token == "pt-2"
    assert [(a.answer, a.assessment, a.assisted) for a in attempts] == [("5", "incorrect", False), ("7", "correct", True)]
    assert attempts[0].skill_id == "same_denominator"


async def test_engine_never_gets_debug_fields(client, auth_headers, engine):
    headers, _ = auth_headers
    task = (await client.post("/api/v1/practice/7/next", json={"dev_stage_id": "x", "difficulty": 1}, headers=headers)).json()
    await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "7", "dev_accept_correct": True},
                      headers=headers)
    for _, payload in engine.calls:
        assert not any(k.startswith("dev_") for k in payload or {})


async def test_stale_task_and_empty_answer(client, auth_headers, engine):
    headers, _ = auth_headers
    first = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    await client.post("/api/v1/practice/7/next", json={}, headers=headers)
    stale = await client.post("/api/v1/practice/7/check", json={"task_id": first["id"], "answer": "7"}, headers=headers)
    assert stale.status_code == 409
    empty = await client.post("/api/v1/practice/7/check", json={"task_id": "card-2", "answer": "  "}, headers=headers)
    assert empty.status_code == 422


async def test_hint_marks_help_and_counts_model_calls(client, auth_headers, engine):
    headers, _ = auth_headers
    engine.ai_used = True
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    hint = (await client.post("/api/v1/practice/7/hint", json={"task_id": task["id"]}, headers=headers)).json()
    assert hint["hint"] == "1. Сложи." and hint["lesson"]["title"] == "Сложение"
    await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "5"}, headers=headers)
    assert [p for path, p in engine.calls if path == "check"][-1]["help_token"] == "help-2"
    usage = (await ai_budget.usage(1))[0]
    assert usage["hint"] == 2 and usage["all"] == 2


async def test_receipts_are_capped(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers
    monkeypatch.setattr(practice_api, "MAX_RECEIPTS", 3)
    for _ in range(5):
        task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
        await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "7"}, headers=headers)
    async with db_session.AsyncSessionLocal() as db:
        state = await db.scalar(select(PracticeState))
        count = await db.scalar(select(func.count()).select_from(PracticeAttempt))
    assert len(state.receipts) == 3 and count == 5


async def test_engine_down_is_503(client, auth_headers, engine, monkeypatch):
    headers, _ = auth_headers
    await client.get("/api/v1/practice/catalogue", headers=headers)   # каталог в кеше

    async def down(path, payload=None):
        raise ai_client.AIServiceError("down")
    monkeypatch.setattr(ai_client, "practice", down)
    resp = await client.post("/api/v1/practice/7/next", json={}, headers=headers)
    assert resp.status_code == 503 and "недоступна" in resp.json()["detail"]


async def test_blitz_tasks_have_no_answers(client, auth_headers, engine):
    headers, _ = auth_headers
    data = (await client.get("/api/v1/practice/6/blitz", headers=headers)).json()
    assert [t["id"] for t in data["tasks"]] == [f"oge-6-{i}" for i in range(1, 6)]
    assert set(data["tasks"][0]) == {"id", "statement"}


async def test_blitz_recommends_first_weak_group_and_logs_attempts(client, auth_headers, engine):
    headers, _ = auth_headers
    # обыкновенные все верно, в десятичных одна ошибка и один пропуск; порядок ответов любой
    answers = [{"task_id": "oge-6-5", "answer": ""}, {"task_id": "oge-6-4", "answer": "2"},
               *({"task_id": f"oge-6-{i}", "answer": "1"} for i in (3, 2, 1))]
    data = (await client.post("/api/v1/practice/6/blitz", json={"answers": answers}, headers=headers)).json()
    assert data["correct"] == 3 and data["total"] == 5 and data["recommended"] == "decimal"
    assert [(g["branch"], g["correct"], g["total"]) for g in data["groups"]] == [("ordinary", 3, 3), ("decimal", 0, 2)]
    assert data["results"][4] == {"task_id": "oge-6-5", "statement": "Вычислите: $$5$$", "answer": "",
                                  "correct": False, "skipped": True}
    async with db_session.AsyncSessionLocal() as db:
        attempts = (await db.scalars(select(PracticeAttempt))).all()
    assert sorted((a.task_id, a.assessment) for a in attempts) == [
        ("oge-6-1", "correct"), ("oge-6-2", "correct"), ("oge-6-3", "correct"), ("oge-6-4", "incorrect"), ("oge-6-5", "skipped")]
    assert {a.branch for a in attempts} == {"blitz"}


async def test_blitz_all_right_goes_to_mixed_and_needs_all_answers(client, auth_headers, engine):
    headers, _ = auth_headers
    every = [{"task_id": f"oge-6-{i}", "answer": "1"} for i in range(1, 6)]
    data = (await client.post("/api/v1/practice/6/blitz", json={"answers": every}, headers=headers)).json()
    assert data["correct"] == 5 and data["recommended"] == "mixed"
    wrong_first = [{"task_id": "oge-6-1", "answer": "9"}, *every[1:]]
    data = (await client.post("/api/v1/practice/6/blitz", json={"answers": wrong_first}, headers=headers)).json()
    assert data["recommended"] == "ordinary"
    short = await client.post("/api/v1/practice/6/blitz", json={"answers": every[:4]}, headers=headers)
    assert short.status_code == 422
    foreign = await client.post("/api/v1/practice/6/blitz", json={"answers": [*every[:4], {"task_id": "x", "answer": "1"}]},
                                headers=headers)
    assert foreign.status_code == 422


async def test_task_keeps_known_visuals_only(client, auth_headers, engine):
    headers, _ = auth_headers
    engine.visual = {"type": "triangle_practice", "points": {"A": [0, 0], "B": [4, 0], "C": [0, 3]}, "segments": [["A", "B"]]}
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    assert task["graph_spec"]["type"] == "triangle_practice"
    engine.visual = {"type": "script", "src": "x"}
    assert (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()["graph_spec"] is None
    engine.visual = {"type": "euler", "pad": "x" * 100_000}
    assert (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()["graph_spec"] is None


async def test_answer_notation_before_her_engine(client, auth_headers, engine):
    """Гипотеза E1: неоднозначная запись не уходит в её движок (422, попытки нет); распознанная уходит без «x =» и
    единиц, а у нас в попытке остаётся запись ученика как есть."""
    headers, _ = auth_headers
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    unclear = await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "7 0"}, headers=headers)
    assert unclear.status_code == 422 and unclear.json()["detail"]["code"] == "answer_ambiguous"
    assert not [p for path, p in engine.calls if path == "check"]

    right = (await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "x = 7 см"},
                               headers=headers)).json()
    assert right["correct"] is True
    assert [p for path, p in engine.calls if path == "check"][-1]["answer"] == "7"
    async with db_session.AsyncSessionLocal() as db:
        attempts = (await db.scalars(select(PracticeAttempt))).all()
    assert [a.answer for a in attempts] == ["x = 7 см"]


async def test_resent_answer_with_the_same_key_is_checked_once(client, auth_headers, engine):
    """Гипотеза E3: ответ дошёл, ответ сервера — нет, ученик отправил тот же ответ снова. Вторая попытка не пишется,
    движок второй раз не вызывается, результат тот же. Новый ключ — новая попытка, как раньше."""
    import uuid
    headers, _ = auth_headers
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    key = {**headers, "Idempotency-Key": str(uuid.uuid4())}
    body = {"task_id": task["id"], "answer": "5"}
    first = await client.post("/api/v1/practice/7/check", json=body, headers=key)
    checks = sum(1 for path, _ in engine.calls if path == "check")
    again = await client.post("/api/v1/practice/7/check", json=body, headers=key)
    assert first.status_code == again.status_code == 200 and again.json() == first.json()
    assert sum(1 for path, _ in engine.calls if path == "check") == checks
    assert (await client.post("/api/v1/practice/7/check", json=body,
                              headers={**headers, "Idempotency-Key": str(uuid.uuid4())})).status_code == 200
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(PracticeAttempt)) == 2


async def test_ask_about_task_uses_chat_budget_and_marks_help(client, auth_headers, engine, monkeypatch):
    """«Спросить ИИ»: билет из лимита вопросов; без ответа модели он возвращается; решение дальше — с помощью."""
    headers, _ = auth_headers
    log = []

    async def take(kind, user_id):
        log.append(f"take {kind}")
        return None, 1

    async def refund(kind, user_id):
        log.append(f"refund {kind}")
    monkeypatch.setattr(ai_budget, "take", take)
    monkeypatch.setattr(ai_budget, "refund", refund)
    real = engine.__call__

    async def with_ask(path, payload=None):
        if path == "ask":
            engine.calls.append((path, payload))
            return {"reply": "Посмотри на знаменатели.", "ai_used": len(log) < 2, "help_token": "help-9"}
        return await real(path, payload)
    monkeypatch.setattr(ai_client, "practice", with_ask)
    task = (await client.post("/api/v1/practice/7/next", json={}, headers=headers)).json()
    body = {"task_id": task["id"], "question": "Почему так?", "dialogue": [{"question": "a", "reply": "b"}]}
    assert (await client.post("/api/v1/practice/7/ask", json=body, headers=headers)).json() == {"reply": "Посмотри на знаменатели."}
    assert engine.calls[-1][1]["dialogue"] == [{"question": "a", "reply": "b"}]
    await client.post("/api/v1/practice/7/ask", json=body, headers=headers)
    assert log == ["take chat", "take chat", "refund chat"]
    await client.post("/api/v1/practice/7/check", json={"task_id": task["id"], "answer": "7"}, headers=headers)
    assert [p for path, p in engine.calls if path == "check"][-1]["help_token"] == "help-9"


def test_context_takes_only_our_images():
    """Условие заданий 1–5: картинка — только из нашей папки, чужой адрес не проходит."""
    raw = {"text": "План [IMAGE]", "images": [{"url": "/task-assets/paper.png", "caption": "Листы"}, {"url": "https://evil.example/x.png"}],
           "table": {"headers": ["a"], "rows": [[1], "мусор"]}}
    assert practice_api._context(raw) == {"text": "План [IMAGE]", "images": [{"url": "/oge/paper.png", "caption": "Листы"}],
                                          "table": {"headers": ["a"], "rows": [["1"]], "caption": ""}}
    assert practice_api._context(None) is None
