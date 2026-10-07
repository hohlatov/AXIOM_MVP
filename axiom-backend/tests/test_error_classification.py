"""
Классификация ошибки по неверному ответу (docs/architecture/ai-integration.md, фаза 2, шаг 5):
ответ совпал с известным дистрактором → код ошибки и подсказка; не совпал → ошибка без кода.
"""
from sqlalchemy import select

from app.content.kb_import import import_kb
from app.core.error_match import find_by_code, match_error
from app.db.session import AsyncSessionLocal
from app.models.progress import Mistake
from app.models.trainer import TrainerTask
from tests.test_kb_import import kb_clean  # noqa: F401  (фикстура: убирает импортированное за собой)

HINTS = [
    {"answer": "$-2{,}5$", "error_code": "3.1.1.sign_transfer", "title": "Ошибка знака", "hint": "$x = 2{,}5$."},
    {"answer": "$5$", "error_code": "3.1.1.divide", "title": "Не разделили", "hint": "Разделите обе части."},
]


def test_match_error_recognizes_typed_forms():
    for typed in ("-2,5", "-2.5", "−2,5", "$-2{,}5$", "-5/2", " -2,5 "):
        match = match_error(HINTS, typed)
        assert match and match.code == "3.1.1.sign_transfer" and match.hint, typed
    assert match_error(HINTS, "5").code == "3.1.1.divide"


def test_match_error_stays_silent_when_unknown():
    assert match_error(HINTS, "12345") is None
    assert match_error(HINTS, "") is None and match_error(HINTS, None) is None
    assert match_error(None, "5") is None and match_error([], "5") is None


def test_find_by_code():
    assert find_by_code(HINTS, "3.1.1.divide").title == "Не разделили"
    assert find_by_code(HINTS, "nope") is None and find_by_code(HINTS, None) is None and find_by_code(None, "x") is None


async def _kb_task(external_id: str) -> TrainerTask:
    async with AsyncSessionLocal() as db:
        await import_kb(db)
        return (await db.scalars(select(TrainerTask).where(TrainerTask.external_id == external_id))).one()


def _typed(answer: str) -> str:
    return answer.replace("$", "").replace("{,}", ",")


async def _submit(client, headers, task, answer):
    resp = await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": str(task.id), "answer": answer})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_trainer_names_the_error_and_stores_it_in_the_journal(client, auth_headers, kb_clean):
    headers, _ = auth_headers
    task = await _kb_task("A-3.1.1-01")
    hint = task.error_hints[0]

    result = await _submit(client, headers, task, _typed(hint["answer"]))
    assert result["is_correct"] is False
    assert result["error_code"] == hint["error_code"] and result["error_hint"] and result["error_title"]

    journal = (await client.get("/api/v1/mistakes", headers=headers)).json()
    assert len(journal) == 1 and journal[0]["error_code"] == hint["error_code"]
    assert journal[0]["error_title"] == hint["title"] and journal[0]["error_hint"] == hint["hint"]

    review = await client.post(f"/api/v1/mistakes/{journal[0]['id']}/review", headers=headers)
    assert review.status_code == 200 and review.json()["mistake"]["error_code"] == hint["error_code"]


async def test_correct_answer_has_no_error(client, auth_headers, kb_clean):
    headers, _ = auth_headers
    task = await _kb_task("A-3.1.1-01")
    result = await _submit(client, headers, task, _typed(task.correct_answer))
    assert result["is_correct"] is True and result["error_code"] is None and result["error_hint"] is None
    assert (await client.get("/api/v1/mistakes", headers=headers)).json() == []


async def test_unrecognized_wrong_answer_is_still_a_mistake_without_code(client, auth_headers, kb_clean):
    headers, _ = auth_headers
    task = await _kb_task("A-3.1.1-01")
    result = await _submit(client, headers, task, "12345")
    assert result["is_correct"] is False and result["mistake_id"] and result["error_code"] is None
    journal = (await client.get("/api/v1/mistakes", headers=headers)).json()
    assert len(journal) == 1 and journal[0]["error_code"] is None and journal[0]["error_hint"] is None


async def test_repeat_error_fills_in_the_missing_code_without_duplicates(client, auth_headers, kb_clean):
    headers, _ = auth_headers
    task = await _kb_task("A-3.1.1-01")
    await _submit(client, headers, task, "12345")                       # причина неизвестна
    await _submit(client, headers, task, _typed(task.error_hints[0]["answer"]))  # теперь опознана
    async with AsyncSessionLocal() as db:
        rows = (await db.scalars(select(Mistake))).all()
    assert len(rows) == 1 and rows[0].error_code == task.error_hints[0]["error_code"]


async def test_lesson_hides_error_in_check_and_shows_it_in_training(client, auth_headers, kb_clean):
    headers, _ = auth_headers
    async with AsyncSessionLocal() as db:
        await import_kb(db)

    async def wrong_with_known_error(step):
        async with AsyncSessionLocal() as db:
            task = await db.get(TrainerTask, step["task"]["id"])
        assert task.error_hints, task.external_id
        resp = await client.post(f"/api/v1/lessons/{step['id']}/answer", headers=headers,
                                 json={"task_id": step["task"]["id"], "answer": _typed(task.error_hints[0]["answer"])})
        assert resp.status_code == 200, resp.text
        return resp.json(), task

    start = await client.post("/api/v1/lessons", headers=headers, json={"topic": "Проценты"})
    assert start.status_code == 200, start.text
    step = start.json()
    assert step["phase"] == "check"

    out, _ = await wrong_with_known_error(step)  # чек — разведка: ничего не раскрываем
    assert out["is_correct"] is None and out["error_code"] is None and out["error_hint"] is None

    lid = step["id"]
    act = await client.post(f"/api/v1/lessons/{lid}/action", headers=headers, json={"action": "skip_check"})
    assert act.status_code == 200, act.text
    act = await client.post(f"/api/v1/lessons/{lid}/action", headers=headers, json={"action": "start_training"})
    assert act.status_code == 200, act.text
    step = act.json()
    assert step["phase"] == "training", step["phase"]

    out, task = await wrong_with_known_error(step)
    assert out["is_correct"] is False
    assert out["error_code"] == task.error_hints[0]["error_code"] and out["error_hint"]
