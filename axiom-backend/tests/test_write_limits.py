"""Лимит записей на ученика (technical-debt.md, C2): скрипт с валидным токеном не должен засыпать БД.
Лимит в тестах занижен до 3, чтобы не делать сотню запросов на каждый эндпоинт."""
import uuid

import pytest

from app.core import write_limit

NIL = "00000000-0000-0000-0000-000000000000"

# (метод, адрес, тело) — запросы заведомо «ни о чём» (чужие id, пустые данные): важно только, что лимит срабатывает
# раньше обработчика, а до лимита ответы любые, кроме 429.
WRITE_ENDPOINTS = [
    ("POST", "/api/v1/trainer/submit", {"task_id": NIL, "answer": "1"}),
    ("POST", "/api/v1/lessons", {"topic": "Проценты"}),
    ("POST", f"/api/v1/lessons/{NIL}/answer", {"task_id": NIL, "answer": "1"}),
    ("POST", f"/api/v1/lessons/{NIL}/action", {"action": "continue"}),
    ("POST", f"/api/v1/lessons/{NIL}/finish", None),
    ("POST", "/api/v1/placement", None),
    ("POST", f"/api/v1/placement/{NIL}/answer", {"task_id": NIL, "answer": "1"}),
    ("POST", f"/api/v1/placement/{NIL}/finish", None),
    ("POST", "/api/v1/diagnostics/start?subject=math", None),
    ("POST", "/api/v1/diagnostics/answer", {"session_id": NIL, "item_id": "x", "answer": "1"}),
    ("POST", f"/api/v1/diagnostics/{NIL}/finalize", None),
    ("POST", f"/api/v1/mistakes/{NIL}/review", None),
    ("POST", "/api/v1/feedback", {"message": "тест"}),
]


@pytest.fixture(autouse=True)
def tiny_limit(monkeypatch):
    monkeypatch.setattr(write_limit, "WRITE_LIMIT", 3)


@pytest.mark.parametrize("method, url, body", WRITE_ENDPOINTS, ids=[f"{m} {u.split('?')[0]}" for m, u, _ in WRITE_ENDPOINTS])
async def test_writes_are_limited_per_student(client, auth_headers, method, url, body):
    headers, _ = auth_headers
    codes = [(await client.request(method, url, headers=headers, json=body)).status_code for _ in range(4)]
    assert 429 not in codes[:3], codes
    assert codes[3] == 429, codes


async def test_the_limit_is_shared_across_write_endpoints_of_one_student(client, auth_headers):
    headers, _ = auth_headers
    for _ in range(3):
        await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": NIL, "answer": "1"})
    resp = await client.post("/api/v1/feedback", headers=headers, json={"message": "тест"})
    assert resp.status_code == 429


async def test_one_student_does_not_block_another(client, auth_headers):
    headers, _ = auth_headers
    for _ in range(4):
        await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": NIL, "answer": "1"})

    email = f"other_{uuid.uuid4().hex[:6]}@example.com"
    await client.post("/api/v1/auth/register", json={"email": email, "password": "testpassword123", "grade": 9, "parental_consent": True})
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "testpassword123"})
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    resp = await client.post("/api/v1/trainer/submit", headers=other, json={"task_id": NIL, "answer": "1"})
    assert resp.status_code != 429


async def test_reads_are_not_limited(client, auth_headers):
    headers, _ = auth_headers
    codes = [(await client.get("/api/v1/path", headers=headers)).status_code for _ in range(8)]
    assert 429 not in codes and set(codes) == {200}


async def test_default_limit_leaves_room_for_a_real_student():
    """Живой ученик отвечает раз в десятки секунд; 120 в минуту — запас на порядок, а не потолок «в притык»."""
    import importlib

    fresh = importlib.reload(write_limit)
    assert fresh.WRITE_LIMIT >= 100 and fresh.WRITE_WINDOW == 60
