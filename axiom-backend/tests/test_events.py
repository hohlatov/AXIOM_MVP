from datetime import datetime, timezone


def _event(event_name="task_started", **overrides):
    payload = {
        "event_name": event_name,
        "anonymous_id": "anon-123",
        "properties": {},
        "occurred_at": datetime.now(timezone.utc).isoformat(),
    }
    payload.update(overrides)
    return payload


async def test_event_accepted_without_auth(client):
    resp = await client.post("/api/v1/events", json=_event("signup_failed", properties={"error_code": "email_taken"}))
    assert resp.status_code == 202


async def test_event_rejects_unknown_event_name(client):
    resp = await client.post("/api/v1/events", json=_event("not_a_real_event"))
    assert resp.status_code == 422


async def test_event_records_user_id_from_token_not_body(client, auth_headers):
    """user_id должен браться из JWT, а не из того, что пришлёт клиент в properties —
    иначе можно было бы приписывать события чужому пользователю."""
    from sqlalchemy import select

    from app.db.session import AsyncSessionLocal
    from app.models.analytics import AnalyticsEvent

    headers, _ = auth_headers
    resp = await client.post(
        "/api/v1/events",
        headers=headers,
        json=_event("task_started", properties={"user_id": "00000000-0000-0000-0000-000000000000"}),
    )
    assert resp.status_code == 202

    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(AnalyticsEvent).where(AnalyticsEvent.anonymous_id == "anon-123")
        )
        assert row is not None
        assert row.user_id is not None
        assert str(row.user_id) != "00000000-0000-0000-0000-000000000000"


async def test_event_without_auth_has_null_user_id(client):
    from sqlalchemy import select

    from app.db.session import AsyncSessionLocal
    from app.models.analytics import AnalyticsEvent

    await client.post("/api/v1/events", json=_event("dashboard_viewed", **{"anonymous_id": "anon-anon"}))

    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(AnalyticsEvent).where(AnalyticsEvent.anonymous_id == "anon-anon"))
        assert row is not None
        assert row.user_id is None


async def test_event_properties_persisted(client):
    from sqlalchemy import select

    from app.db.session import AsyncSessionLocal
    from app.models.analytics import AnalyticsEvent

    await client.post(
        "/api/v1/events",
        json=_event("task_failed", anonymous_id="anon-props", properties={"topic": "Уравнения", "difficulty": 2}),
    )

    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(AnalyticsEvent).where(AnalyticsEvent.anonymous_id == "anon-props"))
        assert row is not None
        assert row.properties == {"topic": "Уравнения", "difficulty": 2}


async def test_event_rate_limit_per_anonymous_id_returns_429(client):
    """300/час по anonymous_id — см. rate_limit_by_key("events", ...) в events.py."""
    limit = 300
    last_status = None
    for _ in range(limit + 2):
        resp = await client.post("/api/v1/events", json=_event("dashboard_viewed", anonymous_id="anon-spam"))
        last_status = resp.status_code
    assert last_status == 429
