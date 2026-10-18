"""Контент, шаг 3 (docs/architecture/admin-panel.md §6.4): правки поверх банка, снятие с выдачи, подозрительные задания."""
import asyncio

import pytest_asyncio
from sqlalchemy import delete, select, update

import app.db.session as db_session
from app.content import oge_import
from app.content.task_edits import apply_task_edits
from app.core.config import settings
from app.models.staff import StaffRole
from app.models.trainer import OgeContext, TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"


@pytest_asyncio.fixture(autouse=True)
async def oge_bank(_setup_database):
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)


async def _drop_bank():
    # задания банка ОГЭ и созданные командой (source="custom") — таблица заданий между тестами не очищается
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source.in_(("oge", "custom"))))
        await db.execute(delete(OgeContext))
        await db.commit()


def teardown_module():
    asyncio.get_event_loop().run_until_complete(_drop_bank())


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def team_and_pupil(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    team = await login(client, "valeria@axiom-mvp.ru")
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "valeria@axiom-mvp.ru"))
        db.add(StaffRole(user_id=user.id, role="team"))
        await db.commit()
    return team, await login(client, "pupil@school.ru"), await login(client, "owner@axiom-mvp.ru")


async def oge9():
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == 9)
                               .order_by(TrainerTask.external_id))


async def test_edit_answer_history_revert_and_audit(client, monkeypatch):
    team, pupil, owner = await team_and_pupil(client, monkeypatch)
    task = await oge9()
    original = task.correct_answer
    url = f"/api/v1/admin/content/tasks/{task.id}"
    assert (await client.patch(url, headers=pupil, json={"field": "correct_answer", "value": "42", "reason": "тест"})).status_code == 404

    assert (await client.patch(url, headers=team, json={"field": "correct_answer", "value": "-3,5", "reason": "в банке ошибка"})).status_code == 204
    # ученик сразу проверяется по исправленному ответу
    assert (await client.post("/api/v1/oge/answer", headers=pupil, json={"task_id": str(task.id), "answer": "-3,5"})).json()["is_correct"]
    assert (await client.patch(url, headers=team, json={"field": "correct_answer", "value": "-3.5", "reason": "запись через точку"})).status_code == 204

    detail = (await client.get(url, headers=team)).json()
    assert detail["correct_answer"] == "-3.5" and detail["edited"] is True
    assert [(e["status"], e["bank_value"]) for e in detail["edits"]] == [("active", original), ("superseded", original)]

    active = detail["edits"][0]["id"]
    assert (await client.post(f"/api/v1/admin/content/edits/{active}/revert", headers=team)).status_code == 204
    assert (await client.get(url, headers=team)).json()["correct_answer"] == original
    actions = [e["action"] for e in (await client.get("/api/v1/admin/audit", headers=owner)).json()]
    assert actions == ["content.revert", "content.edit", "content.edit"]

    bad = (await client.patch(url, headers=team, json={"field": "options", "value": ["один"], "reason": "проверка"}))
    assert bad.status_code == 422


async def test_disabled_task_disappears_from_pickers_and_comes_back(client, monkeypatch):
    team, pupil, _ = await team_and_pupil(client, monkeypatch)
    task = await oge9()
    ids = lambda r: {t["id"] for t in r.json()["tasks"]}  # noqa: E731
    assert str(task.id) in ids(await client.get("/api/v1/oge/numbers/9", headers=pupil))

    base = f"/api/v1/admin/content/tasks/{task.id}"
    assert (await client.post(f"{base}/disable", headers=team, json={"reason": "неверный рисунок"})).status_code == 204
    assert str(task.id) not in ids(await client.get("/api/v1/oge/numbers/9", headers=pupil))
    listed = (await client.get("/api/v1/admin/content/tasks?view=disabled", headers=team)).json()
    assert str(task.id) in [t["id"] for t in listed]   # плюс снятые при импорте нерешаемые задания банка
    assert (await client.post(f"{base}/enable", headers=team)).status_code == 204
    assert str(task.id) in ids(await client.get("/api/v1/oge/numbers/9", headers=pupil))


async def test_disabled_block_task_keeps_variants_working(client, monkeypatch):
    team, pupil, _ = await team_and_pupil(client, monkeypatch)
    async with db_session.AsyncSessionLocal() as db:
        block_task = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == 1))
    await client.post(f"/api/v1/admin/content/tasks/{block_task.id}/disable", headers=team, json={"reason": "проверка"})
    for _ in range(3):   # блок со снятым заданием в вариант не попадает, а вариант собирается
        variant = await client.post("/api/v1/oge/variants", headers=pupil)
        assert variant.status_code == 200
        assert str(block_task.id) not in {t["id"] for t in variant.json()["tasks"]}


async def test_suspicious_tasks_and_reports(client, monkeypatch):
    team, pupil, _ = await team_and_pupil(client, monkeypatch)
    task = await oge9()
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "pupil@school.ru"))
        for i in range(20):
            db.add(TaskAttempt(user_id=user.id, task_id=task.id, submitted_answer="1", is_correct=i == 0))
        await db.commit()
    rows = (await client.get("/api/v1/admin/content/tasks?view=suspicious", headers=team)).json()
    assert rows[0]["id"] == str(task.id) and rows[0]["attempts"] == 20 and rows[0]["accuracy"] == 0.05

    other = (await client.get("/api/v1/oge/numbers/10", headers=pupil)).json()["tasks"][0]["id"]
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "wrong_check", "task_id": other})
    rows = (await client.get("/api/v1/admin/content/tasks?view=suspicious", headers=team)).json()
    assert rows[0]["id"] == other and rows[0]["reports_new"] == 1      # сообщения — первыми
    detail = (await client.get(f"/api/v1/admin/content/tasks/{other}", headers=team)).json()
    assert detail["reports"][0]["category"] == "wrong_check"
    found = (await client.get(f"/api/v1/admin/content/tasks?q={task.question[:15]}", headers=team)).json()
    assert str(task.id) in {t["id"] for t in found}


async def test_edits_survive_new_bank_version_or_become_conflicts(client, monkeypatch):
    team, _, _ = await team_and_pupil(client, monkeypatch)
    task = await oge9()
    url = f"/api/v1/admin/content/tasks/{task.id}"
    await client.patch(url, headers=team, json={"field": "explanation", "value": "Новый разбор", "reason": "понятнее"})
    await client.patch(url, headers=team, json={"field": "correct_answer", "value": "7", "reason": "исправление"})
    bank_answer = task.correct_answer

    # новая версия банка: разбор в банке прежний (импорт затёр правку), ответ банк исправил сам
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(TrainerTask).where(TrainerTask.id == task.id).values(
            explanation=task.explanation, correct_answer="8"))
        await db.commit()
        stats = await apply_task_edits(db)
    assert stats == {"reapplied": 1, "conflicts": 1}

    detail = (await client.get(url, headers=team)).json()
    assert detail["explanation"] == "Новый разбор"           # правка вернулась
    assert detail["correct_answer"] == "8" and detail["conflict"] is True   # банк поменял поле — решает команда
    conflict = next(e for e in detail["edits"] if e["status"] == "conflict")
    assert (await client.post(f"/api/v1/admin/content/edits/{conflict['id']}/reapply", headers=team)).status_code == 204
    detail = (await client.get(url, headers=team)).json()
    assert detail["correct_answer"] == "7" and detail["conflict"] is False
    assert bank_answer != "8"


async def test_team_creates_a_draft_task_checks_answer_and_publishes(client, monkeypatch):
    team, pupil, owner = await team_and_pupil(client, monkeypatch)
    check = (await client.post("/api/v1/admin/content/check-answer", headers=team,
                               json={"correct_answer": "0,25", "answer": "1/4"})).json()
    assert check["correct"] is True                                   # автопроверка примет и дробь
    assert (await client.post("/api/v1/admin/content/check-answer", headers=team,
                              json={"correct_answer": "2", "options": ["1", "4", "9"], "answer": "4"})).json()["correct"]

    bad = await client.post("/api/v1/admin/content/tasks", headers=team, json={
        "oge_number": 9, "topic": "Уравнения", "question": "Решите уравнение $x+1=3$.", "options": ["1", "2"],
        "correct_answer": "2", "explanation": "Перенесём 1 вправо."})
    assert bad.status_code == 201                                     # с вариантами ответ — номер варианта: «2» годится
    wrong = await client.post("/api/v1/admin/content/tasks", headers=team, json={
        "oge_number": 9, "topic": "Уравнения", "question": "Решите уравнение $x+1=3$.", "options": ["1", "2"],
        "correct_answer": "x=2", "explanation": "Перенесём 1 вправо."})
    assert wrong.status_code == 422
    assert (await client.post("/api/v1/admin/content/tasks", headers=team, json={
        "oge_number": 22, "topic": "Уравнения", "question": "Решите уравнение.", "correct_answer": "2",
        "explanation": "Разбор задания."})).status_code == 422       # часть 2 — не через форму

    created = (await client.post("/api/v1/admin/content/tasks", headers=team, json={
        "oge_number": 9, "topic": "Уравнения", "question": "Решите уравнение $5x=-17,5$.", "correct_answer": "-3,5",
        "explanation": "Разделим обе части на 5.", "difficulty": 2})).json()
    tid = created["id"]
    ids = lambda r: {t["id"] for t in r.json()["tasks"]}  # noqa: E731
    assert tid not in ids(await client.get("/api/v1/oge/numbers/9", headers=pupil))       # черновик не выдаётся
    detail = (await client.get(f"/api/v1/admin/content/tasks/{tid}", headers=team)).json()
    assert detail["disabled"] and detail["source"] == "oge" and detail["external_id"].startswith("custom-")
    await client.post(f"/api/v1/admin/content/tasks/{tid}/enable", headers=team)
    assert tid in ids(await client.get("/api/v1/oge/numbers/9", headers=pupil))
    answer = await client.post("/api/v1/oge/answer", headers=pupil, json={"task_id": tid, "answer": "-3.5"})
    assert answer.json()["is_correct"] is True

    # импорт банка новое задание не трогает
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)
    assert (await client.get(f"/api/v1/admin/content/tasks/{tid}", headers=team)).json()["question"] == "Решите уравнение $5x=-17,5$."

    topic_task = (await client.post("/api/v1/admin/content/tasks", headers=team, json={
        "topic": "Проценты", "question": "Найдите 10% от 250.", "correct_answer": "25",
        "explanation": "250 · 0,1 = 25."})).json()["id"]
    assert (await client.get(f"/api/v1/admin/content/tasks/{topic_task}", headers=team)).json()["source"] == "custom"
    assert "Проценты" not in (await client.get("/api/v1/admin/content/topics", headers=team)).json()   # черновик
    await client.post(f"/api/v1/admin/content/tasks/{topic_task}/enable", headers=team)
    assert "Проценты" in (await client.get("/api/v1/admin/content/topics", headers=team)).json()
    actions = [e["action"] for e in (await client.get("/api/v1/admin/audit", headers=owner)).json()]
    assert actions.count("content.create") == 3
