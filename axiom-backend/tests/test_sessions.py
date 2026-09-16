"""Учебные сессии «План AXIOM», итог и ритм недели через API (W0, шаг 2)."""
from datetime import datetime, timedelta, timezone

import pytest_asyncio
from sqlalchemy import delete, select, text, update

import app.db.session as db_session
from app.core import rhythm as rhythm_rules
from app.db.session import AsyncSessionLocal
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

EXTRA_TOPIC = "Сессия"


@pytest_asyncio.fixture(autouse=True)
async def _extra_topic():
    """Вторая тема с двумя заданиями — чтобы проверить переход фокуса на соседнюю тему.
    Задания удаляются после теста: trainer_tasks не чистится между тестами (conftest)."""
    async with AsyncSessionLocal() as db:
        db.add_all([
            TrainerTask(subject="math", topic=EXTRA_TOPIC, difficulty=1, question="5 + 5 = ?",
                        options=None, correct_answer="10", explanation="Сложение."),
            TrainerTask(subject="math", topic=EXTRA_TOPIC, difficulty=1, question="7 + 7 = ?",
                        options=None, correct_answer="14", explanation="Сложение."),
        ])
        await db.commit()
    yield
    async with db_session.engine.begin() as conn:
        tables = [t.name for t in db_session.Base.metadata.sorted_tables if t.name != "trainer_tasks"]
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await conn.execute(delete(TrainerTask).where(TrainerTask.topic == EXTRA_TOPIC))


async def _answers() -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        return {str(t.id): t.correct_answer for t in (await db.scalars(select(TrainerTask))).all()}


async def _start(client, headers):
    resp = await client.post("/api/v1/sessions", headers=headers, json={"subject": "math"})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _next(client, headers, session_id):
    resp = await client.get(f"/api/v1/sessions/{session_id}/next-task", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _answer(client, headers, session_id, task_id, answer):
    resp = await client.post("/api/v1/trainer/submit", headers=headers,
                             json={"task_id": task_id, "answer": answer, "session_id": session_id})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _run_whole_session(client, headers, correct=True):
    answers = await _answers()
    session = await _start(client, headers)
    blocks = []
    step = await _next(client, headers, session["id"])
    if step["block"] == "choose_focus":
        await client.post(f"/api/v1/sessions/{session['id']}/focus", headers=headers, json={"topic": "Тест"})
        step = await _next(client, headers, session["id"])
    while step["block"] != "done":
        blocks.append(step["block"])
        task_id = step["task"]["id"]
        await _answer(client, headers, session["id"], task_id, answers[task_id] if correct else "999")
        step = await _next(client, headers, session["id"])
    return session, blocks, step


async def test_start_new_session_and_resume(client, auth_headers):
    headers, _ = auth_headers
    session = await _start(client, headers)
    assert session["status"] == "active" and session["resumed"] is False
    assert session["warmup_topics"] == []  # новичку нечего повторять
    assert {o["topic"] for o in session["focus_options"]} == {"Тест", EXTRA_TOPIC}
    assert all(o["state"] == "not_started" and o["reason"] for o in session["focus_options"])

    again = await _start(client, headers)
    assert again["id"] == session["id"] and again["resumed"] is True
    current = (await client.get("/api/v1/sessions/current", headers=headers)).json()
    assert current["id"] == session["id"]


async def test_sessions_are_math_only_on_w0(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.post("/api/v1/sessions", headers=headers, json={"subject": "russian"})
    assert resp.status_code == 422


async def test_focus_is_chosen_then_tasks_are_served_and_blocks_recorded(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    session = await _start(client, headers)
    step = await _next(client, headers, session["id"])
    assert step["block"] == "choose_focus" and step["task"] is None

    chosen = await client.post(f"/api/v1/sessions/{session['id']}/focus", headers=headers, json={"topic": "Тест"})
    assert chosen.json()["focus_topic"] == "Тест"

    step = await _next(client, headers, session["id"])
    assert step["block"] == "focus" and step["task"]["topic"] == "Тест"
    # перезагрузка страницы не меняет выданное задание
    assert (await _next(client, headers, session["id"]))["task"]["id"] == step["task"]["id"]

    await _answer(client, headers, session["id"], step["task"]["id"], answers[step["task"]["id"]])
    after = await _next(client, headers, session["id"])
    assert after["progress"]["focus"]["done"] == 1
    assert after["task"]["id"] != step["task"]["id"]


async def test_retry_of_same_task_is_not_counted_twice(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    session = await _start(client, headers)
    await _next(client, headers, session["id"])
    await client.post(f"/api/v1/sessions/{session['id']}/focus", headers=headers, json={"topic": "Тест"})
    step = await _next(client, headers, session["id"])
    task_id = step["task"]["id"]

    await _answer(client, headers, session["id"], task_id, "999")
    retry = await _answer(client, headers, session["id"], task_id, answers[task_id])
    assert retry["is_correct"] is True and retry["xp_awarded"] == 10  # без бонуса первой попытки

    after = await _next(client, headers, session["id"])
    assert after["progress"]["focus"]["done"] == 1
    assert after["task"]["id"] != task_id


async def test_focus_switches_to_next_topic_when_bank_runs_out(client, auth_headers):
    headers, _ = auth_headers
    session, blocks, done = await _run_whole_session(client, headers)
    assert blocks == ["focus"] * 4  # 2 задания «Тест» + 2 задания соседней темы, дальше банк исчерпан
    assert done["progress"]["focus"] == {"done": 4, "target": 4}


async def test_wrong_answers_lead_to_fix_block(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    session = await _start(client, headers)
    await _next(client, headers, session["id"])
    await client.post(f"/api/v1/sessions/{session['id']}/focus", headers=headers, json={"topic": "Тест"})

    # ошибка в первом задании темы «Тест», остальные три — верно, но без второго
    # задания «Тест» (оно уже было в сессии) исправлять нечем → fix исчерпан
    step = await _next(client, headers, session["id"])
    await _answer(client, headers, session["id"], step["task"]["id"], "999")
    step = await _next(client, headers, session["id"])
    while step["block"] == "focus":
        await _answer(client, headers, session["id"], step["task"]["id"], answers[step["task"]["id"]])
        step = await _next(client, headers, session["id"])
    assert step["block"] == "done"
    assert step["progress"]["fix"] == {"done": 0, "target": 0}


async def _spread_session_attempts(session_id, minutes):
    """Растягивает уже сделанные попытки сессии на `minutes` минут назад от текущего
    момента — вместо реального ожидания в тесте."""
    async with AsyncSessionLocal() as db:
        attempts = (await db.scalars(select(TaskAttempt).where(TaskAttempt.session_id == session_id)
                                     .order_by(TaskAttempt.created_at))).all()
        now = datetime.now(timezone.utc)
        step = minutes / max(len(attempts) - 1, 1)
        for i, attempt in enumerate(attempts):
            attempt.created_at = now - timedelta(minutes=minutes - i * step)
        await db.commit()


async def test_plan_rushed_in_seconds_is_not_counted(client, auth_headers):
    headers, _ = auth_headers
    session, _, _ = await _run_whole_session(client, headers)
    summary = (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=headers)).json()
    assert summary["counted"] is False and summary["not_counted_reason"] == "too_short"


async def test_completed_plan_is_counted_once_per_day(client, auth_headers):
    headers, _ = auth_headers
    session, _, _ = await _run_whole_session(client, headers)
    await _spread_session_attempts(session["id"], minutes=9)  # 4 попытки с шагом 3 мин — паузы не урезаются
    summary = (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=headers)).json()
    assert summary["counted"] is True and summary["not_counted_reason"] is None
    assert summary["tasks_answered"] == 4 and summary["correct_answers"] == 4
    # 4 × (10 + 5) за задания + 30 за засчитанную сессию
    assert summary["xp_earned"] == 4 * 15 + 30
    assert summary["rhythm"]["done_this_week"] == 1
    assert {t["topic"] for t in summary["topics"]} == {"Тест", EXTRA_TOPIC}
    assert all(t["state_before"] == "not_started" and t["state_after"] == "intro" for t in summary["topics"])

    # повторный finish — тот же итог, без повторного начисления
    again = (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=headers)).json()
    assert again["xp_earned"] == summary["xp_earned"]
    assert (await client.get("/api/v1/progress/me", headers=headers)).json()["xp_total"] == 90

    second = await _start(client, headers)
    assert second["id"] != session["id"]
    second_summary = await _finish_with_active_minutes(client, headers, second["id"], minutes=25)
    assert second_summary["counted"] is False
    assert second_summary["not_counted_reason"] == "already_counted_today"


async def _finish_with_active_minutes(client, headers, session_id, minutes):
    """Сессия с попытками, растянутыми на `minutes` минут активной работы (шаг 2 минуты)."""
    async with AsyncSessionLocal() as db:
        session = await db.get(LearningSession, session_id)
        task = (await db.scalars(select(TrainerTask).limit(1))).first()
        now = datetime.now(timezone.utc)
        for m in range(minutes, -1, -2):
            db.add(TaskAttempt(user_id=session.user_id, task_id=task.id, submitted_answer="0", is_correct=False,
                               session_id=session.id, created_at=now - timedelta(minutes=m)))
        await db.commit()
    return (await client.post(f"/api/v1/sessions/{session_id}/finish", headers=headers)).json()


async def test_short_session_is_not_counted(client, auth_headers):
    headers, _ = auth_headers
    answers = await _answers()
    session = await _start(client, headers)
    await _next(client, headers, session["id"])
    await client.post(f"/api/v1/sessions/{session['id']}/focus", headers=headers, json={"topic": "Тест"})
    step = await _next(client, headers, session["id"])
    await _answer(client, headers, session["id"], step["task"]["id"], answers[step["task"]["id"]])

    summary = (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=headers)).json()
    assert summary["counted"] is False and summary["not_counted_reason"] == "too_short"
    assert summary["rhythm"]["done_this_week"] == 0


async def test_twenty_active_minutes_count_without_finishing_plan(client, auth_headers):
    headers, _ = auth_headers
    session = await _start(client, headers)
    summary = await _finish_with_active_minutes(client, headers, session["id"], minutes=22)
    assert summary["counted"] is True
    assert summary["active_minutes"] >= 20


async def test_empty_session_is_abandoned(client, auth_headers):
    headers, _ = auth_headers
    session = await _start(client, headers)
    summary = (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=headers)).json()
    assert summary["counted"] is False and summary["not_counted_reason"] == "empty"


async def test_stale_session_is_finalized_lazily(client, auth_headers):
    headers, _ = auth_headers
    session = await _start(client, headers)
    async with AsyncSessionLocal() as db:
        await db.execute(update(LearningSession).where(LearningSession.id == session["id"])
                         .values(started_at=datetime.now(timezone.utc) - timedelta(hours=30)))
        await db.commit()

    fresh = await _start(client, headers)
    assert fresh["id"] != session["id"] and fresh["resumed"] is False
    async with AsyncSessionLocal() as db:
        assert (await db.get(LearningSession, session["id"])).status == "abandoned"


async def test_session_access_is_per_user(client, auth_headers):
    headers, _ = auth_headers
    session = await _start(client, headers)
    await client.post("/api/v1/auth/register", json={"email": "sess_peer@example.com", "password": "testpassword123",
                                                     "grade": 9, "parental_consent": True})
    token = (await client.post("/api/v1/auth/login", json={"email": "sess_peer@example.com",
                                                          "password": "testpassword123"})).json()["access_token"]
    other = {"Authorization": f"Bearer {token}"}
    assert (await client.get(f"/api/v1/sessions/{session['id']}/next-task", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/sessions/{session['id']}/finish", headers=other)).status_code == 404

    answers = await _answers()
    task_id = next(iter(answers))
    foreign = await client.post("/api/v1/trainer/submit", headers=other,
                                json={"task_id": task_id, "answer": "1", "session_id": session["id"]})
    assert foreign.status_code == 404


async def test_rhythm_defaults_and_goal_change(client, auth_headers):
    headers, _ = auth_headers
    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    assert rhythm["goal"] == 3 and rhythm["current_streak"] == 0 and len(rhythm["days"]) == 7
    assert sum(d["is_today"] for d in rhythm["days"]) == 1

    # без истории — цель сразу (выбор на онбординге)
    await client.patch("/api/v1/progress/settings", headers=headers, json={"rhythm_goal": 2})
    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    assert rhythm["goal"] == 2

    # после первой засчитанной сессии — только со следующей недели
    session = await _start(client, headers)
    await _finish_with_active_minutes(client, headers, session["id"], minutes=22)
    await client.patch("/api/v1/progress/settings", headers=headers, json={"rhythm_goal": 4})
    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    assert rhythm["goal"] == 2 and rhythm["next_week_goal"] == 4

    bad = await client.patch("/api/v1/progress/settings", headers=headers, json={"rhythm_goal": 7})
    assert bad.status_code == 422


async def test_streak_counts_past_weeks_from_history(client, auth_headers):
    headers, email = auth_headers
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        today = datetime.now(timezone.utc).astimezone(rhythm_rules_tz(user)).date()
        monday = rhythm_rules.week_start(today)
        # две прошлые недели по 3 засчитанные сессии (пн, ср, пт)
        for weeks_ago in (1, 2):
            for offset in (0, 2, 4):
                db.add(LearningSession(user_id=user.id, subject="math", status="completed", plan={},
                                       skills_before={}, counted=True,
                                       counted_local_date=monday - timedelta(weeks=weeks_ago) + timedelta(days=offset)))
        await db.commit()

    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    assert rhythm["current_streak"] == 2 and rhythm["best_streak"] == 2
    assert rhythm["last_week_met"] is True


def rhythm_rules_tz(user):
    from app.core.progress import resolve_timezone
    return resolve_timezone(user.timezone)


async def test_pause_validation_and_deletion(client, auth_headers):
    headers, email = auth_headers
    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    today = next(d["date"] for d in rhythm["days"] if d["is_today"])
    start = datetime.fromisoformat(today).date() + timedelta(days=3)

    def body(s, e):
        return {"start_date": s.isoformat(), "end_date": e.isoformat()}

    assert (await client.post("/api/v1/progress/rhythm/pauses", headers=headers,
                              json=body(start, start - timedelta(days=1)))).status_code == 422
    assert (await client.post("/api/v1/progress/rhythm/pauses", headers=headers,
                              json=body(start, start + timedelta(days=14)))).status_code == 422
    too_early = datetime.fromisoformat(rhythm["earliest_pause_start"]).date() - timedelta(days=1)
    assert (await client.post("/api/v1/progress/rhythm/pauses", headers=headers,
                              json=body(too_early, too_early))).status_code == 422

    created = await client.post("/api/v1/progress/rhythm/pauses", headers=headers, json=body(start, start + timedelta(days=4)))
    assert created.status_code == 201
    overlap = await client.post("/api/v1/progress/rhythm/pauses", headers=headers, json=body(start + timedelta(days=2), start + timedelta(days=5)))
    assert overlap.status_code == 409

    rhythm = (await client.get("/api/v1/progress/rhythm", headers=headers)).json()
    assert [p["id"] for p in rhythm["pauses"]] == [created.json()["id"]]

    # будущую паузу можно отменить, начавшуюся — нет
    assert (await client.delete(f"/api/v1/progress/rhythm/pauses/{created.json()['id']}", headers=headers)).status_code == 204
    started = await client.post("/api/v1/progress/rhythm/pauses", headers=headers,
                                json=body(datetime.fromisoformat(today).date(), datetime.fromisoformat(today).date()))
    assert started.status_code == 201
    assert (await client.delete(f"/api/v1/progress/rhythm/pauses/{started.json()['id']}", headers=headers)).status_code == 409


async def test_rhythm_endpoints_require_auth(client):
    assert (await client.get("/api/v1/progress/rhythm")).status_code == 401
    assert (await client.post("/api/v1/sessions", json={"subject": "math"})).status_code == 401
