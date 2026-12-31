"""XP, уровень и журнал ошибок через API (W0 геймификации, app/api/v1/progress.py)."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

from app.core.progress import local_day_start, resolve_timezone
from app.db.session import AsyncSessionLocal
from app.models.progress import Mistake
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User


async def _tasks(topic="Тест"):
    async with AsyncSessionLocal() as db:
        tasks = (await db.scalars(select(TrainerTask).where(TrainerTask.topic == topic).order_by(TrainerTask.question))).all()
    return tasks  # "2 + 2 = ?" (4), "3 + 3 = ?" (6)


async def _submit(client, headers, task_id, answer):
    resp = await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": str(task_id), "answer": answer})
    assert resp.status_code == 200
    return resp.json()


async def test_first_try_correct_awards_base_and_bonus(client, auth_headers):
    headers, _ = auth_headers
    task, _ = await _tasks()
    body = await _submit(client, headers, task.id, "4")
    assert body["xp_awarded"] == 15
    assert body["xp_total"] == 15
    assert body["level"] == 1 and body["level_up"] is False
    assert body["mistake_id"] is None

    progress = (await client.get("/api/v1/progress/me", headers=headers)).json()
    assert progress["xp_total"] == 15
    assert progress["xp_into_level"] == 15 and progress["xp_for_next_level"] == 140


async def test_resolving_same_task_again_gives_no_xp(client, auth_headers):
    headers, _ = auth_headers
    task, _ = await _tasks()
    await _submit(client, headers, task.id, "4")
    again = await _submit(client, headers, task.id, "4")
    assert again["xp_awarded"] == 0
    assert again["xp_total"] == 15


async def test_wrong_answer_opens_single_mistake_per_task(client, auth_headers):
    headers, _ = auth_headers
    task, _ = await _tasks()
    assert (await client.get("/api/v1/progress/me", headers=headers)).json()["has_answers"] is False
    first = await _submit(client, headers, task.id, "5")
    # только неверные ответы, XP ноль — но ученик уже не новичок: главная не показывает экран знакомства
    assert (await client.get("/api/v1/progress/me", headers=headers)).json()["has_answers"] is True
    assert first["xp_awarded"] == 0 and first["mistake_id"]
    second = await _submit(client, headers, task.id, "7")
    assert second["mistake_id"] == first["mistake_id"]

    active = (await client.get("/api/v1/mistakes", headers=headers)).json()
    assert len(active) == 1
    assert active[0]["status"] == "open" and active[0]["submitted_answer"] == "5"
    assert (await client.get("/api/v1/progress/me", headers=headers)).json()["open_mistakes"] == 1


async def test_correct_after_wrong_on_same_task_does_not_fix_mistake(client, auth_headers):
    """Верный ответ на то же задание после показанного решения — память, а не исправление."""
    headers, _ = auth_headers
    task, _ = await _tasks()
    await _submit(client, headers, task.id, "5")
    body = await _submit(client, headers, task.id, "4")
    assert body["mistakes_fixed"] == 0
    assert body["xp_awarded"] == 10  # без бонуса первой попытки
    assert len((await client.get("/api/v1/mistakes", headers=headers)).json()) == 1


async def test_mistake_fixed_by_other_task_after_a_day(client, auth_headers):
    headers, _ = auth_headers
    task_a, task_b = await _tasks()
    wrong = await _submit(client, headers, task_a.id, "5")

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Mistake).where(Mistake.id == wrong["mistake_id"])
            .values(created_at=datetime.now(timezone.utc) - timedelta(days=2))
        )
        await db.commit()

    body = await _submit(client, headers, task_b.id, "6")
    assert body["mistakes_fixed"] == 1
    assert body["xp_awarded"] == 10 + 5 + 20
    assert (await client.get("/api/v1/mistakes", headers=headers)).json() == []
    fixed = (await client.get("/api/v1/mistakes", params={"status": "fixed"}, headers=headers)).json()
    assert fixed[0]["status"] == "fixed" and fixed[0]["fixed_at"]


@pytest.mark.parametrize("before_midnight,fixed", [(0, 0), (1, 1)])
async def test_mistake_made_yesterday_is_fixed_before_24_hours_pass(client, auth_headers, before_midnight, fixed):
    """Правило — следующий календарный день ученика, а не ровно сутки."""
    headers, _ = auth_headers
    task_a, task_b = await _tasks()
    wrong = await _submit(client, headers, task_a.id, "5")
    made = local_day_start(datetime.now(timezone.utc), resolve_timezone(None)) - timedelta(minutes=before_midnight)
    async with AsyncSessionLocal() as db:
        await db.execute(update(Mistake).where(Mistake.id == wrong["mistake_id"]).values(created_at=made))
        await db.commit()
    assert (await _submit(client, headers, task_b.id, "6"))["mistakes_fixed"] == fixed


async def test_mistake_not_fixed_within_a_day(client, auth_headers):
    headers, _ = auth_headers
    task_a, task_b = await _tasks()
    await _submit(client, headers, task_a.id, "5")
    body = await _submit(client, headers, task_b.id, "6")
    assert body["mistakes_fixed"] == 0
    assert len((await client.get("/api/v1/mistakes", headers=headers)).json()) == 1


async def test_review_marks_reviewed_and_offers_analog(client, auth_headers):
    headers, _ = auth_headers
    task_a, task_b = await _tasks()
    wrong = await _submit(client, headers, task_a.id, "5")

    resp = await client.post(f"/api/v1/mistakes/{wrong['mistake_id']}/review", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["mistake"]["status"] == "reviewed" and body["mistake"]["reviewed_at"]
    assert body["correct_answer"] == "4" and body["explanation"]
    assert body["analog_task"]["id"] == str(task_b.id)
    assert "correct_answer" not in body["analog_task"]

    # повторный просмотр идемпотентен
    again = (await client.post(f"/api/v1/mistakes/{wrong['mistake_id']}/review", headers=headers)).json()
    assert again["mistake"]["reviewed_at"] == body["mistake"]["reviewed_at"]


async def test_other_user_cannot_review_or_see_mistake(client, auth_headers):
    headers, _ = auth_headers
    task, _ = await _tasks()
    wrong = await _submit(client, headers, task.id, "5")

    other_email = "other_progress@example.com"
    await client.post("/api/v1/auth/register",
                      json={"email": other_email, "password": "testpassword123", "grade": 9, "parental_consent": True})
    token = (await client.post("/api/v1/auth/login",
                               json={"email": other_email, "password": "testpassword123"})).json()["access_token"]
    other = {"Authorization": f"Bearer {token}"}

    assert (await client.post(f"/api/v1/mistakes/{wrong['mistake_id']}/review", headers=other)).status_code == 404
    assert (await client.get("/api/v1/mistakes", headers=other)).json() == []
    assert (await client.get("/api/v1/progress/me", headers=other)).json()["xp_total"] == 0


async def test_progress_endpoints_require_auth(client):
    assert (await client.get("/api/v1/progress/me")).status_code == 401
    assert (await client.get("/api/v1/mistakes")).status_code == 401


async def test_timezone_setting(client, auth_headers):
    headers, _ = auth_headers
    ok = await client.patch("/api/v1/progress/settings", headers=headers, json={"timezone": "Asia/Vladivostok"})
    assert ok.status_code == 200 and ok.json()["timezone"] == "Asia/Vladivostok"
    bad = await client.patch("/api/v1/progress/settings", headers=headers, json={"timezone": "Mars/Olympus"})
    assert bad.status_code == 422


async def test_daily_hard_cap_stops_xp(client, auth_headers):
    """После 90 минут активной работы за день XP не начисляется, но ответ проверяется."""
    headers, email = auth_headers
    task, _ = await _tasks()
    now = datetime.now(timezone.utc)
    # пояс, в котором от начала местных суток прошло больше 2 часов, — чтобы 95 минут
    # истории гарантированно попали в «сегодня» независимо от времени запуска теста
    tz_name = next(z for z in ("Europe/Moscow", "America/New_York", "Asia/Tokyo", "Pacific/Honolulu")
                   if now.astimezone(ZoneInfo(z)).hour >= 2)
    await client.patch("/api/v1/progress/settings", headers=headers, json={"timezone": tz_name})

    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        # попытки каждые 2 минуты последние ~96 минут, на другом задании
        _, other_task = await _tasks()
        for minutes_ago in range(96, 0, -2):
            db.add(TaskAttempt(user_id=user.id, task_id=other_task.id, submitted_answer="0", is_correct=False,
                               created_at=now - timedelta(minutes=minutes_ago)))
        await db.commit()

    body = await _submit(client, headers, task.id, "4")
    assert body["is_correct"] is True
    assert body["xp_awarded"] == 0


async def test_skill_map_exposes_state(client, auth_headers):
    headers, _ = auth_headers
    before = (await client.get("/api/v1/trainer/skill-map", params={"subject": "math"}, headers=headers)).json()[0]
    assert before["state"] == "not_started" and before["review_due"] is False
    task, _ = await _tasks()
    await _submit(client, headers, task.id, "4")
    after = (await client.get("/api/v1/trainer/skill-map", params={"subject": "math"}, headers=headers)).json()[0]
    assert after["state"] == "intro"
