"""Входная диагностика по номерам ОГЭ на движке Валентины (app/core/placement_oge.py, app/api/v1/path.py).
Её движок подменён: что он выбирает и как проверяет, охраняют её tests/test_placement.py и наш tests/test_placement_api.py
в axiom-ai; здесь — хранение сида и ответов, показ заданий из нашего банка, итог, отметки тем пути и запасной путь."""
import re
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import select, update

import app.db.session as db_session
from app.api.v1.topic_lessons import _evidence
from app.content import oge_import
from app.core import ai_client
from app.core import placement_oge as PO
from app.core.config import settings
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt
from app.models.user import User
from tests.test_learning import _path_tasks  # noqa: F401 — пул нашего банка для прежней диагностики

BANK = oge_import.load_bank()
OGE9 = next(t for t in BANK["tasks"] if t["oge_number"] == 9 and not t.get("hidden"))


@pytest_asyncio.fixture(autouse=True)
async def oge_bank(_setup_database):
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)


class FakePlacement:
    """Три вопроса: №9 (ОГЭ, есть в нашем банке) → №9 второй (ОГЭ, ключа нет в банке) → №13 проба. Верный ответ — «1»."""

    QUESTIONS = [
        {"id": "oge:t9a", "kind": "oge", "number": 9, "step": "oge1", "reason": "Задание в формате ОГЭ.",
         "number_title": "Уравнения", "bank_key": OGE9["external_id"], "task": {"id": "t9a", "condition": "у неё"}},
        {"id": "oge:t9b", "kind": "oge", "number": 9, "step": "oge2", "reason": "Ещё одно задание этого номера.",
         "number_title": "Уравнения", "bank_key": "oge-9-нет-в-банке",
         "task": {"id": "t9b", "condition": "Решите уравнение $x^2=4$.", "options": None, "answer_format": "Корни через ;"}},
        {"id": "probe:c13", "kind": "probe", "number": 13, "step": "probe", "reason": "Более простое задание.",
         "number_title": "Неравенства",
         "task": {"id": "c13", "statement": "Реши $x>2$?", "skill": "s", "difficulty": 1, "answer_type": "interval",
                  "graph_spec": {"type": "number_line"}, "unit_help": "Промежутком", "context_token": "секрет"}},
    ]

    def __init__(self):
        self.calls: list[dict] = []
        self.down = False
        self.version = "placement-v1"

    def result(self, answers):
        right = [a["answer"] == "1" for a in answers]
        numbers = []
        if answers:
            numbers.append({"number": 9, "title": "Уравнения", "status": "strong" if all(right[:2]) and len(right) > 1
                            else "basic" if right[0] else "gap", "status_title": "…", "note": "…"})
        if len(answers) == 3:
            numbers.append({"number": 13, "title": "Неравенства", "status": "partial" if right[2] else "gap",
                            "status_title": "…", "note": "…"})
        numbers.append({"number": 16, "title": "Окружность", "status": "not_checked", "status_title": "Не проверено"})
        route = [x for x in numbers if x["status"] in ("gap", "partial", "basic")]
        return {"numbers": numbers, "checked_numbers": len(numbers) - 1, "expected_points": 1.1, "max_points": len(numbers) - 1,
                "level": {"id": "basic", "title": "Базовый", "share": 0.5}, "geometry": {"expected_points": 0, "checked": 0, "risk": False},
                "route": [{k: x[k] for k in ("number", "title", "status", "status_title")} for x in route],
                "summary": "Вы, вероятно, решите около 1.", "mastery_claim": False}

    async def __call__(self, path, payload=None):
        assert path == "placement_step"
        self.calls.append(payload)
        if self.down:
            raise ai_client.AIServiceError("down")
        if payload.get("version") not in (None, self.version):
            raise ai_client.PracticeRejected("Версия диагностики изменилась. Начните проверку заново.")
        answers = payload["answers"]
        for a, q in zip(answers, self.QUESTIONS):
            if a["question_id"] != q["id"]:
                raise ai_client.PracticeRejected("История диагностики нарушена.")
        complete = len(answers) >= len(self.QUESTIONS) or payload.get("finish")
        data = {"version": "placement-v1", "seed": payload.get("seed") or 42, "answered": len(answers), "complete": complete,
                "mastery_claim": False, "question": None}
        if complete:
            data["result"] = self.result(answers)
        else:
            data["question"] = {**self.QUESTIONS[len(answers)], "progress": {"number_index": 1 + len(answers) // 2,
                                                                           "numbers_total": 14, "answered": len(answers)}}
        return data


@pytest.fixture
def engine(monkeypatch):
    fake = FakePlacement()
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "oge_placement_enabled", True)
    monkeypatch.setattr(ai_client, "practice", fake)
    return fake


@pytest.fixture
def headers(auth_headers):
    return auth_headers[0]


async def post(client, headers, url, json=None, expect=200):
    resp = await client.post(url, headers=headers, json=json)
    assert resp.status_code == expect, resp.text
    return resp.json()


async def answer(client, headers, step, value, expect=200):
    return await post(client, headers, f"/api/v1/placement/{step['id']}/answer",
                      {"question_id": step["question"]["id"], "answer": value}, expect)


async def test_placement_by_oge_numbers_marks_the_path(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    q = step["question"]
    assert step["task"] is None and step["total"] == PO.MAX_QUESTIONS and step["answered"] == 0
    # задание ОГЭ — из нашего банка, как на экране «Варианты ОГЭ»
    assert q["kind"] == "oge" and q["number"] == 9 and q["oge"]["question"] == OGE9["question"] and q["card"] is None
    assert "answer" not in q["oge"] and "correct_answer" not in q["oge"]

    await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"question_id": "oge:чужое", "answer": "1"}, expect=409)
    step = await answer(client, headers, step, "1")
    q = step["question"]
    # ключа нет в нашем банке — условие как у неё, без рисунка
    assert step["answered"] == 1 and q["oge"] is None and q["card"]["statement"] == "Решите уравнение $x^2=4$."
    step = await answer(client, headers, step, "1")
    q = step["question"]
    assert q["kind"] == "probe" and q["card"]["graph_spec"] == {"type": "number_line"} and q["card"]["answer_type"] == "interval"
    assert "context_token" not in q["card"]
    step = await answer(client, headers, step, None)              # «не знаю»
    assert step["done"] is True and step["question"] is None

    # движку уходят только id и ответ, сид — тот, что он выдал на старте
    last = engine.calls[-1]
    assert last["seed"] == 42 and last["version"] == "placement-v1"
    assert last["answers"] == [{"question_id": "oge:t9a", "answer": "1"}, {"question_id": "oge:t9b", "answer": "1"},
                               {"question_id": "probe:c13", "answer": ""}]

    result = await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert result["scores"] == {"Уравнения": 2, "Неравенства": 0} and result["xp_awarded"] == 50
    oge = result["oge"]
    assert oge["level"] == "Базовый" and oge["checked_numbers"] == 2 and result["comment"] == oge["summary"]
    assert oge["summary"].startswith("Предварительный уровень — «Базовый». Скорее всего, ты решишь около 1 из 2 ")
    route = {x["number"]: x for x in oge["route"]}
    assert route[13]["topic"] == "Неравенства" and route[13]["practice"] is True
    assert {x["number"]: x["topic"] for x in oge["numbers"]}[16] is None
    again = await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert again["xp_awarded"] == 0 and again["scores"] == result["scores"]

    path = (await client.get("/api/v1/path", headers=headers)).json()
    steps = {s["topic"]: s for s in path["steps"]}
    assert path["placement"]["state"] == "done"
    assert steps["Уравнения"]["placement"] == "strong" and steps["Неравенства"]["placement"] == "weak"
    assert steps["Проценты"]["placement"] is None                 # у темы нет своего номера 6–19 — отметки нет
    async with db_session.AsyncSessionLocal() as db:
        s = await db.get(LearningSession, step["id"])
    assert s.status == "completed" and s.active_seconds >= 0


def test_summary_speaks_to_the_pupil_informally():
    """Фраза движка обращается на «вы», сайт — на «ты»: текст итога собираем сами из его чисел."""
    result = {"level": {"title": "Начальный"}, "expected_points": 1.4, "checked_numbers": 14, "geometry": {"checked": 5, "risk": True},
              "summary": "вы, вероятно, решите"}
    text = PO.summary(result)
    assert text.startswith("Предварительный уровень — «Начальный». Скорее всего, ты решишь около 1 из 14 проверенных заданий")
    assert "Обрати внимание на геометрию" in text
    assert "геометри" not in PO.summary({**result, "geometry": {"risk": False}})
    empty = PO.summary({"level": {"title": "Начальный"}, "expected_points": 0, "checked_numbers": 0})
    assert empty == "Диагностика завершена до первого ответа. Пройди её, чтобы получить свой маршрут."
    for t in (text, empty):
        assert not re.search(r"\b(вы|вас|вам|ваш\w*|\w+йте(сь)?|\w+[её]те(сь)?|реш\w*ите)\b", t, re.I)


@pytest.mark.parametrize("checked, engine_risk, risk", [(1, True, False), (4, True, False), (5, True, True), (5, False, False)])
async def test_geometry_risk_needs_all_five_numbers(client, headers, engine, monkeypatch, checked, engine_risk, risk):
    """Движок ставит риск по сумме проверенных номеров: у решившего один-два верно она тоже мала. Вывод – только по пяти."""
    result = {**engine.result([]), "checked_numbers": 9 + checked,
              "geometry": {"expected_points": 0.95, "checked": checked, "risk": engine_risk}}
    monkeypatch.setattr(engine, "result", lambda answers: result)
    step = await post(client, headers, "/api/v1/placement")
    for _ in range(2):
        step = await answer(client, headers, step, "1")
    oge = (await post(client, headers, f"/api/v1/placement/{step['id']}/finish"))["oge"]
    assert oge["geometry_risk"] is risk
    assert ("геометри" in oge["summary"]) is risk


async def test_resume_and_path_brief(client, headers, engine):
    first = await post(client, headers, "/api/v1/placement")
    await answer(client, headers, first, "1")
    resumed = await post(client, headers, "/api/v1/placement")
    assert resumed["id"] == first["id"] and resumed["answered"] == 1 and resumed["question"]["id"] == "oge:t9b"
    brief = (await client.get("/api/v1/path", headers=headers)).json()["placement"]
    assert brief == {"state": "in_progress", "answered": 1, "total": PO.MAX_QUESTIONS}


async def test_early_finish_asks_engine_and_gives_no_xp(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    for _ in range(2):                                  # №9 проверен обоими заданиями
        step = await answer(client, headers, step, "1")
    result = await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert engine.calls[-1]["finish"] is True and len(engine.calls[-1]["answers"]) == 2
    assert result["xp_awarded"] == 0 and result["scores"] == {"Уравнения": 2}
    skipped = next(n for n in result["oge"]["numbers"] if n["status"] == "not_checked")
    assert skipped["note"] == "Проверка завершена раньше, чем номер проверен до конца."
    assert result["oge"]["numbers"][0]["note"] == "…"      # пояснения проверенных номеров – движка
    path = (await client.get("/api/v1/path", headers=headers)).json()
    assert path["placement"]["state"] == "done"


async def test_interrupted_number_is_not_checked(client, headers, engine):
    """Завершил между двумя заданиями №13: второго не показали, значит, вывода о номере нет нигде – ни в итоге, ни в теме."""
    first = {**engine.QUESTIONS[1], "id": "oge:t13", "number": 13, "step": "oge1", "number_title": "Неравенства"}
    engine.QUESTIONS = [*engine.QUESTIONS[:2], first, engine.QUESTIONS[2]]
    step = await post(client, headers, "/api/v1/placement")
    for _ in range(3):
        step = await answer(client, headers, step, "1")
    assert step["question"]["number"] == 13 and not step["done"]
    result = await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert [a["question_id"] for a in engine.calls[-1]["answers"]] == ["oge:t9a", "oge:t9b"]
    assert result["scores"] == {"Уравнения": 2} and result["oge"]["checked_numbers"] == 1
    async with db_session.AsyncSessionLocal() as db:
        assert len((await db.get(LearningSession, step["id"])).plan["answers"]) == 3       # сам ответ не потерян


async def test_finish_waits_for_the_first_checked_number(client, headers, engine):
    """Страница, открытая до выкладки: итог просят, когда ни один номер не закончен. Проверка остаётся открытой."""
    step = await post(client, headers, "/api/v1/placement")
    for expected in (0, 1):                             # без ответов и посреди первого номера
        refused = await post(client, headers, f"/api/v1/placement/{step['id']}/finish", expect=409)
        assert refused["detail"] == "Пока не проверен ни один номер. Продолжи проверку"
        assert await status_of(step["id"]) == "active"
        step = await post(client, headers, "/api/v1/placement")
        assert step["answered"] == expected
        step = await answer(client, headers, step, "1")
    assert step["answered"] == 2


async def rewind(placement_id, days):
    """Как будто ученик не заходил столько дней: старт и все ответы диагностики сдвигаются в прошлое."""
    shift = timedelta(days=days)
    async with db_session.AsyncSessionLocal() as db:
        s = await db.get(LearningSession, placement_id)
        s.started_at -= shift
        if "answers" in s.plan:
            s.plan = {**s.plan, "answers": [
                {**a, "at": (datetime.fromisoformat(a["at"]) - shift).isoformat()} for a in s.plan["answers"]]}
        await db.execute(update(TaskAttempt).where(TaskAttempt.session_id == s.id)
                         .values(created_at=TaskAttempt.created_at - shift))
        await db.commit()


async def test_finished_placement_waits_for_the_pupil(client, headers, engine):
    """Связь пропала после последнего ответа, ученик вернулся через неделю с лишним: итог, отметки и XP на месте."""
    step = await post(client, headers, "/api/v1/placement")
    for value in ("1", "1", None):
        step = await answer(client, headers, step, value)
    assert step["done"] is True
    await rewind(step["id"], 8)

    path = (await client.get("/api/v1/path", headers=headers)).json()      # главная зовёт за итогом, а не закрывает её молча
    assert path["placement"]["state"] == "in_progress"
    back = await post(client, headers, "/api/v1/placement")
    assert back["id"] == step["id"] and back["done"] is True
    result = await post(client, headers, f"/api/v1/placement/{back['id']}/finish")
    assert result["scores"] == {"Уравнения": 2, "Неравенства": 0} and result["xp_awarded"] == 50
    path = (await client.get("/api/v1/path", headers=headers)).json()
    assert path["placement"]["state"] == "done"
    assert {s["topic"]: s["placement"] for s in path["steps"]}["Уравнения"] == "strong"


async def test_finished_fallback_placement_waits_too(client, headers, engine):
    engine.down = True
    step = await post(client, headers, "/api/v1/placement")
    while not step["done"]:
        step = await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"task_id": step["task"]["id"], "answer": None})
    await rewind(step["id"], 8)
    back = await post(client, headers, "/api/v1/placement")
    assert back["id"] == step["id"] and back["done"] is True
    assert (await post(client, headers, f"/api/v1/placement/{back['id']}/finish"))["xp_awarded"] == 50


@pytest.mark.parametrize("fallback", [False, True])
async def test_interrupted_placement_is_kept_for_a_week(client, headers, engine, fallback):
    """Неделя считается от последнего ответа, а не от начала диагностики."""
    engine.down = fallback

    async def reply(step):
        if fallback:
            return await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"task_id": step["task"]["id"], "answer": None})
        return await answer(client, headers, step, "1")

    first = await post(client, headers, "/api/v1/placement")
    step = await reply(first)
    await rewind(first["id"], 6)
    back = await post(client, headers, "/api/v1/placement")
    assert back["id"] == first["id"] and back["answered"] == 1
    assert (back["task"], back["question"]) == (step["task"], step["question"])      # то же задание

    await reply(back)
    await rewind(first["id"], 6)                                           # от начала 12 дней, от ответа 6
    assert (await post(client, headers, "/api/v1/placement"))["id"] == first["id"]

    await rewind(first["id"], 2)                                           # от ответа 8: начинаем заново
    fresh = await post(client, headers, "/api/v1/placement")
    assert fresh["id"] != first["id"] and fresh["answered"] == 0


async def status_of(placement_id):
    async with db_session.AsyncSessionLocal() as db:
        return (await db.get(LearningSession, placement_id)).status


async def knows_level(client, headers):
    """Выдано ли достижение «Знаю свой уровень»."""
    game = (await client.get("/api/v1/game", headers=headers)).json()
    return next(a for a in game["achievements"] if a["id"] == "placement")["unlocked_at"] is not None


@pytest.mark.parametrize("fallback", [False, True])
async def test_placement_closed_by_timeout_is_not_passed(client, headers, engine, fallback):
    """Бросил и не вернулся: итога нет — это не «прошли диагностику» (метрика пилота) и не достижение."""
    engine.down = fallback
    step = await post(client, headers, "/api/v1/placement")
    if fallback:
        await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"task_id": step["task"]["id"], "answer": None})
    else:
        await answer(client, headers, step, "1")
    await rewind(step["id"], 8)
    path = (await client.get("/api/v1/path", headers=headers)).json()      # здесь сервер её и закрывает
    assert path["placement"]["state"] == "none"
    assert await status_of(step["id"]) == "abandoned"
    assert not await knows_level(client, headers)


@pytest.mark.parametrize("fallback", [False, True])
async def test_placement_finished_early_is_passed(client, headers, engine, fallback):
    """Ученик сам нажал «Завершить досрочно» и увидел итог — диагностика пройдена."""
    engine.down = fallback
    step = await post(client, headers, "/api/v1/placement")
    if fallback:
        await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"task_id": step["task"]["id"], "answer": None})
    else:
        for _ in range(2):
            step = await answer(client, headers, step, "1")
    engine.down = False
    await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert await status_of(step["id"]) == "completed"
    assert await knows_level(client, headers)


async def test_early_finish_without_topic_marks_is_passed(client, headers, engine, monkeypatch):
    """Проверка начинается с №6–8, у них нет темы на пути: отметок тем нет, но итог ученик увидел — пройдена."""
    result = engine.result([])
    number = {"number": 6, "title": "Числа", "status": "basic", "status_title": "…", "note": "…"}
    monkeypatch.setattr(engine, "result", lambda answers: {**result, "numbers": [number], "checked_numbers": 1})
    step = await post(client, headers, "/api/v1/placement")
    for _ in range(2):
        step = await answer(client, headers, step, "1")
    first = await post(client, headers, f"/api/v1/placement/{step['id']}/finish")
    assert first["scores"] == {}
    assert await post(client, headers, f"/api/v1/placement/{step['id']}/finish") == first      # повтор — тот же итог
    assert await status_of(step["id"]) == "completed"
    assert await knows_level(client, headers)
    assert (await client.get("/api/v1/path", headers=headers)).json()["placement"]["state"] == "done"


@pytest.mark.parametrize("fallback", [False, True])
async def test_placement_closed_by_timeout_has_no_result_to_show(client, headers, engine, fallback):
    """Старая вкладка: проверку закрыл сервер, итога в ней нет — не выдаём пустой за настоящий."""
    engine.down = fallback
    step = await post(client, headers, "/api/v1/placement")
    task = {"task_id": step["task"]["id"]} if fallback else {"question_id": step["question"]["id"]}
    step = await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {**task, "answer": None})
    await rewind(step["id"], 8)
    await client.get("/api/v1/path", headers=headers)                      # открыл главную на другом устройстве
    refused = await post(client, headers, f"/api/v1/placement/{step['id']}/finish", expect=409)
    assert refused["detail"] == "Эта проверка закрыта без итога. Начни её заново"
    assert await status_of(step["id"]) == "abandoned"
    assert (await post(client, headers, "/api/v1/placement"))["id"] != step["id"]


async def test_outdated_placement_has_no_result_to_show(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    engine.version = "placement-v2"
    await answer(client, headers, step, "1", expect=409)
    await post(client, headers, f"/api/v1/placement/{step['id']}/finish", expect=409)


async def test_dropped_repeat_keeps_the_earlier_result(client, headers, engine):
    """Повторную проверку бросили: уроки и отметки тем опираются на прошлую удачную."""
    step = await post(client, headers, "/api/v1/placement")
    for value in ("1", "1", None):
        step = await answer(client, headers, step, value)
    await post(client, headers, f"/api/v1/placement/{step['id']}/finish")

    async def evidence():
        async with db_session.AsyncSessionLocal() as db:
            s = await db.get(LearningSession, step["id"])
            return (await _evidence(db, await db.get(User, s.user_id)))["placement"]

    before = await evidence()
    assert before["numbers"]["9"] == "strong"

    repeat = await post(client, headers, "/api/v1/placement")
    assert repeat["id"] != step["id"]
    await answer(client, headers, repeat, "0")
    await rewind(repeat["id"], 8)
    path = (await client.get("/api/v1/path", headers=headers)).json()
    assert await status_of(repeat["id"]) == "abandoned"
    assert await evidence() == before
    assert path["placement"]["state"] == "done"
    assert {s["topic"]: s["placement"] for s in path["steps"]}["Уравнения"] == "strong"


async def test_engine_down_midway_keeps_answers(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    engine.down = True
    await answer(client, headers, step, "1", expect=503)
    engine.down = False
    again = (await client.get(f"/api/v1/placement/{step['id']}/next", headers=headers)).json()
    assert again["answered"] == 0 and again["question"]["id"] == "oge:t9a"     # ответ не потерян и не задвоен
    step = await answer(client, headers, again, "1")
    assert step["answered"] == 1


async def test_outdated_version_restarts(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    engine.version = "placement-v2"
    await answer(client, headers, step, "1", expect=409)
    engine.version = "placement-v1"
    fresh = await post(client, headers, "/api/v1/placement")
    assert fresh["id"] != step["id"] and fresh["answered"] == 0


async def test_engine_down_at_start_falls_back_to_our_placement(client, headers, engine):
    engine.down = True
    step = await post(client, headers, "/api/v1/placement")
    assert step["question"] is None and step["task"]["id"] and step["total"] >= 7
    # прежняя диагностика по-прежнему принимает ответ по task_id
    nxt = await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"task_id": step["task"]["id"], "answer": None})
    assert nxt["answered"] == 1
    # а вопрос по номерам ОГЭ ей не подходит
    await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"question_id": "oge:t9a", "answer": "1"}, expect=409)


async def test_answer_needs_exactly_one_id(client, headers, engine):
    step = await post(client, headers, "/api/v1/placement")
    await post(client, headers, f"/api/v1/placement/{step['id']}/answer", {"answer": "1"}, expect=422)


def test_topic_scores_from_statuses():
    result = {"numbers": [{"number": 9, "status": "partial"}, {"number": 10, "status": "strong"},
                          {"number": 11, "status": "not_checked"}, {"number": 6, "status": "gap"}]}
    assert PO.topic_scores(result) == {"Уравнения": 1, "Вероятность": 2}
    assert PO.remaining_minutes(0) == 23 and PO.remaining_minutes(PO.MAX_QUESTIONS) == 0


async def test_answer_notation_in_placement(client, headers, engine):
    """Гипотеза E1: у задания ОГЭ вид ответа — по эталону в нашем банке. Неоднозначную запись уточняем (в её движок
    не уходит), распознанную отдаём без «x =»; нет задания в нашем банке — запись как есть."""
    step = await post(client, headers, "/api/v1/placement")
    assert OGE9["answer"] == "-1.75"
    unclear = await client.post(f"/api/v1/placement/{step['id']}/answer", headers=headers,
                                json={"question_id": step["question"]["id"], "answer": "-1 75"})
    assert unclear.status_code == 422 and unclear.json()["detail"]["code"] == "answer_ambiguous"
    calls = len(engine.calls)
    step = await post(client, headers, "/api/v1/placement", expect=200)        # продолжение: ответа не прибавилось
    assert step["answered"] == 0 and len(engine.calls) == calls             # и в её движок ничего не уходило

    step = await answer(client, headers, step, "x = -1,75")
    step = await answer(client, headers, step, "1 5")                     # ключа нет в банке — не трогаем
    assert engine.calls[-1]["answers"] == [{"question_id": "oge:t9a", "answer": "-1,75"},
                                           {"question_id": "oge:t9b", "answer": "1 5"}]
    async with db_session.AsyncSessionLocal() as db:
        s = await db.get(LearningSession, step["id"])
    assert [a["typed"] for a in s.plan["answers"]] == ["x = -1,75", "1 5"]
