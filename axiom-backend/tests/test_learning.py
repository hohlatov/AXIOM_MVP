"""«Путь ученика» через API: цель, путь, входная диагностика, занятие и его выходы."""
from datetime import datetime, timedelta, timezone

import pytest_asyncio
from tests.conftest import user_tables
from sqlalchemy import delete, select, text, update

from app.content.generators import GENERATORS, generate_pool
from app.core import path as P
import app.db.session as db_session
from app.db.session import AsyncSessionLocal
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask


POOL = [t for topic in GENERATORS for t in generate_pool(topic, 10)]


@pytest_asyncio.fixture(autouse=True)
async def _path_tasks():
    """Пул заданий для всех ступеней пути — на каждый тест. Фикстура уровня модуля в
    pytest-asyncio живёт в своём цикле событий и ломает общий клиент Redis, поэтому
    так. trainer_tasks не чистится между тестами (conftest): сначала очищаем данные
    учеников (на задания ссылаются попытки), потом удаляем пул."""
    async with AsyncSessionLocal() as db:
        db.add_all([
            TrainerTask(subject="math", topic=t.topic, difficulty=t.difficulty, question=t.question, options=None,
                        correct_answer=t.correct_answer, explanation=t.explanation, source="generated")
            for t in POOL
        ])
        await db.commit()
    yield
    async with db_session.engine.begin() as conn:
        tables = user_tables()  # без контента: oge_contexts по CASCADE стёр бы и задания
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await conn.execute(delete(TrainerTask).where(TrainerTask.source == "generated"))


async def _answers() -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        return {str(t.id): t.correct_answer for t in (await db.scalars(select(TrainerTask))).all()}


async def _post(client, headers, url, json=None, expect=200):
    resp = await client.post(url, headers=headers, json=json)
    assert resp.status_code == expect, resp.text
    return resp.json()


async def _get(client, headers, url):
    resp = await client.get(url, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _answer(client, headers, lesson_id, step, answers, correct=True, dont_know=False):
    task_id = step["task"]["id"]
    value = None if dont_know else (answers[task_id] if correct else "-99999")
    return await _post(client, headers, f"/api/v1/lessons/{lesson_id}/answer", {"task_id": task_id, "answer": value})


async def _step(client, headers, lesson_id):
    return await _get(client, headers, f"/api/v1/lessons/{lesson_id}/next")


async def _pass_lesson(client, headers, topic, answers):
    """Чек всё верно → «подтвердить» → контроль всё верно."""
    step = await _post(client, headers, "/api/v1/lessons", {"topic": topic})
    lid = step["id"]
    while step["phase"] == "check":
        await _answer(client, headers, lid, step, answers)
        step = await _step(client, headers, lid)
    assert step["phase"] == "branch" and step["branch"]["kind"] == "strong"
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "confirm"})
    while step["phase"] == "control":
        await _answer(client, headers, lid, step, answers)
        step = await _step(client, headers, lid)
    assert step["phase"] == "done" and step["outcome"] == "passed"
    return lid


# --- Цель и путь --------------------------------------------------------------------


async def test_goal_screen(client, auth_headers):
    headers, _ = auth_headers
    goal = await _get(client, headers, "/api/v1/progress/goal")
    assert goal["goal_set"] is False and goal["rhythm_goal"] == 3 and "2027" in goal["exam_hint"]

    resp = await client.put("/api/v1/progress/goal", headers=headers,
                            json={"target_grade": 4, "rhythm_goal": 2, "study_days": [4, 0, 2, 2]})
    assert resp.status_code == 200
    assert resp.json() | {"exam_hint": ""} == {"goal_set": True, "target_grade": 4, "rhythm_goal": 2,
                                               "study_days": [0, 2, 4], "exam_hint": ""}
    bad = await client.put("/api/v1/progress/goal", headers=headers, json={"study_days": [9]})
    assert bad.status_code == 422


async def test_skipping_goal_keeps_defaults(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.put("/api/v1/progress/goal", headers=headers, json={"skipped": True, "target_grade": 5})
    body = resp.json()
    assert body["goal_set"] is True and body["target_grade"] is None and body["rhythm_goal"] == 3


async def test_new_student_path(client, auth_headers):
    headers, _ = auth_headers
    path = await _get(client, headers, "/api/v1/path")
    steps = {s["topic"]: s for s in path["steps"]}
    assert [s["topic"] for s in path["steps"]] == [s.topic for s in P.MATH_PATH]
    assert steps["Проценты"]["status"] == "available"
    assert steps["Неравенства"]["status"] == "locked" and steps["Неравенства"]["missing_prereqs"] == ["Уравнения"]
    assert path["recommended_topic"] == "Проценты"
    assert path["placement"]["state"] == "none"


# --- Входная диагностика --------------------------------------------------------------


async def test_placement_marks_the_path(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/placement")
    pid, total = step["id"], step["total"]
    assert total == 14 and step["remaining_minutes"] > 0 and step["task"]

    comments = []
    while not step["done"]:
        topic = step["task"]["topic"]
        # Проценты — всё верно, Уравнения — «не знаю», остальное — верно
        value = None if topic == "Уравнения" else answers[step["task"]["id"]]
        step = await _post(client, headers, f"/api/v1/placement/{pid}/answer",
                           {"task_id": step["task"]["id"], "answer": value})
        if step["comment"]:
            comments.append(step["comment"])
        assert "is_correct" not in step  # верность по ходу не показываем
    assert comments  # реплика каждые 5 ответов

    result = await _post(client, headers, f"/api/v1/placement/{pid}/finish")
    assert result["scores"]["Уравнения"] == 0 and result["scores"]["Проценты"] == 2
    assert result["growth"][0] == "Уравнения" and result["xp_awarded"] == 50
    again = await _post(client, headers, f"/api/v1/placement/{pid}/finish")
    assert again["xp_awarded"] == 0  # идемпотентно

    path = await _get(client, headers, "/api/v1/path")
    steps = {s["topic"]: s for s in path["steps"]}
    assert path["placement"]["state"] == "done"
    assert steps["Уравнения"]["placement"] == "weak" and steps["Проценты"]["placement"] == "strong"
    assert path["recommended_topic"] == "Уравнения"

    # диагностика не пишет ошибки в журнал и не идёт в ритм
    assert (await _get(client, headers, "/api/v1/mistakes")) == []
    assert (await _get(client, headers, "/api/v1/progress/rhythm"))["done_this_week"] == 0


async def test_placement_rejects_wrong_task_and_resumes(client, auth_headers):
    headers, _ = auth_headers
    first = await _post(client, headers, "/api/v1/placement")
    resumed = await _post(client, headers, "/api/v1/placement")
    assert resumed["id"] == first["id"] and resumed["task"]["id"] == first["task"]["id"]
    other = next(t for t in (await _answers()) if t != first["task"]["id"])
    await _post(client, headers, f"/api/v1/placement/{first['id']}/answer", {"task_id": other, "answer": "1"}, expect=409)


# --- Занятие: ветки ------------------------------------------------------------------


async def test_strong_check_confirm_and_pass(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    lid = await _pass_lesson(client, headers, "Проценты", answers)

    summary = await _post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["outcome"] == "passed"
    assert summary["status_before"] == "available" and summary["status_after"] == "mastered"
    # 20 за чек + 50 за занятие + контроль 3 × (10 + 5); за ответы в чеке XP нет
    assert summary["xp_earned"] == 20 + 50 + 3 * 15
    path = {s["topic"]: s for s in (await _get(client, headers, "/api/v1/path"))["steps"]}
    assert path["Проценты"]["status"] == "mastered"
    assert path["Вероятность"]["status"] == "available"  # пререквизит пройден


async def test_check_hides_correctness(client, auth_headers):
    headers, _ = auth_headers
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    body = await _answer(client, headers, step["id"], step, await _answers(), correct=False)
    assert body["is_correct"] is None and body["correct_answer"] is None and body["mistake_id"] is None


async def test_zero_branch_examples_and_block_break(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    while step["phase"] == "check":
        await _answer(client, headers, lid, step, answers, dont_know=True)
        step = await _step(client, headers, lid)
    branch = step["branch"]
    assert branch["kind"] == "zero" and branch["example"] and "explain_again" in branch["actions"]

    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "explain_again"})
    assert step["branch"]["example"]["question"] != branch["example"]["question"]
    assert "explain_again" not in step["branch"]["actions"]  # второе объяснение — последнее

    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    assert step["phase"] == "training" and step["task"]["difficulty"] == 1
    for _ in range(5):
        await _answer(client, headers, lid, step, answers)
        step = await _step(client, headers, lid)
    assert step["phase"] == "block_break"
    assert step["block_break"] == {"block": 1, "correct": 5, "total": 5, "blocks_left": 2, "suggest_finish": False}
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "continue"})
    assert step["phase"] == "training" and step["progress"]["block"] == 2


async def test_skip_check_goes_to_basics(client, auth_headers):
    headers, _ = auth_headers
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Функции"})
    step = await _post(client, headers, f"/api/v1/lessons/{step['id']}/action", {"action": "skip_check"})
    assert step["phase"] == "branch" and step["branch"]["kind"] == "zero"


async def test_gap_branch_shows_the_missed_task(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Прогрессии"})
    lid, missed = step["id"], None
    for i in range(4):
        wrong = i in (1, 3)
        if wrong and missed is None:
            missed = step["task"]["question"]
        await _answer(client, headers, lid, step, answers, correct=not wrong)
        step = await _step(client, headers, lid)
    assert step["branch"]["kind"] == "gap" and step["branch"]["example"]["question"] == missed
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "start_training"})
    assert step["phase"] == "training" and step["task"]["difficulty"] == 2


# --- Занятие: зависание, повтор, выходы -----------------------------------------------------


async def test_stuck_explain_then_postpone_to_prereq(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Неравенства"})  # закрыта — открыть можно
    lid = step["id"]
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "skip_check"})
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    for _ in range(3):
        await _answer(client, headers, lid, step, answers, correct=False)
        step = await _step(client, headers, lid)
    assert step["phase"] == "stuck" and step["stuck"]["can_explain_again"] is True
    assert step["stuck"]["prereq"] == "Уравнения"

    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "explain_again"})
    assert step["phase"] == "stuck" and step["stuck"]["example"] and step["stuck"]["can_explain_again"] is False
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "keep_going"})
    assert step["phase"] == "training"
    # пятый ответ закрывает блок: сначала итог блока (спокойная точка выхода), потом снова зависание
    while step["phase"] != "stuck":
        if step["phase"] == "block_break":
            step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "continue"})
            continue
        await _answer(client, headers, lid, step, answers, correct=False)
        step = await _step(client, headers, lid)
    assert step["stuck"]["can_explain_again"] is False

    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "postpone"})
    assert step["phase"] == "done" and step["outcome"] == "stuck"
    summary = await _post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["outcome"] == "stuck" and summary["postpone_to"] == "Уравнения"
    assert summary["mistakes_opened"] == 6  # ошибки тренировки идут в журнал, штрафа нет
    assert summary["xp_earned"] == 0


async def test_retry_once_after_a_mistake(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Системы"})
    lid = step["id"]
    await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "skip_check"})
    step = await _post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    task_id = step["task"]["id"]
    await _answer(client, headers, lid, step, answers, correct=False)
    retry = await _post(client, headers, f"/api/v1/lessons/{lid}/answer",
                        {"task_id": task_id, "answer": answers[task_id], "retry": True})
    assert retry["is_correct"] is True and retry["xp_awarded"] == 10  # без бонуса первой попытки
    await _post(client, headers, f"/api/v1/lessons/{lid}/answer",
                {"task_id": task_id, "answer": answers[task_id], "retry": True}, expect=409)
    step = await _step(client, headers, lid)
    assert step["progress"]["training"]["done"] == 1 and step["task"]["id"] != task_id


async def test_only_the_served_task_can_be_answered(client, auth_headers):
    headers, _ = auth_headers
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    other = next(t for t in (await _answers()) if t != step["task"]["id"])
    await _post(client, headers, f"/api/v1/lessons/{step['id']}/answer", {"task_id": other, "answer": "1"}, expect=409)
    # перезагрузка страницы отдаёт то же задание
    assert (await _step(client, headers, step["id"]))["task"]["id"] == step["task"]["id"]


async def test_partial_exit_and_one_active_lesson(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    first = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    await _answer(client, headers, first["id"], first, answers)
    path = {s["topic"]: s for s in (await _get(client, headers, "/api/v1/path"))["steps"]}
    assert path["Проценты"]["status"] == "in_progress" and path["Проценты"]["active_lesson_id"] == first["id"]
    assert (await _get(client, headers, "/api/v1/path"))["recommended_topic"] == "Проценты"

    # новое занятие по другой теме закрывает прежнее как частичное
    await _post(client, headers, "/api/v1/lessons", {"topic": "Прогрессии"})
    summary = await _post(client, headers, f"/api/v1/lessons/{first['id']}/finish")
    assert summary["outcome"] == "partial" and summary["counted"] is False
    assert summary["not_counted_reason"] == "too_short"


async def test_partial_exit_resumes_from_the_same_stage(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Функции"})
    for _ in range(2):
        await _answer(client, headers, step["id"], step, answers)
        step = await _step(client, headers, step["id"])
    summary = await _post(client, headers, f"/api/v1/lessons/{step['id']}/finish")
    assert summary["outcome"] == "partial" and summary["status_after"] == "in_progress"

    path = {s["topic"]: s for s in (await _get(client, headers, "/api/v1/path"))["steps"]}
    assert path["Функции"]["status"] == "in_progress" and path["Функции"]["active_lesson_id"] is None

    again = await _post(client, headers, "/api/v1/lessons", {"topic": "Функции"})
    assert again["id"] != step["id"]
    assert again["phase"] == "check" and again["progress"]["check"]["done"] == 2


async def test_passed_lesson_counts_into_rhythm(client, auth_headers):
    headers, _ = auth_headers
    lid = await _pass_lesson(client, headers, "Проценты", await _answers())
    async with AsyncSessionLocal() as db:  # растягиваем 7 попыток на 9 минут вместо реального ожидания
        attempts = (await db.scalars(select(TaskAttempt).where(TaskAttempt.session_id == lid)
                                     .order_by(TaskAttempt.created_at))).all()
        now = datetime.now(timezone.utc)
        for i, a in enumerate(attempts):
            a.created_at = now - timedelta(minutes=9 - i * 1.5)
        await db.commit()
    summary = await _post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["counted"] is True and summary["rhythm"]["done_this_week"] == 1


async def test_check_xp_once_per_topic(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    lid = await _pass_lesson(client, headers, "Проценты", answers)
    await _post(client, headers, f"/api/v1/lessons/{lid}/finish")
    async with AsyncSessionLocal() as db:
        await db.execute(update(LearningSession).where(LearningSession.id == lid)
                         .values(finished_at=datetime.now(timezone.utc) - timedelta(days=8)))
        await db.commit()
    # Через 8 дней тема ждёт повторения и рекомендуется первой
    path = await _get(client, headers, "/api/v1/path")
    assert {s["topic"]: s for s in path["steps"]}["Проценты"]["status"] == "review_due"
    assert path["recommended_topic"] == "Проценты"

    second = await _pass_lesson(client, headers, "Проценты", answers)
    summary = await _post(client, headers, f"/api/v1/lessons/{second}/finish")
    assert summary["xp_earned"] == 50 + 3 * 15  # второй раз 20 за чек не начисляется


async def test_review_only_for_mastered_and_confirms(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты", "mode": "review"}, expect=422)
    lid = await _pass_lesson(client, headers, "Проценты", answers)
    await _post(client, headers, f"/api/v1/lessons/{lid}/finish")

    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты", "mode": "review"})
    rid = step["id"]
    while step["phase"] == "review":
        await _answer(client, headers, rid, step, answers)
        step = await _step(client, headers, rid)
    assert step["outcome"] == "review_ok"
    summary = await _post(client, headers, f"/api/v1/lessons/{rid}/finish")
    assert summary["mode"] == "review" and summary["status_after"] == "mastered"


async def test_lessons_are_private(client, auth_headers):
    headers, _ = auth_headers
    step = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    await client.post("/api/v1/auth/register", json={"email": "path_peer@example.com", "password": "testpassword123",
                                                     "grade": 9, "parental_consent": True})
    token = (await client.post("/api/v1/auth/login", json={"email": "path_peer@example.com",
                                                          "password": "testpassword123"})).json()["access_token"]
    other = {"Authorization": f"Bearer {token}"}
    assert (await client.get(f"/api/v1/lessons/{step['id']}/next", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/lessons/{step['id']}/finish", headers=other)).status_code == 404
    assert (await client.post("/api/v1/lessons", headers=other, json={"topic": "Химия"})).status_code == 422


async def test_learning_endpoints_require_auth(client):
    for url in ("/api/v1/path", "/api/v1/progress/goal", "/api/v1/lessons/current"):
        assert (await client.get(url)).status_code == 401


async def test_lesson_without_activity_still_closes_in_a_day(client, auth_headers):
    """Неделю ждёт только диагностика (test_placement_oge.py), обычное занятие закрывается через сутки."""
    headers, _ = auth_headers
    lesson = await _post(client, headers, "/api/v1/lessons", {"topic": "Проценты"})
    for hours, expected in ((23, lesson["id"]), (25, None)):
        async with AsyncSessionLocal() as db:
            await db.execute(update(LearningSession).where(LearningSession.id == lesson["id"])
                             .values(started_at=datetime.now(timezone.utc) - timedelta(hours=hours)))
            await db.commit()
        current = await _get(client, headers, "/api/v1/lessons/current")
        assert (current and current["id"]) == expected
