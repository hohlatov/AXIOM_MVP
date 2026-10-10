"""Дневной бюджет платных вызовов модели (app/core/ai_budget.py): лимит на ученика, общий лимит, возврат билета,
отказ без Redis; подключение к ассистенту. Проверка части 2 ОГЭ — в tests/test_oge.py (там импортирован банк)."""
import uuid

import app.api.v1.assistant as assistant_api
from app.core import ai_budget, ai_client
from app.core.config import settings

PASSWORD = "testpassword123"


async def test_user_limit_then_refund(monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit_oge_grade_per_user", 2)
    me, other = uuid.uuid4(), uuid.uuid4()
    assert await ai_budget.take("oge_grade", me) == (None, 1)
    assert await ai_budget.take("oge_grade", me) == (None, 2)
    assert await ai_budget.take("oge_grade", me) == ("user", 2)     # отказ не съедает счётчик
    assert await ai_budget.take("oge_grade", other) == (None, 1)    # лимит — на каждого ученика свой
    assert await ai_budget.take("chat", me) == (None, 1)            # и на каждый вид вызова свой

    await ai_budget.refund("oge_grade", me)                          # вызов не состоялся — билет вернулся
    assert await ai_budget.take("oge_grade", me) == (None, 2)
    today = (await ai_budget.usage(1))[0]
    assert today["all"] == 4 and today["oge_grade"] == 3 and today["chat"] == 1


async def test_global_limit_caps_everyone(monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit_global", 3)
    for _ in range(3):
        assert (await ai_budget.take("chat", uuid.uuid4()))[0] is None
    assert (await ai_budget.take("chat", uuid.uuid4()))[0] == "global"
    assert (await ai_budget.usage(1))[0]["all"] == 3


async def test_without_redis_paid_calls_are_denied(monkeypatch):
    class Down:
        async def incr(self, key):
            raise ConnectionError("redis down")

    monkeypatch.setattr(ai_budget, "get_redis", lambda: Down())
    assert await ai_budget.take("chat", uuid.uuid4()) == ("unavailable", 0)


async def _login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_assistant_daily_limit_and_refunds(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_chat_per_user", 2)
    calls = []

    async def answer(message, history, student_context=None, subtopic_id=None):
        calls.append(message)
        return {"answer": "ок", "sources": [], "visual_spec": None, "ai_used": message != "без модели"}

    async def boom(*a, **k):
        raise ai_client.AIServiceError("down")

    headers = await _login(client, "budget-chat@example.com")
    ask = lambda text: client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "math", "message": text})

    monkeypatch.setattr(assistant_api, "get_chat_answer", boom)
    assert (await ask("упало")).status_code == 503                 # ошибка сервиса — билет возвращён
    monkeypatch.setattr(assistant_api, "get_chat_answer", answer)
    assert (await ask("без модели")).status_code == 200            # ответ без модели — тоже не считается
    assert (await ask("раз")).status_code == 200
    assert (await ask("два")).status_code == 200
    limited = await ask("три")
    assert limited.status_code == 429 and "лимит" in limited.json()["detail"]
    assert calls == ["без модели", "раз", "два"]                    # третий вопрос модель не видела


async def test_assistant_in_mock_mode_spends_nothing(client):
    headers = await _login(client, "budget-mock@example.com")
    assert (await client.post("/api/v1/assistant/chat", headers=headers,
                              json={"subject": "math", "message": "привет"})).status_code == 200
    assert (await ai_budget.usage(1))[0]["all"] == 0
