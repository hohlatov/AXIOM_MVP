"""«Навыки» (docs/architecture/valentina-ui-migration.md, фаза 3): банк навыков Валентины в нашей БД, каталог,
подбор задания с адаптивной сложностью, проверка (сами / модель / самопроверка), теория с кешем, журнал ошибок.
Банк импортируется в начале каждого теста (идемпотентно) и удаляется после модуля."""
import asyncio
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select

import app.db.session as db_session
from app.api.v1 import skills as skills_api
from app.content import skills_import
from app.core import ai_client
from app.core.answer_check import task_answer_matches
from app.core.config import settings
from app.models.trainer import SkillTheory, TaskAttempt, TrainerTask
from scripts.export_skills import keyboard_form

PASSWORD = "testpassword123"
BANK = skills_import.load_bank()


@pytest_asyncio.fixture(autouse=True)
async def skills_bank(_setup_database):
    async with db_session.AsyncSessionLocal() as db:
        await skills_import.import_skills(db)


async def _drop_bank():
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source == "skills"))
        await db.commit()


def teardown_module():
    asyncio.get_event_loop().run_until_complete(_drop_bank())


async def login(client, email="skills@example.com"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def bank_task(**where) -> TrainerTask:
    async with db_session.AsyncSessionLocal() as db:
        q = select(TrainerTask).where(TrainerTask.source == "skills")
        for k, v in where.items():
            q = q.where(getattr(TrainerTask, k) == v)
        return await db.scalar(q.order_by(TrainerTask.external_id).limit(1))


async def attempts_count(task_id) -> int:
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(TaskAttempt).where(TaskAttempt.task_id == task_id))


# --- Банк (без HTTP) -----------------------------------------------------------------------------------------------

def test_auto_checked_answers_accept_keyboard_input_and_reject_distractors():
    auto = [t for t in BANK["tasks"] if t["auto_check"]]
    assert len(auto) > 700
    for t in auto:
        assert task_answer_matches(keyboard_form(t["answer"]), t["answer"]), t["answer"]
        assert not task_answer_matches("-99999", t["answer"]), t["answer"]
        assert not any(task_answer_matches(h["answer"], t["answer"]) for h in t["error_hints"]), t["answer"]


def test_bank_covers_every_catalogue_subtopic_it_lists():
    subs = {sub["id"] for s in BANK["catalogue"]["sections"] for tp in s["topics"] for sub in tp["subtopics"]}
    assert {t["subtopic_id"] for t in BANK["tasks"]} <= subs
    assert len(BANK["catalogue"]["sections"]) == 19


async def test_import_is_idempotent():
    async with db_session.AsyncSessionLocal() as db:
        stats = await skills_import.import_skills(db)
        count = await db.scalar(select(func.count()).select_from(TrainerTask).where(TrainerTask.source == "skills"))
    assert stats["added"] == 0 and stats["updated"] == 0 and count == len(BANK["tasks"])


@pytest.mark.parametrize("recent,level", [([], 1), ([False, True, True], 1), ([True], 2), ([True, False], 2),
                                          ([True, True], 3), ([True, False, True], 3), ([True, False, False], 2)])
def test_adaptive_level_is_valentinas_rule(recent, level):
    assert skills_api.adaptive_level(recent) == level


# --- Каталог и подбор ----------------------------------------------------------------------------------------------

async def test_skills_tasks_never_appear_in_free_practice(client):
    headers = await login(client)
    for _ in range(10):
        task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
        async with db_session.AsyncSessionLocal() as db:
            assert (await db.get(TrainerTask, uuid.UUID(task["id"]))).source != "skills"


async def test_catalogue_lists_sections_with_task_counts_and_ege_bridge(client):
    headers = await login(client)
    cat = (await client.get("/api/v1/skills/catalogue", headers=headers)).json()
    subs = [sub for s in cat["sections"] for tp in s["topics"] for sub in tp["subtopics"]]
    assert sum(s["task_count"] for s in subs) == len(BANK["tasks"])
    assert all(s["task_count"] > 0 and s["skills"] for s in subs)
    assert any(s["oge_number"] is None for s in subs)            # «Мост к ЕГЭ»
    assert {s["oge_number"] for s in subs} - {None} <= set(range(1, 26))


async def test_next_task_hides_answer_and_follows_the_level(client):
    headers = await login(client)
    async with db_session.AsyncSessionLocal() as db:   # подтема, где все задания с кратким ответом — уровень зависит только от него
        sub = await db.scalar(select(TrainerTask.subtopic_id).where(TrainerTask.source == "skills")
                              .group_by(TrainerTask.subtopic_id)
                              .having(func.bool_and(TrainerTask.auto_check), func.count() >= 4).limit(1))
    t = await bank_task(auto_check=True, subtopic_id=sub)
    first = (await client.get(f"/api/v1/skills/next?subtopic_id={sub}", headers=headers)).json()
    assert first["level"] == 1 and first["task"]["subtopic_id"] == sub
    text = str(first)
    assert "correct_answer" not in text and "solution" not in first["task"]

    for _ in range(2):   # два верных ответа подряд → уровень 3
        nxt = (await client.get(f"/api/v1/skills/next?subtopic_id={sub}", headers=headers)).json()["task"]
        async with db_session.AsyncSessionLocal() as db:
            task = await db.get(TrainerTask, uuid.UUID(nxt["id"]))
        body = {"task_id": nxt["id"], "answer": keyboard_form(task.correct_answer)}
        assert (await client.post("/api/v1/skills/answer", headers=headers, json=body)).json()["assessment"] == "correct"
    assert (await client.get(f"/api/v1/skills/next?subtopic_id={sub}", headers=headers)).json()["level"] == 3

    await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "-99999"})
    assert (await client.get(f"/api/v1/skills/next?subtopic_id={sub}", headers=headers)).json()["level"] == 1


async def test_next_task_rotates_skills_and_respects_exclude(client):
    headers = await login(client)
    topic_id, subs = next((tid, s) for tid, s in skills_api._catalogue_index()[1].items() if len(s) > 1)
    seen_skills = set()
    prev = None
    for _ in range(4):
        url = f"/api/v1/skills/next?topic_id={topic_id}" + (f"&exclude={prev}" if prev else "")
        task = (await client.get(url, headers=headers)).json()["task"]
        assert task["subtopic_id"] in subs and task["id"] != prev
        seen_skills.add(task["skill_id"])
        prev = task["id"]
        await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": task["id"], "answer": "1", "solution": "1"})
    assert len(seen_skills) > 1      # навыки чередуются, а не одно и то же


async def test_next_requires_scope(client):
    headers = await login(client)
    assert (await client.get("/api/v1/skills/next", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/skills/next?subtopic_id=99.9.9", headers=headers)).status_code == 404


# --- Проверка ------------------------------------------------------------------------------------------------------

async def test_auto_check_right_and_wrong(client):
    headers = await login(client)
    t = await bank_task(auto_check=True)
    ok = (await client.post("/api/v1/skills/answer", headers=headers,
                            json={"task_id": str(t.id), "answer": keyboard_form(t.correct_answer)})).json()
    assert ok["assessment"] == "correct" and ok["xp_awarded"] > 0 and ok["ai_used"] is False
    bad = (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "-99999"})).json()
    assert bad["assessment"] == "incorrect" and bad["mistake_id"] and bad["correct_answer"] == t.correct_answer
    assert (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": " "})).status_code == 422


async def test_model_task_without_model_is_a_self_check(client):
    headers = await login(client)
    t = await bank_task(auto_check=False, answer_type="expression")
    out = (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "x+1"})).json()
    assert out["assessment"] is None and "эталон" in out["verdict"] and out["solution"] == t.explanation
    assert await attempts_count(t.id) == 0


async def test_model_check_counts_partial_as_not_correct_and_respects_the_budget(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_skill_check_per_user", 1)
    calls = []

    async def fake(task, answer, solution):
        calls.append(task)
        return {"assessment": "partial", "verdict": "Нет обоснования", "errors": ["Нет ОДЗ"], "explanation": "…", "next_step": "Допиши"}

    monkeypatch.setattr(ai_client, "check_skill_task", fake)
    headers = await login(client)
    t = await bank_task(auto_check=False, answer_type="expression")
    out = (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "x+1"})).json()
    assert out["assessment"] == "partial" and out["ai_used"] is True and out["ai_checks_left"] == 0
    assert calls[0]["statement"] == t.question and calls[0]["answer"] == t.correct_answer
    async with db_session.AsyncSessionLocal() as db:
        attempt = await db.scalar(select(TaskAttempt).where(TaskAttempt.task_id == t.id))
    assert attempt.is_correct is False

    limited = (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "x+1"})).json()
    assert limited["assessment"] is None and "дневной лимит" in limited["verdict"] and len(calls) == 1


async def test_model_check_failure_returns_the_ticket(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_skill_check_per_user", 1)

    async def down(*a):
        raise ai_client.AIServiceError("down")

    async def ok(*a):
        return {"assessment": "correct", "verdict": "Верно", "errors": [], "explanation": "", "next_step": ""}

    headers = await login(client)
    t = await bank_task(auto_check=False, answer_type="text")
    monkeypatch.setattr(ai_client, "check_skill_task", down)
    assert (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "да"})).status_code == 503
    monkeypatch.setattr(ai_client, "check_skill_task", ok)
    assert (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": str(t.id), "answer": "да"})).json()["assessment"] == "correct"


async def test_non_skills_task_is_not_answerable_here(client):
    headers = await login(client)
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    assert (await client.post("/api/v1/skills/answer", headers=headers, json={"task_id": task["id"], "answer": "1"})).status_code == 404


# --- Теория --------------------------------------------------------------------------------------------------------

THEORY = {"title": "Навык", "meaning": "Зачем", "definitions": ["Опр"], "rules": ["Правило"], "algorithm": ["Шаг"],
          "common_mistakes": ["Ошибка"], "example": {"problem": "Пример", "steps": ["1"], "answer": "2"}}


async def test_theory_is_generated_once_and_shared(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    calls = []

    async def fake(subtopic_id, skill_id):
        calls.append((subtopic_id, skill_id))
        return THEORY

    monkeypatch.setattr(ai_client, "skill_theory", fake)
    t = await bank_task(auto_check=True)
    first = (await client.get(f"/api/v1/skills/theory/{t.skill_id}", headers=await login(client))).json()
    assert first["rules"] == ["Правило"] and calls == [(t.subtopic_id, t.skill_id)]
    other = await client.get(f"/api/v1/skills/theory/{t.skill_id}", headers=await login(client, "other-theory@example.com"))
    assert other.json()["meaning"] == "Зачем" and len(calls) == 1       # второй ученик — из кеша, без модели


async def test_theory_without_model_or_on_failure_is_not_cached(client, monkeypatch):
    headers = await login(client)
    t = await bank_task(auto_check=True)
    assert (await client.get(f"/api/v1/skills/theory/{t.skill_id}", headers=headers)).status_code == 503   # демо-режим
    assert (await client.get("/api/v1/skills/theory/no_such_skill", headers=headers)).status_code == 404

    monkeypatch.setattr(settings, "ai_service_mock", False)

    async def broken(*a):
        return {**THEORY, "rules": None}

    monkeypatch.setattr(ai_client, "skill_theory", broken)
    assert (await client.get(f"/api/v1/skills/theory/{t.skill_id}", headers=headers)).status_code == 503
    async with db_session.AsyncSessionLocal() as db:
        assert await db.get(SkillTheory, t.skill_id) is None


# --- Журнал ошибок и флаг ------------------------------------------------------------------------------------------

async def test_mistake_analog_is_from_the_same_subtopic_and_auto_checked(client):
    headers = await login(client)
    async with db_session.AsyncSessionLocal() as db:
        sub = await db.scalar(select(TrainerTask.subtopic_id).where(TrainerTask.source == "skills", TrainerTask.auto_check.is_(True))
                              .group_by(TrainerTask.subtopic_id).having(func.count() > 2).limit(1))
    t = await bank_task(auto_check=True, subtopic_id=sub)
    mistake_id = (await client.post("/api/v1/skills/answer", headers=headers,
                                    json={"task_id": str(t.id), "answer": "-99999"})).json()["mistake_id"]
    analog = (await client.post(f"/api/v1/mistakes/{mistake_id}/review", headers=headers)).json()["analog_task"]
    async with db_session.AsyncSessionLocal() as db:
        a = await db.get(TrainerTask, uuid.UUID(analog["id"]))
    assert a.subtopic_id == sub and a.auto_check and a.id != t.id


async def test_flag_off_hides_skills(client, monkeypatch):
    headers = await login(client)
    monkeypatch.setattr(settings, "skills_enabled", False)
    assert (await client.get("/api/v1/skills/catalogue", headers=headers)).status_code == 404


def test_artifact_matches_valentina_source():
    """Если Валентина обновила базу знаний или фильтры в skills.py — артефакт надо перегенерировать."""
    from scripts.export_skills import AI_APP, build

    kb = AI_APP.parent / "data" / "kb"
    if not kb.exists():  # в образе backend соседнего сервиса нет
        pytest.skip("axiom-ai не рядом")
    assert build(kb)["bank_version"] == BANK["bank_version"], "запустите: python -m scripts.export_skills"


async def test_number_line_answer_picture_is_shown_only_after_the_attempt(client):
    """Координатная прямая в банке рисует ответ неравенства — до попытки её не отдаём."""
    headers = await login(client)
    async with db_session.AsyncSessionLocal() as db:
        t = await db.scalar(select(TrainerTask).where(TrainerTask.source == "skills",
                                                     TrainerTask.visual["type"].astext == "number_line").limit(1))
    assert skills_api._task_out(t).graph_spec is None
    tasks = (await client.get(f"/api/v1/skills/next?subtopic_id={t.subtopic_id}", headers=headers)).json()
    assert "number_line" not in str(tasks)
    out = (await client.post("/api/v1/skills/answer", headers=headers,
                             json={"task_id": str(t.id), "answer": "1", "solution": "1"})).json()
    assert out["solution_visual"]["type"] == "number_line"
