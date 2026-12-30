"""
Чат ассистента поверх реального контракта ИИ-сервиса (docs/architecture/ai-integration.md):
контекст ученика, sources/visual_spec, безопасность ответов об ошибках.
Сам ИИ-сервис подменяется — здесь проверяем нашу сторону интеграции.
"""
import json
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.api.v1 import assistant as assistant_api
from app.core import ai_client
from app.core.config import settings
from app.core.student_context import build_student_context
from app.db.session import AsyncSessionLocal
from app.models.knowledge import KnowledgeState
from app.models.progress import Mistake
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User


async def _user(email: str) -> User:
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(User).where(User.email == email))).one()


async def _seed_weak_state_and_mistake(user: User):
    async with AsyncSessionLocal() as db:
        task = (await db.scalars(select(TrainerTask).limit(1))).first()
        db.add(KnowledgeState(user_id=user.id, subject="math", topic="Проценты", ability_score=0.2, attempts_count=4))
        db.add(KnowledgeState(user_id=user.id, subject="math", topic="Уравнения", ability_score=0.9, attempts_count=9))
        db.add(KnowledgeState(user_id=user.id, subject="math", topic="Функции", ability_score=0.1, attempts_count=1))
        attempt = TaskAttempt(id=uuid.uuid4(), user_id=user.id, task_id=task.id, submitted_answer="5", is_correct=False)
        db.add(attempt)
        await db.flush()
        db.add(Mistake(user_id=user.id, task_id=task.id, subject="math", topic=task.topic, status="open",
                       submitted_answer="5" * 100, attempt_id=attempt.id))
        await db.commit()


async def test_student_context_has_weak_topics_and_open_mistakes(client, auth_headers):
    _, email = auth_headers
    user = await _user(email)
    await _seed_weak_state_and_mistake(user)
    async with AsyncSessionLocal() as db:
        ctx = await build_student_context(db, user, "math")
    assert ctx["weak_topics"] == ["Проценты"]  # «Функции» — одна попытка, «Уравнения» — сильная
    assert len(ctx["recent_mistakes"]) == 1 and "2 + 2" in ctx["recent_mistakes"][0]
    assert "5" * 41 not in ctx["recent_mistakes"][0]  # ответ ученика обрезан


async def test_student_context_never_contains_identity(client, auth_headers):
    _, email = auth_headers
    user = await _user(email)
    await _seed_weak_state_and_mistake(user)
    async with AsyncSessionLocal() as db:
        ctx = await build_student_context(db, user, "math")
    blob = str(ctx)
    assert email not in blob and str(user.id) not in blob


async def test_chat_passes_context_and_stores_sources_and_visual(client, auth_headers, monkeypatch):
    headers, email = auth_headers
    await _seed_weak_state_and_mistake(await _user(email))
    seen = {}

    async def fake_answer(message, history, student_context=None, subtopic_id=None):
        seen.update(message=message, history=history, ctx=student_context)
        return {"answer": "Разберём $x+2=5$.", "sources": [{"kind": "knowledge", "title": "Линейные уравнения"}],
                "visual_spec": {"type": "cartesian", "elements": []}, "ai_used": True}

    monkeypatch.setattr(assistant_api, "get_chat_answer", fake_answer)
    resp = await client.post("/api/v1/assistant/chat", headers=headers,
                             json={"subject": "math", "message": "как решать?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_used"] is True and body["sources"][0]["title"] == "Линейные уравнения"
    assert body["visual_spec"]["type"] == "cartesian"
    assert seen["ctx"]["weak_topics"] == ["Проценты"]

    history = await client.get(f"/api/v1/assistant/sessions/{body['session_id']}/history", headers=headers)
    assistant_msg = history.json()[-1]
    assert assistant_msg["sources"][0]["kind"] == "knowledge" and assistant_msg["visual_spec"]["type"] == "cartesian"
    assert history.json()[0]["sources"] is None  # у сообщения ученика источников нет


async def test_mock_mode_is_marked_as_not_ai(client, auth_headers):
    headers, _ = auth_headers
    resp = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "math", "message": "привет"})
    assert resp.status_code == 200 and resp.json()["ai_used"] is False and resp.json()["sources"] == []


async def test_service_failure_does_not_leak_internals(client, auth_headers, monkeypatch):
    headers, _ = auth_headers

    async def boom(*a, **k):
        raise ai_client.AIServiceError("AI-сервис недоступен: Connection refused http://ai:8100/api/ai-tutor/chat")

    monkeypatch.setattr(assistant_api, "get_chat_answer", boom)
    resp = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "math", "message": "привет"})
    assert resp.status_code == 503
    assert "8100" not in resp.text and "ai:" not in resp.text and "Connection" not in resp.text


async def test_message_length_is_limited(client, auth_headers):
    headers, _ = auth_headers
    too_long = await client.post("/api/v1/assistant/chat", headers=headers,
                                 json={"subject": "math", "message": "а" * 2001})
    empty = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "math", "message": ""})
    assert too_long.status_code == 422 and empty.status_code == 422


# --- клиент: что именно уходит в ИИ-сервис и как разбирается ответ -----------------------


_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _patch_http(monkeypatch, handler):
    monkeypatch.setattr(ai_client.httpx, "AsyncClient",
                        lambda **kw: _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_service_url", "http://ai.test")
    monkeypatch.setattr(settings, "ai_service_token", "s3cret")


async def test_client_sends_expected_request_without_identity(monkeypatch):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["token"] = request.headers.get("x-service-token")
        captured["body"] = json.loads(request.read())
        return httpx.Response(200, json={"answer": "ok", "sources": [{"kind": "pedagogy", "title": "Карточка"}],
                                         "ai_used": True, "visual_spec": None})

    _patch_http(monkeypatch, handler)
    out = await ai_client.get_chat_answer("вопрос", [{"role": "user", "content": "a"}],
                                          {"weak_topics": ["Проценты"], "recent_mistakes": []})
    assert captured["url"] == "http://ai.test/api/ai-tutor/chat" and captured["token"] == "s3cret"
    assert "user_id" not in captured["body"] and captured["body"]["student_context"]["weak_topics"] == ["Проценты"]
    assert out["answer"] == "ok" and out["sources"] == [{"kind": "pedagogy", "title": "Карточка"}]


@pytest.mark.parametrize("raw, expected", [
    ({"id": "M-2.2.4-01", "title": "Теряет удвоенное произведение", "step": 2}, {"id": "M-2.2.4-01", "step": 2}),
    ({"id": "M-10.2.5-01", "step": 1}, {"id": "M-10.2.5-01", "step": 1}),
    (None, None), ("M-2.2.4-01", None), ({"id": "текст ученика", "step": 1}, None),
    ({"id": "M-2.2.4-01 текст ученика", "step": 1}, None), ({"id": "M-2.2.4-01", "step": "1"}, None),
])
async def test_diagnosis_reaches_the_page_only_as_code_and_step(client, auth_headers, monkeypatch, raw, expected):
    headers, _ = auth_headers
    _patch_http(monkeypatch, lambda request: httpx.Response(200, json={"answer": "ok", "diagnosis": raw}))
    out = await ai_client.get_chat_answer("a^2 + 36", [], subtopic_id="2.2.4")
    assert out["diagnosis"] == expected

    async def answer(*a, **k):
        return out

    monkeypatch.setattr(assistant_api, "get_chat_answer", answer)
    resp = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "math", "message": "a^2 + 36"})
    assert resp.status_code == 200 and resp.json()["diagnosis"] == expected


@pytest.mark.parametrize("status", [401, 502, 503])
async def test_client_maps_http_errors_to_service_error(monkeypatch, status):
    _patch_http(monkeypatch, lambda request: httpx.Response(status, json={"detail": "x"}))
    with pytest.raises(ai_client.AIServiceError):
        await ai_client.get_chat_answer("вопрос", [])


async def test_chat_waits_with_its_own_timeout(monkeypatch):
    """Первый вопрос (загрузка модели поиска + генерация) не укладывался в общие 20 с — у чата свой таймаут."""
    seen = {}

    def client(**kw):
        seen["timeout"] = kw.get("timeout")
        return _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"answer": "ok"})), **kw)

    _patch_http(monkeypatch, lambda request: httpx.Response(200))
    monkeypatch.setattr(ai_client.httpx, "AsyncClient", client)
    monkeypatch.setattr(settings, "ai_chat_timeout_seconds", 60)
    monkeypatch.setattr(settings, "ai_service_timeout_seconds", 20)
    await ai_client.get_chat_answer("вопрос", [])
    assert seen["timeout"] == 60


async def test_client_rejects_empty_answer_and_non_json(monkeypatch):
    _patch_http(monkeypatch, lambda request: httpx.Response(200, json={"answer": "  "}))
    with pytest.raises(ai_client.AIServiceError):
        await ai_client.get_chat_answer("вопрос", [])
    _patch_http(monkeypatch, lambda request: httpx.Response(200, text="<html>proxy</html>"))
    with pytest.raises(ai_client.AIServiceError):
        await ai_client.get_chat_answer("вопрос", [])


def test_visual_spec_is_sanitized():
    ok = {"type": "figure", "points": {"A": [0, 0]}}
    assert ai_client.sanitize_visual_spec(ok) == ok
    assert ai_client.sanitize_visual_spec({"type": "script", "x": 1}) is None
    assert ai_client.sanitize_visual_spec("<script>") is None
    assert ai_client.sanitize_visual_spec(None) is None
    assert ai_client.sanitize_visual_spec({"type": "cartesian", "blob": "x" * 30_000}) is None


async def test_chosen_subtopic_reaches_the_tutor_and_unknown_is_rejected(client, auth_headers, monkeypatch):
    headers, _ = auth_headers
    seen = {}

    async def fake_answer(message, history, student_context=None, subtopic_id=None):
        seen["subtopic_id"] = subtopic_id
        return {"answer": "ок", "sources": [], "visual_spec": None, "ai_used": False}

    monkeypatch.setattr(assistant_api, "get_chat_answer", fake_answer)
    ok = await client.post("/api/v1/assistant/chat", headers=headers,
                           json={"subject": "math", "message": "Объясни тему", "subtopic_id": "3.1.1"})
    assert ok.status_code == 200 and seen["subtopic_id"] == "3.1.1"
    bad = await client.post("/api/v1/assistant/chat", headers=headers,
                            json={"subject": "math", "message": "x", "subtopic_id": "99.9.9"})
    assert bad.status_code == 422


async def test_context_endpoint_shows_exactly_what_the_model_gets(client, auth_headers):
    headers, email = auth_headers
    await _seed_weak_state_and_mistake(await _user(email))
    ctx = (await client.get("/api/v1/assistant/context", headers=headers)).json()
    assert ctx["weak_topics"] == ["Проценты"] and ctx["recent_mistakes"]
    assert email not in str(ctx)
