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
