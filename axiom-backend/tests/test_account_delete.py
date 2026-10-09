"""Удаление аккаунта по запросу (152-ФЗ, отзыв согласия): удаляется всё, что связано с учеником, и ничего чужого;
случайно, чужими руками или перебором пароля аккаунт не удалить."""
from sqlalchemy import func, select

import app.db.session as db_session
from app.db.session import Base

FRONT = "http://localhost:3000"
CSRF = {"X-Requested-With": "axiom", "Origin": FRONT}
PASSWORD = "testpassword123"


async def register(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}, resp.json()


async def make_history(client, headers, anon):
    """Следы ученика во всех основных таблицах: цель, попытки, ошибка, занятие, XP, обратная связь, событие, чат."""
    await client.put("/api/v1/progress/goal", json={"target_grade": 4, "rhythm_goal": 3, "study_days": []}, headers=headers)
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    await client.post("/api/v1/trainer/submit", json={"task_id": task["id"], "answer": "-99999"}, headers=headers)
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    await client.post("/api/v1/trainer/submit", json={"task_id": task["id"], "answer": "4"}, headers=headers)
    await client.post("/api/v1/feedback", json={"message": "всё ок"}, headers=headers)
    await client.post("/api/v1/events", json={"event_name": "path_viewed", "anonymous_id": anon,
                                             "occurred_at": "2026-10-09T10:00:00Z"}, headers=headers)
    await client.post("/api/v1/assistant/chat", json={"message": "что такое процент?", "subject": "math"}, headers=headers)


async def rows_of(user_id) -> dict[str, int]:
    """Сколько строк каждой таблицы ссылается на ученика."""
    counts = {}
    async with db_session.AsyncSessionLocal() as db:
        for table in Base.metadata.sorted_tables:
            key = table.c.id if table.name == "users" else table.c.get("user_id")
            if key is not None:
                n = await db.scalar(select(func.count()).select_from(table).where(key == user_id))
                if n:
                    counts[table.name] = n
    return counts


async def events_with_anonymous_id(anon: str) -> int:
    from app.models.analytics import AnalyticsEvent
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(AnalyticsEvent).where(AnalyticsEvent.anonymous_id == anon))


async def test_delete_removes_every_trace_of_the_student_and_nothing_else(client):
    headers, _ = await register(client, "leaver@example.com")
    other_headers, _ = await register(client, "stayer@example.com")
    await make_history(client, headers, "anon-leaver")
    await make_history(client, other_headers, "anon-stayer")
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    other = (await client.get("/api/v1/auth/me", headers=other_headers)).json()

    before = await rows_of(me["id"])
    other_before = await rows_of(other["id"])
    assert {"users", "task_attempts", "mistakes", "knowledge_state", "analytics_events", "feedback", "chat_sessions"} <= set(before)

    resp = await client.post("/api/v1/auth/delete-account", json={"confirm": "удалить", "password": PASSWORD}, headers=headers)
    assert resp.status_code == 204
    assert await rows_of(me["id"]) == {}                       # включая события аналитики (у них SET NULL)
    assert await rows_of(other["id"]) == other_before       # данные другого ученика не тронуты
    # У событий ON DELETE SET NULL: неудалённое событие потеряло бы user_id и спряталось от проверки выше,
    # поэтому ищем его по собственному anonymous_id.
    assert await events_with_anonymous_id("anon-leaver") == 0
    assert await events_with_anonymous_id("anon-stayer") == 1
    assert (await client.get("/api/v1/auth/me", headers=other_headers)).status_code == 200


async def test_deleted_student_cannot_use_old_tokens_or_log_in(client):
    headers, tokens = await register(client, "gone@example.com")
    await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": PASSWORD}, headers=headers)
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code == 401
    assert (await client.post("/api/v1/auth/login", json={"email": "gone@example.com", "password": PASSWORD})).status_code == 401


async def test_wrong_password_or_missing_word_keeps_the_account(client):
    headers, _ = await register(client, "careful@example.com")
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()

    wrong = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": "not-my-password"}, headers=headers)
    assert wrong.status_code == 403
    no_password = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ"}, headers=headers)
    assert no_password.status_code == 403
    no_word = await client.post("/api/v1/auth/delete-account", json={"confirm": "да", "password": PASSWORD}, headers=headers)
    assert no_word.status_code == 422
    assert "users" in await rows_of(me["id"])


async def test_password_cannot_be_brute_forced_through_deletion(client):
    headers, _ = await register(client, "target@example.com")
    for _ in range(5):
        await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": "guess-1234"}, headers=headers)
    blocked = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": PASSWORD}, headers=headers)
    assert blocked.status_code == 429


async def test_requires_a_session(client):
    resp = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": PASSWORD})
    assert resp.status_code == 401


async def test_cookie_session_needs_csrf_header_and_gets_cookies_cleared(client):
    await register(client, "cookie_leaver@example.com")   # httpx-клиент держит cookie сессии

    forged = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": PASSWORD})
    assert forged.status_code == 403                        # без защитного заголовка — как запрос с чужого сайта

    resp = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ", "password": PASSWORD}, headers=CSRF)
    assert resp.status_code == 204
    cleared = " ".join(resp.headers.get_list("set-cookie")).lower()
    assert "axiom_access" in cleared and "axiom_refresh" in cleared and "max-age=0" in cleared


async def test_vk_student_without_password_confirms_with_the_word_only(client):
    headers, _ = await register(client, "vk_like@example.com")
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    async with db_session.AsyncSessionLocal() as db:
        from app.models.user import User
        user = await db.get(User, me["id"])
        user.password_hash = None                           # как у ученика, вошедшего через VK ID
        await db.commit()

    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["has_password"] is False
    resp = await client.post("/api/v1/auth/delete-account", json={"confirm": "УДАЛИТЬ"}, headers=headers)
    assert resp.status_code == 204


async def test_me_reports_has_password(client):
    headers, _ = await register(client, "haspw@example.com")
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["has_password"] is True
