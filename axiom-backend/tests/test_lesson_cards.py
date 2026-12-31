"""Занятие «Пути» на карточках движка Валентины (app/core/lesson_cards.py, app/api/v1/lessons.py).
Её движок подменён: что он выбирает и как проверяет, охраняют её тесты и наш tests/test_lesson_api.py в axiom-ai;
здесь — ход занятия, состояние, попытки, XP и запасной путь на нашем банке."""
import pytest
from sqlalchemy import select, update

from app.core import ai_client
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.practice import PracticeAttempt
from app.models.user import User
from tests.test_learning import _answers, _path_tasks  # noqa: F401 — пул нашего банка для запасного пути

TARGET, BASE = "solve_linear", "move_terms"
TOPIC_LESSON = {"id": "9-01", "title": "Линейные уравнения: перенос и скобки", "goal": "Научишься решать ax+b=0.",
                "opening": {"situation": "Такси: посадка 100 ₽ и 20 ₽ за км.", "question": "Сколько км за 300 ₽?",
                            "answer": "$100+20x=300$, $x=10$.", "bridge": "Это линейное уравнение."},
                "intro": [{"title": "Перенос", "text": "Слагаемое переходит в другую часть с другим знаком."}],
                "mistake": "Забывают сменить знак при переносе.", "summary": ["Переноси со сменой знака."],
                "stages": [{"skill_id": BASE, "title": "переносить"}, {"skill_id": TARGET, "title": "решать"}],
                "unknown_field": "игнорируется"}


class FakeLessonEngine:
    """Цель — «решать ax+b=0» с предпосылкой «переносить слагаемые». Ответ «7» верный."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.n = 0
        self.down = False
        self.max_seen = 10_000          # больше виденных — «новых карточек навыка нет»
        self.topic_lesson = TOPIC_LESSON
        self.worked_id = None           # какую карточку показать примером; None — свою, ни с чем не совпадающую

    def cards(self) -> list[dict]:
        return [p for path, p in self.calls if path == "lesson_card"]

    async def __call__(self, path, payload=None):
        self.calls.append((path, payload))
        if self.down:
            raise ai_client.AIServiceError("down")
        if path == "lesson_target":
            return {"number": 9, "branch": "guided", "skill_id": TARGET, "skill": "решать ax+b=0", "repeated": False,
                    "prerequisite": {"skill_id": BASE, "skill": "переносить слагаемые"}, "lesson_id": "x",
                    "topic_lesson": self.topic_lesson}
        if path == "lesson_card":
            if len(payload["seen"]) > self.max_seen:
                return {"task": None}
            self.n += 1
            cid = f"kb:{payload['skill_id']}:{self.n}"
            return {"task": {"id": cid, "statement": "Реши $x+3=10$.", "skill_id": payload["skill_id"], "skill": "навык",
                             "topic": "Уравнения", "difficulty": payload["level"], "answer_type": "number",
                             "workspace_type": "short", "context_token": f"ctx-{cid}", "practice_branch": "guided",
                             "answer": "секрет"}}
        if path == "lesson_explain":
            return {"skill_id": payload["skill_id"], "skill": "навык",
                    "theory": {"title": "Линейное уравнение", "rule": "Перенеси и раздели.",
                               "steps": [{"action": "Перенеси числа вправо.", "detail": ""}], "example": ["$x+1=2$"]},
                    "worked": {"id": self.worked_id or f"w-{len(self.calls)}", "statement": "Реши $x+1=2$.", "solution": "$x=1$", "answer": "1"}}
        if path == "check":
            correct = payload["answer"] == "7"
            return {"correct": correct, "assessment": "correct" if correct else "incorrect",
                    "verdict": "Верно!" if correct else "Пока неверно: проверь перенос.",
                    "hint": "" if correct else "1. Перенеси 3 вправо.", "receipt": f"rc-{payload['task_id']}",
                    "help_token": None if correct else "help-1", "assisted": bool(payload.get("help_token")),
                    "ai_used": False,
                    **({} if correct else {"lesson": {"title": "Перенос", "steps": [{"action": "Перенеси.", "detail": ""}],
                                                      "rule": "Меняй знак.", "example": []}})}
        raise AssertionError(path)


@pytest.fixture
def engine(monkeypatch):
    fake = FakeLessonEngine()
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "lesson_cards_enabled", True)
    monkeypatch.setattr(ai_client, "practice", fake)
    return fake


@pytest.fixture
def headers(auth_headers):
    return auth_headers[0]


async def post(client, headers, url, json=None, expect=200):
    resp = await client.post(url, headers=headers, json=json)
    assert resp.status_code == expect, resp.text
    return resp.json()


async def step_of(client, headers, lid):
    resp = await client.get(f"/api/v1/lessons/{lid}/next", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def answer(client, headers, lid, step, value, retry=False, expect=200):
    return await post(client, headers, f"/api/v1/lessons/{lid}/answer",
                      {"card_id": step["card"]["id"], "answer": value, "retry": retry}, expect)


async def test_card_lesson_passes_and_is_recorded(client, headers, engine):
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    assert step["phase"] == "check" and step["task"] is None and step["card"]["statement"]
    assert step["skill"] == "решать ax+b=0" and "answer" not in step["card"]      # эталон ученику не уходит
    # урок каталога Валентины с навыком цели: вступление, теория, ошибка, итог — как пришли из её движка
    lesson = step["topic_lesson"]
    assert lesson["title"] == TOPIC_LESSON["title"] and lesson["opening"]["question"] == "Сколько км за 300 ₽?"
    assert lesson["intro"][0]["title"] == "Перенос" and lesson["mistake"] and "unknown_field" not in lesson
    while step["phase"] == "check":
        out = await answer(client, headers, lid, step, "7")
        assert out["is_correct"] is None and out["verdict"] is None                # чек — разведка
        step = await step_of(client, headers, lid)
    # чек: предпосылка на простом, затем цель на трёх уровнях
    assert [(c["skill_id"], c["level"]) for c in engine.cards()] == [(BASE, 1), (TARGET, 1), (TARGET, 2), (TARGET, 3)]
    assert step["phase"] == "branch" and step["branch"]["kind"] == "strong"

    step = await post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "confirm"})
    while step["phase"] == "control":
        out = await answer(client, headers, lid, step, "7")
        assert out["is_correct"] is True and out["xp_awarded"] > 0
        step = await step_of(client, headers, lid)
    assert [(c["level"], c["related"]) for c in engine.cards()[4:]] == [(2, "none"), (2, "transfer"), (3, "transfer")]
    assert step["phase"] == "done" and step["outcome"] == "passed"
    # выданные карточки не повторяются: каждая следующая знает все прошлые
    assert all(set(engine.cards()[i - 1]["seen"]) < set(engine.cards()[i]["seen"]) for i in range(2, 7))

    summary = await post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["tasks_answered"] == 7 and summary["correct_answers"] == 7 and summary["xp_earned"] > 0
    assert summary["status_after"] == "mastered"
    assert summary["topic_lesson"]["summary"] == ["Переноси со сменой знака."]       # «Главное из урока» в итоге
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(PracticeAttempt).where(PracticeAttempt.session_id == lid))).all()
    assert len(rows) == 7 and {r.number for r in rows} == {9} and rows[0].session_block in ("check", "control")

    # следующий урок по теме отдаёт её движку квитанции этого урока — цель выбирается по истории
    await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    target_calls = [p for path, p in engine.calls if path == "lesson_target"]
    assert len(target_calls[-1]["receipts"]) == 7


async def test_training_adapts_like_valentinas_scheme(client, headers, engine):
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    while step["phase"] == "check":
        await answer(client, headers, lid, step, "1")
        step = await step_of(client, headers, lid)
    branch = step["branch"]
    assert branch["kind"] == "zero" and branch["theory"]["rule"] and branch["example"]["explanation"] == "$x=1$"
    assert "explain_again" in branch["actions"]
    step = await post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    assert step["phase"] == "training" and engine.cards()[-1]["related"] == "base"
    # разобранная карточка заданием не выдаётся: её решение ученик уже видел
    worked = [p for path, p in engine.calls if path == "lesson_explain"]
    assert worked and engine.cards()[-1]["seen"] and any(s.startswith("w-") for s in engine.cards()[-1]["seen"])

    # ошибка → разбор → верно со второй попытки: «с помощью», в серию и результаты блока не идёт
    wrong = await answer(client, headers, lid, step, "1")
    assert wrong["is_correct"] is False and wrong["verdict"].startswith("Пока неверно") and wrong["lesson"]["rule"]
    again = await answer(client, headers, lid, step, "7", retry=True)
    assert again["is_correct"] is True
    async with AsyncSessionLocal() as db:
        last = (await db.scalars(select(PracticeAttempt).where(PracticeAttempt.session_id == lid)
                                 .order_by(PracticeAttempt.created_at.desc()))).first()
    assert last.assisted and last.session_block == "retry"
    await answer(client, headers, lid, step, "7", retry=True, expect=409)             # второй повтор нельзя

    # ошибка повторилась (две подряд) — следующая карточка проверяет предпосылку, верный ответ возвращает к цели
    step = await step_of(client, headers, lid)
    await answer(client, headers, lid, step, "1")
    step = await step_of(client, headers, lid)
    assert step["card"]["skill"] and engine.cards()[-1]["skill_id"] == BASE and engine.cards()[-1]["level"] == 1
    await answer(client, headers, lid, step, "7")
    await step_of(client, headers, lid)
    assert engine.cards()[-1]["skill_id"] == TARGET


async def test_engine_down_mid_lesson_keeps_state(client, headers, engine):
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    engine.down = True
    await answer(client, headers, lid, step, "7", expect=503)
    engine.down = False
    again = await step_of(client, headers, lid)
    assert again["card"]["id"] == step["card"]["id"] and again["progress"]["check"]["done"] == 0


async def test_falls_back_to_our_bank(client, headers, engine, monkeypatch):
    engine.down = True                                    # сервис недоступен — занятие на нашем банке
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    assert step["card"] is None and step["task"]["question"]
    answers = await _answers()
    out = await post(client, headers, f"/api/v1/lessons/{step['id']}/answer",
                     {"task_id": step["task"]["id"], "answer": answers[step["task"]["id"]]})
    assert out["is_correct"] is None
    await post(client, headers, f"/api/v1/lessons/{step['id']}/answer",           # карточку в такой урок не принять
               {"card_id": "kb:x:1", "answer": "7"}, expect=409)


async def test_topics_without_cards_and_disabled_flag_use_our_bank(client, headers, engine, monkeypatch):
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    assert step["card"] is None and step["task"] and not engine.calls
    await post(client, headers, f"/api/v1/lessons/{step['id']}/finish")
    monkeypatch.setattr(settings, "lesson_cards_enabled", False)
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    assert step["card"] is None and step["task"] and not engine.calls


async def test_control_group_sees_only_right_or_wrong(client, headers, engine):
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).values(experiment_group="control"))
        await db.commit()
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    while step["phase"] == "check":
        await answer(client, headers, lid, step, "1")
        step = await step_of(client, headers, lid)
    assert step["branch"]["theory"] is None and step["branch"]["example"] is None
    assert step["topic_lesson"] is None                                       # тексты урока — тоже помощь
    step = await post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    out = await answer(client, headers, lid, step, "1")
    assert out["is_correct"] is False and out["verdict"]                     # «верно/неверно» остаётся
    assert out["hint"] in (None, "") and out["lesson"] is None


async def test_cards_from_past_lessons_come_back_when_new_ones_run_out(client, headers, engine):
    async with AsyncSessionLocal() as db:
        uid = (await db.scalars(select(User.id))).first()
        db.add_all([PracticeAttempt(user_id=uid, number=9, task_id=f"kb:old:{i}", answer="1", assessment="incorrect")
                    for i in range(5)])
        await db.commit()
    engine.max_seen = 3
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    assert step["phase"] == "check" and step["card"]                     # урок не обрывается
    first, second = engine.cards()[0]["seen"], engine.cards()[1]["seen"]
    assert len(first) == 5 and second == []                              # сперва без прошлых, потом — разрешили их


async def test_lesson_without_catalog_lesson_runs_as_before(client, headers, engine):
    # у навыка нет урока в каталоге (или формат сломан) — занятие идёт как прежде, без текстов урока
    for broken in (None, {"title": "без id"}, "строка"):
        engine.topic_lesson = broken
        step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
        assert step["phase"] == "check" and step["card"] and step["topic_lesson"] is None
        await post(client, headers, f"/api/v1/lessons/{step['id']}/finish")
