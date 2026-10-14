async def test_feedback_requires_auth(client):
    resp = await client.post("/api/v1/feedback", json={"message": "Сломалась кнопка"})
    assert resp.status_code == 401


async def test_feedback_submit_success(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.post(
        "/api/v1/feedback",
        headers=headers,
        json={"message": "Сломалась кнопка в тренажёре", "page": "/trainer"},
    )
    assert resp.status_code == 201
    assert resp.json()["detail"]


async def test_feedback_requires_nonempty_message(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.post("/api/v1/feedback", headers=headers, json={"message": ""})
    assert resp.status_code == 422


async def test_feedback_page_is_optional(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.post("/api/v1/feedback", headers=headers, json={"message": "Без указания страницы"})
    assert resp.status_code == 201


async def test_feedback_persisted_with_correct_user(client, auth_headers):
    from sqlalchemy import select

    from app.db.session import AsyncSessionLocal
    from app.models.feedback import Feedback

    headers, email = auth_headers
    await client.post(
        "/api/v1/feedback", headers=headers, json={"message": "Проверка записи в БД", "page": "/dashboard"}
    )

    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(Feedback).where(Feedback.message == "Проверка записи в БД"))
        assert row is not None
        assert row.page == "/dashboard"


async def test_feedback_rate_limit_per_user_returns_429(client, auth_headers):
    """10/час по user_id — см. rate_limit_by_key("feedback", ...) в feedback.py."""
    headers, _ = auth_headers
    limit = 10
    last_status = None
    for _ in range(limit + 2):
        resp = await client.post(
            "/api/v1/feedback", headers=headers, json={"message": "спам"}
        )
        last_status = resp.status_code
    assert last_status == 429


async def _login(client, email):
    password = "testpassword123"
    await client.post("/api/v1/auth/register", json={"email": email, "password": password, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_task_report_without_text_reaches_admin_with_task(client, monkeypatch):
    """«Сообщить об ошибке» у задания: категория без текста, оператор видит условие и ответ задания, но не почту."""
    from sqlalchemy import select

    from app.core.config import settings
    from app.db.session import AsyncSessionLocal
    from app.models.trainer import TrainerTask

    monkeypatch.setattr(settings, "admin_emails", "boss@axiom-mvp.ru")
    pupil = await _login(client, "pupil@school.ru")
    async with AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).limit(1))
    resp = await client.post("/api/v1/feedback", headers=pupil, json={
        "category": "wrong_check", "task_id": str(task.id), "page": "/oge", "context": {"student_answer": "0,5"}})
    assert resp.status_code == 201
    assert (await client.get("/api/v1/admin/feedback", headers=pupil)).status_code == 404   # ученику — нет

    admin = await _login(client, "boss@axiom-mvp.ru")
    items = (await client.get("/api/v1/admin/feedback", headers=admin)).json()
    assert len(items) == 1
    item = items[0]
    assert item["category"] == "wrong_check" and item["context"] == {"student_answer": "0,5"}
    assert item["task"]["question"] == task.question and item["task"]["correct_answer"] == task.correct_answer
    assert "pupil@school.ru" not in str(items)

    assert (await client.patch(f"/api/v1/admin/feedback/{item['id']}", headers=admin, json={"status": "done"})).status_code == 204
    assert (await client.get("/api/v1/admin/feedback", headers=admin)).json() == []          # новых нет
    assert len((await client.get("/api/v1/admin/feedback?status=done", headers=admin)).json()) == 1
    assert (await client.patch(f"/api/v1/admin/feedback/{item['id']}", headers=pupil, json={"status": "new"})).status_code == 404


async def test_report_validation(client, auth_headers):
    headers, _ = auth_headers
    bad = [
        {"category": "nonsense"},
        {"category": "unclear", "task_id": "not-a-uuid"},
        {"category": "ai_wrong", "context": {f"k{i}": "x" for i in range(7)}},
        {"category": "ai_wrong", "context": {"answer": "x" * 4000}},
        {"message": "   "},
    ]
    for body in bad:
        assert (await client.post("/api/v1/feedback", headers=headers, json=body)).status_code == 422, body
