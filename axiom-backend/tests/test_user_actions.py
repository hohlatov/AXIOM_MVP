"""Журнал действий учеников (docs/security/user-action-log.md): что пишет сервер и кто это видит."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

import app.db.session as db_session
from app.core.action_log import purge_old_actions
from app.core.config import settings
from app.models.analytics import UserAction
from app.models.assistant import ChatMessage, ChatSession
from app.models.practice import PracticeAttempt
from app.models.session import LearningSession
from app.models.staff import AdminAuditLog, StaffRole
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def user_id(email):
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == email))


async def actions():
    async with db_session.AsyncSessionLocal() as db:
        return (await db.scalars(select(UserAction).order_by(UserAction.created_at))).all()


async def test_state_changing_requests_of_signed_in_user_are_logged(client):
    pupil = await login(client, "pupil@school.ru")
    pause = uuid.uuid4()
    await client.delete(f"/api/v1/progress/rhythm/pauses/{pause}", headers=pupil)          # 404, но действие было
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "unclear", "message": "секрет 123"})
    await client.get("/api/v1/auth/me", headers=pupil)                                      # чтение — не пишем
    await client.post("/api/v1/events", headers=pupil, json={"event_name": "page_viewed", "anonymous_id": "a",
                                                             "occurred_at": datetime.now(timezone.utc).isoformat()})
    rows = await actions()
    assert [(r.method, r.route, r.status) for r in rows] == [
        ("DELETE", "/api/v1/progress/rhythm/pauses/{pause_id}", 404),
        ("POST", "/api/v1/feedback", 201),
    ]
    # отказ сервера — с причиной из его ответа: по ней разбирают ошибки
    assert rows[0].params == {"pause_id": str(pause), "error": "Пауза не найдена"}
    assert rows[0].user_id == await user_id("pupil@school.ru")
    assert "секрет" not in str([r.params for r in rows])                                   # тела запроса в журнале нет


async def test_anonymous_requests_are_not_logged(client):
    await client.post("/api/v1/auth/login", json={"email": "nobody@school.ru", "password": "wrongpassword1"})
    await client.post("/api/v1/feedback", json={"category": "unclear"})
    assert await actions() == []


async def test_old_actions_are_purged(client):
    await login(client, "pupil@school.ru")
    uid = await user_id("pupil@school.ru")
    now = datetime.now(timezone.utc)
    async with db_session.AsyncSessionLocal() as db:
        for days in (settings.user_actions_retention_days + 1, 1):
            db.add(UserAction(user_id=uid, method="POST", route="/api/v1/feedback", params={}, status=201, duration_ms=5,
                              created_at=now - timedelta(days=days)))
        await db.commit()
    assert await purge_old_actions(now) == 1
    assert len(await actions()) == 1


async def _setup(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valeria@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    uid = await user_id("pupil@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        db.add(StaffRole(user_id=await user_id("valeria@axiom-mvp.ru"), role="team"))
        db.add(PracticeAttempt(user_id=uid, number=6, branch="", task_id="kb:t1", difficulty=1, answer="-6; 0",
                               assessment="incorrect", assisted=True))
        chat = ChatSession(user_id=uid, subject="math")
        db.add(chat)
        await db.flush()
        db.add(ChatMessage(session_id=chat.id, role="user", content="как решать уравнения, личный вопрос"))
        db.add(UserAction(user_id=uid, method="POST", route="/api/v1/assistant/chat", params={}, status=200, duration_ms=900))
        await db.commit()
    await client.post("/api/v1/feedback", headers=pupil, json={"category": "unclear"})
    await client.post("/api/v1/events", headers=pupil, json={"event_name": "page_viewed", "anonymous_id": "a",
                                                             "page": "/practice", "occurred_at": datetime.now(timezone.utc).isoformat()})
    return owner, team, pupil, uid


async def test_only_owner_sees_actions(client, monkeypatch):
    owner, team, pupil, _ = await _setup(client, monkeypatch)
    for headers in (team, pupil):
        assert (await client.get("/api/v1/admin/actions", headers=headers)).status_code == 404
        assert (await client.get("/api/v1/admin/actions/export.csv", headers=headers)).status_code == 404
    assert (await client.get("/api/v1/admin/actions", headers=owner)).status_code == 200


async def test_timeline_merges_sources_without_chat_text_and_is_audited(client, monkeypatch):
    owner, _, _, uid = await _setup(client, monkeypatch)
    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}", headers=owner)).json()
    kinds = {e["kind"] for e in feed}
    assert kinds == {"action", "event", "practice", "assistant"}
    practice = next(e for e in feed if e["kind"] == "practice")
    assert practice["title"] == "Практика №6" and "«-6; 0» — неверно, после подсказки" in practice["details"]
    assistant = next(e for e in feed if e["kind"] == "assistant")
    assert "личный вопрос" not in str(feed) and "символов" in assistant["details"]
    titles = [e["title"] for e in feed if e["kind"] == "action"]
    assert "Сообщение команде" in titles and "Вопрос ассистенту" not in titles   # чат уже виден отдельной строкой
    assert {e["user"] for e in feed} == {"p***@school.ru"}
    only_actions = (await client.get(f"/api/v1/admin/actions?user_id={uid}&kind=action", headers=owner)).json()
    assert "Вопрос ассистенту" in [e["title"] for e in only_actions]
    async with db_session.AsyncSessionLocal() as db:
        log = (await db.scalars(select(AdminAuditLog).where(AdminAuditLog.action == "actions.view"))).all()
    assert len(log) == 2 and log[0].target_id == str(uid)


async def test_csv_export_and_user_data_export_include_actions(client, monkeypatch):
    owner, _, _, uid = await _setup(client, monkeypatch)
    resp = await client.get(f"/api/v1/admin/actions/export.csv?user_id={uid}", headers=owner)
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    text = resp.text
    assert text.startswith("﻿Когда (UTC);Ученик") and "Практика №6" in text and "личный вопрос" not in text
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(AdminAuditLog).where(AdminAuditLog.action == "actions.export"))
    data = (await client.get(f"/api/v1/admin/users/{uid}/export", headers=owner)).json()
    assert data["practice_attempts"][0]["answer"] == "-6; 0"
    assert {a["route"] for a in data["user_actions"]} >= {"/api/v1/feedback", "/api/v1/assistant/chat"}


# --- Читаемая лента: что ввёл ученик, в каком задании, что ответил сервер ------------------------------------------

async def _owner_and_pupil(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    return owner, pupil, await user_id("pupil@school.ru")


async def test_answers_show_task_answer_reference_and_verdict(client, monkeypatch):
    owner, pupil, uid = await _owner_and_pupil(client, monkeypatch)
    task = (await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=pupil)).json()
    right = "4" if "2 + 2" in task["question"] else "6"
    await client.post("/api/v1/trainer/submit", headers=pupil, json={"task_id": task["id"], "answer": "99"})
    await client.post("/api/v1/trainer/submit", headers=pupil, json={"task_id": task["id"], "answer": f"x = {right}"})

    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}", headers=owner)).json()
    answers = [e for e in feed if e["kind"] == "answer"]
    assert [e["title"] for e in answers] == ["Тренажёр · Тест", "Тренажёр · Тест"]
    assert answers[0]["details"] == f"«{task['question']}» · ответ «x = {right}» · эталон «{right}» · верно"
    assert answers[1]["details"].endswith("ответ «99» · эталон «" + right + "» · неверно")
    # принятый ответ виден строкой ответа — без дубля «Ответ: тренажёр · код 200»
    assert not [e for e in feed if e["kind"] == "action" and "тренажёр" in e["title"].lower()]


async def test_rejected_answer_keeps_what_was_typed_and_why(client, monkeypatch):
    owner, pupil, uid = await _owner_and_pupil(client, monkeypatch)
    task = (await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=pupil)).json()
    r = await client.post("/api/v1/trainer/submit", headers=pupil, json={"task_id": task["id"], "answer": "4 6"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "answer_ambiguous"   # клиент получил ответ как был

    row = (await actions())[-1]
    assert row.status == 422 and row.params["answer"] == "4 6" and "можно понять" in row.params["error"]
    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}", headers=owner)).json()
    rejected = next(e for e in feed if e["title"].startswith("Ответ не принят"))
    assert rejected["title"] == "Ответ не принят · тренажёр"
    assert rejected["details"].startswith("ввёл «4 6» · ответ не принят (код 422): Запись «4 6» можно понять")


async def test_unhandled_error_is_logged_as_500(client, monkeypatch):
    from app.api.v1 import trainer as trainer_api
    _, pupil, _ = await _owner_and_pupil(client, monkeypatch)
    task = (await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=pupil)).json()

    async def broken(*args, **kwargs):
        raise RuntimeError("сломалось")
    monkeypatch.setattr(trainer_api, "record_answer", broken)
    try:
        resp = await client.post("/api/v1/trainer/submit", headers=pupil, json={"task_id": task["id"], "answer": "7"})
        assert resp.status_code == 500
    except RuntimeError:
        pass        # тестовый клиент пробрасывает необработанную ошибку — в проде её отдаст ServerErrorMiddleware
    row = (await actions())[-1]
    assert (row.route, row.status, row.params["answer"]) == ("/api/v1/trainer/submit", 500, "7")
    assert row.params["error"] == "необработанная ошибка сервера: RuntimeError"


async def test_placement_answers_come_from_her_session(client, monkeypatch):
    owner, _, uid = await _owner_and_pupil(client, monkeypatch)
    now = datetime.now(timezone.utc)
    async with db_session.AsyncSessionLocal() as db:
        db.add(LearningSession(user_id=uid, subject="math", mode="placement", status="active", plan={
            "engine": "oge", "answers": [
                {"question_id": "oge:t9", "answer": "-1,75", "typed": "x = -1,75", "number": 9, "at": now.isoformat()},
                {"question_id": "probe:c13", "answer": "", "typed": "", "number": 13, "at": now.isoformat()}]}))
        await db.commit()
    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}&kind=answer", headers=owner)).json()
    assert {(e["title"], e["details"]) for e in feed} == {
        ("Входная проверка · №9", "ответ «x = -1,75» · задание ОГЭ · проверке ушло «-1,75» · вердикт — в итоге проверки"),
        ("Входная проверка · №13", "«не знаю» · лёгкое задание-проба · вердикт — в итоге проверки"),
    }


def test_event_and_page_titles_are_human():
    from app.core import action_titles as T
    assert T.event_line("page_viewed", "/practice/9", {}) == ("Открыл страницу «Практика»", "/practice/9")
    assert T.event_line("task_failed", None, {"task_id": "x", "source": "practice", "number": 9, "assisted": True}) == (
        "Неверный ответ", "практика · №9 · после подсказки")
    assert T.event_line("brand_new_event", None, {"a": 1}) == ("brand_new_event", "a: 1")
    assert T.status_text(503) == "проверка временно недоступна"
    snippet = T.task_snippet("Найдите значение " + "$\\frac{1}{2}+\\frac{1}{3}$" * 6, limit=40)
    assert snippet.count("$") % 2 == 0 and snippet.endswith("…")
