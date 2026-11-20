"""Эксперимент на двух группах (docs/product/experiment-groups.md): распределение и что скрыто от контрольной."""
from collections import Counter

from sqlalchemy import select, update

import app.db.session as db_session
from app.core.config import settings
from app.core.experiment import strip_help
from app.models.staff import AdminAuditLog
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def set_group(email, group):
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == email).values(experiment_group=group))
        await db.commit()


async def test_without_experiment_everyone_gets_full(client):
    await login(client, "pupil@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == "pupil@school.ru"))
    assert u.experiment_group == "full" and u.experiment_assigned_at is None


async def test_new_students_are_split_evenly_owner_is_not_in_the_experiment(client, monkeypatch):
    monkeypatch.setattr(settings, "experiment_enabled", True)
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    await login(client, "owner@axiom-mvp.ru")
    for i in range(6):
        await login(client, f"pupil{i}@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        rows = (await db.execute(select(User.email, User.experiment_group, User.experiment_assigned_at))).all()
    owner = next(r for r in rows if r.email == "owner@axiom-mvp.ru")
    assert owner.experiment_group == "full" and owner.experiment_assigned_at is None
    assert Counter(r.experiment_group for r in rows if r.email != owner.email) == {"full": 3, "control": 3}


async def test_control_group_has_no_assistant_and_no_explanations(client):
    pupil = await login(client, "pupil@school.ru")
    await set_group("pupil@school.ru", "control")
    assert (await client.get("/api/v1/auth/me", headers=pupil)).json()["experiment_group"] == "control"
    assert (await client.get("/api/v1/assistant/context?subject=math", headers=pupil)).status_code == 404
    assert (await client.post("/api/v1/assistant/chat", headers=pupil,
                              json={"message": "как решать?", "subject": "math"})).status_code == 404

    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=pupil)).json()
    result = (await client.post("/api/v1/trainer/submit", json={"task_id": task["id"], "answer": "-99999"},
                                headers=pupil)).json()
    assert result["is_correct"] is False                                   # «верно/неверно» остаётся
    assert result["correct_answer"] == "" and result["explanation"] == "" and result["error_hint"] in (None, "")


async def test_full_group_keeps_help(client):
    pupil = await login(client, "pupil@school.ru")
    await set_group("pupil@school.ru", "full")
    assert (await client.get("/api/v1/assistant/context?subject=math", headers=pupil)).status_code == 200
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=pupil)).json()
    result = (await client.post("/api/v1/trainer/submit", json={"task_id": task["id"], "answer": "-99999"},
                                headers=pupil)).json()
    assert result["correct_answer"] and result["explanation"]


def test_strip_help_keeps_shape_and_other_fields():
    data = {"is_correct": False, "correct_answer": "5", "explanation": "потому что", "lesson": {"steps": ["a"]},
            "recommendations": [{"topic": "Дроби", "reason": "слабая тема"}], "issues": ["нет вывода"],
            "progress": {"percent": 40, "hint": "подсказка"}, "steps": [{"id": "s1"}]}
    assert strip_help(data) == {"is_correct": False, "correct_answer": "", "explanation": "", "lesson": None,
                                "recommendations": [], "issues": [], "progress": {"percent": 40, "hint": ""},
                                "steps": [{"id": "s1"}]}


async def test_owner_changes_group_with_audit(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    pupil = await login(client, "pupil@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        uid = await db.scalar(select(User.id).where(User.email == "pupil@school.ru"))
    assert (await client.post(f"/api/v1/admin/users/{uid}/group", json={"group": "control"}, headers=pupil)).status_code == 404
    assert (await client.post(f"/api/v1/admin/users/{uid}/group", json={"group": "control"}, headers=owner)).status_code == 204
    card = (await client.get(f"/api/v1/admin/users/{uid}", headers=owner)).json()
    assert card["experiment_group"] == "control"
    async with db_session.AsyncSessionLocal() as db:
        entry = await db.scalar(select(AdminAuditLog).where(AdminAuditLog.action == "users.group"))
    assert entry.details["to"] == "control"


async def test_owner_starts_and_stops_experiment_from_admin(client, monkeypatch):
    monkeypatch.setattr(settings, "experiment_enabled", False)   # тумблер меняет общий settings — вернуть после теста
    monkeypatch.setattr(settings, "admin_emails", "owner@axiom-mvp.ru")
    owner = await login(client, "owner@axiom-mvp.ru")
    team = await login(client, "valeria@axiom-mvp.ru")
    async with db_session.AsyncSessionLocal() as db:
        from app.models.staff import StaffRole
        db.add(StaffRole(user_id=await db.scalar(select(User.id).where(User.email == "valeria@axiom-mvp.ru")), role="team"))
        await db.commit()
    for headers in (team, await login(client, "early@school.ru")):
        assert (await client.post("/api/v1/admin/experiment", json={"enabled": True}, headers=headers)).status_code == 404
        assert (await client.get("/api/v1/admin/experiment", headers=headers)).status_code == 404

    assert (await client.post("/api/v1/admin/experiment", json={"enabled": True}, headers=owner)).status_code == 204
    state = (await client.get("/api/v1/admin/experiment", headers=owner)).json()
    assert state["enabled"] is True and state["changed_by"] == "owner@axiom-mvp.ru" and state["changed_at"]
    for i in range(4):
        await login(client, f"pupil{i}@school.ru")
    state = (await client.get("/api/v1/admin/experiment", headers=owner)).json()
    assert state["groups"]["full"]["assigned"] == 2 and state["groups"]["control"]["assigned"] == 2
    people = (await client.get("/api/v1/admin/experiment/participants", headers=owner)).json()
    assert len(people) == 4 and "early@school.ru" not in {p["email"] for p in people}   # до старта — не участник
    everyone = (await client.get("/api/v1/admin/experiment/participants?only_assigned=false", headers=owner)).json()
    assert "early@school.ru" in {p["email"] for p in everyone}

    assert (await client.post("/api/v1/admin/experiment", json={"enabled": False}, headers=owner)).status_code == 204
    await login(client, "late@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        late = await db.scalar(select(User).where(User.email == "late@school.ru"))
        actions = [a for (a,) in (await db.execute(select(AdminAuditLog.action).order_by(AdminAuditLog.created_at))).all()]
    assert late.experiment_group == "full" and late.experiment_assigned_at is None
    assert actions.count("experiment.start") == 1 and actions.count("experiment.stop") == 1
