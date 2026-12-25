"""«Кабинет учителя» (app/api/v1/classes.py): права доступа, вступление по коду, сводки без лишних данных."""
import asyncio
import uuid
from datetime import datetime

import pytest_asyncio
from sqlalchemy import delete, func, select

import app.db.session as db_session
from app.content import oge_import
from app.models.classroom import ClassMember
from app.models.trainer import OgeContext, TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"


@pytest_asyncio.fixture(autouse=True)
async def oge_bank(_setup_database):
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)


async def _drop_bank():
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source == "oge"))
        await db.execute(delete(OgeContext))
        await db.commit()


def teardown_module():
    asyncio.get_event_loop().run_until_complete(_drop_bank())


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def make_class(client):
    teacher = await login(client, "teacher@example.com")
    c = (await client.post("/api/v1/classes", headers=teacher, json={"name": "9А"})).json()
    return teacher, c


async def test_only_the_owner_sees_the_class(client):
    teacher, c = await make_class(client)
    assert len(c["code"]) == 8
    other = await login(client, "other-teacher@example.com")
    assert (await client.get(f"/api/v1/classes/{c['id']}", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/classes/{c['id']}/assignments", headers=other, json={})).status_code == 404
    assert (await client.delete(f"/api/v1/classes/{c['id']}", headers=other)).status_code == 404
    mine = (await client.get("/api/v1/classes", headers=teacher)).json()
    assert mine["owned"][0]["code"] == c["code"] and mine["joined"] == []


async def test_join_by_code_and_teacher_sees_only_aggregates(client):
    teacher, c = await make_class(client)
    student = await login(client, "student-a@example.com")
    joined = await client.post("/api/v1/classes/join", headers=student, json={"code": c["code"].lower(), "display_name": "Аня К."})
    assert joined.status_code == 200 and joined.json().get("code") is None   # код класса ученику не отдаём
    assert (await client.post("/api/v1/classes/join", headers=student,
                              json={"code": c["code"], "display_name": "Аня"})).status_code == 409
    assert (await client.post("/api/v1/classes/join", headers=teacher,
                              json={"code": c["code"], "display_name": "Я"})).status_code == 422
    assert (await client.post("/api/v1/classes/join", headers=student,
                              json={"code": "ZZZZZZZZ", "display_name": "Аня"})).status_code == 404

    async with db_session.AsyncSessionLocal() as db:
        t9 = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == 9).limit(1))
    await client.post("/api/v1/oge/answer", headers=student, json={"task_id": str(t9.id), "answer": t9.correct_answer})
    await client.post("/api/v1/oge/answer", headers=student, json={"task_id": str(t9.id), "answer": "-99999"})

    detail = await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)
    body = detail.json()
    assert "student-a@example.com" not in detail.text                     # почту учитель не видит
    row = body["students"][0]
    assert row["name"] == "Аня К." and row["numbers"]["9"] == 0.5 and row["numbers"]["10"] is None
    assert body["average"]["9"] == 0.5 and row["last_active"]
    assert "answer" not in str(row["numbers"])                           # только доли, не ответы


async def test_student_leaves_and_teacher_removes(client):
    teacher, c = await make_class(client)
    a = await login(client, "leave-a@example.com")
    b = await login(client, "leave-b@example.com")
    joined = (await client.post("/api/v1/classes/join", headers=a, json={"code": c["code"], "display_name": "A"})).json()
    await client.post("/api/v1/classes/join", headers=b, json={"code": c["code"], "display_name": "B"})
    assert (await client.delete(f"/api/v1/classes/{joined['id']}/membership", headers=a)).status_code == 204
    detail = (await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)).json()
    assert [s["name"] for s in detail["students"]] == ["B"]
    b_id = detail["students"][0]["user_id"]
    assert (await client.delete(f"/api/v1/classes/{c['id']}/members/{b_id}", headers=teacher)).status_code == 204
    assert (await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)).json()["students"] == []


async def test_new_code_invalidates_the_old_one(client):
    teacher, c = await make_class(client)
    fresh = (await client.post(f"/api/v1/classes/{c['id']}/code", headers=teacher)).json()
    assert fresh["code"] != c["code"]
    student = await login(client, "code-student@example.com")
    assert (await client.post("/api/v1/classes/join", headers=student, json={"code": c["code"], "display_name": "X"})).status_code == 404
    assert (await client.post("/api/v1/classes/join", headers=student, json={"code": fresh["code"], "display_name": "X"})).status_code == 200


async def test_assignment_shows_best_variant_result_after_it_was_given(client):
    teacher, c = await make_class(client)
    student = await login(client, "assign-student@example.com")
    await client.post("/api/v1/classes/join", headers=student, json={"code": c["code"], "display_name": "Петя"})
    a = (await client.post(f"/api/v1/classes/{c['id']}/assignments", headers=teacher,
                           json={"title": "Вариант к пятнице", "due_date": "2026-10-17"})).json()
    mine = (await client.get("/api/v1/classes", headers=student)).json()
    assert mine["assignments"][0]["title"] == "Вариант к пятнице" and mine["assignments"][0]["points"] is None

    v = (await client.post("/api/v1/oge/variants", headers=student)).json()
    t9 = next(t for t in v["tasks"] if t["number"] == 9)
    async with db_session.AsyncSessionLocal() as db:
        right = (await db.get(TrainerTask, uuid.UUID(t9["id"]))).correct_answer
    await client.post("/api/v1/oge/answer", headers=student, json={"task_id": t9["id"], "answer": right, "variant_id": v["id"]})
    mine = (await client.get("/api/v1/classes", headers=student)).json()
    assert mine["assignments"][0]["points"] == 1 and mine["assignments"][0]["max_points"] == 31
    detail = (await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)).json()
    assert detail["students"][0]["assignments"][a["id"]] == 1

    # верный ответ после просмотра решения балл не поднимает — ни у ученика, ни у учителя
    t10 = next(t for t in v["tasks"] if t["number"] == 10)
    async with db_session.AsyncSessionLocal() as db:
        right = (await db.get(TrainerTask, uuid.UUID(t10["id"]))).correct_answer
    body = {"task_id": t10["id"], "variant_id": v["id"]}
    await client.post("/api/v1/oge/answer", headers=student, json={**body, "answer": "-99999"})
    assert (await client.post(f"/api/v1/oge/variants/{v['id']}/solution", headers=student, json={"number": 10})).status_code == 200
    await client.post("/api/v1/oge/answer", headers=student, json={**body, "answer": right})
    detail = (await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)).json()
    assert detail["students"][0]["assignments"][a["id"]] == 1


async def test_memberships_disappear_with_the_student_and_the_class(client):
    teacher, c = await make_class(client)
    student = await login(client, "gone-student@example.com")
    await client.post("/api/v1/classes/join", headers=student, json={"code": c["code"], "display_name": "Z"})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "gone-student@example.com"))
        await db.delete(user)
        await db.commit()
        assert await db.scalar(select(func.count()).select_from(ClassMember)) == 0
    other = await login(client, "stay-student@example.com")
    await client.post("/api/v1/classes/join", headers=other, json={"code": c["code"], "display_name": "Y"})
    assert (await client.delete(f"/api/v1/classes/{c['id']}", headers=teacher)).status_code == 204
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(ClassMember)) == 0


async def test_class_challenge_shared_goal_without_ranking(client):
    """Классный челлендж (growth-features R7): общий счёт верных ответов, ученик видит только свой вклад."""
    teacher, c = await make_class(client)
    anya = await login(client, "anya@example.com")
    boris = await login(client, "boris@example.com")
    for h, name in ((anya, "Аня"), (boris, "Борис")):
        await client.post("/api/v1/classes/join", headers=h, json={"code": c["code"], "display_name": name})

    assert (await client.post(f"/api/v1/classes/{c['id']}/challenge", headers=anya, json={"goal": 20})).status_code == 404
    assert (await client.post(f"/api/v1/classes/{c['id']}/challenge", headers=teacher, json={"goal": 5})).status_code == 422
    ch = (await client.post(f"/api/v1/classes/{c['id']}/challenge", headers=teacher, json={"goal": 20})).json()
    assert ch["done"] == 0 and ch["active"]
    assert (await client.post(f"/api/v1/classes/{c['id']}/challenge", headers=teacher, json={"goal": 30})).status_code == 409

    async with db_session.AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).limit(1))
        later = datetime.fromisoformat(ch["starts_at"])        # в начале челленджа (счёт идёт до «сейчас»)
        for email, oks in (("anya@example.com", (True, True, True, False)), ("boris@example.com", (True,)),
                           ("teacher@example.com", (True, True))):          # учитель не в классе — не считается
            u = await db.scalar(select(User).where(User.email == email))
            for ok in oks:
                db.add(TaskAttempt(user_id=u.id, task_id=task.id, submitted_answer="1", is_correct=ok, created_at=later))
        await db.commit()

    detail = (await client.get(f"/api/v1/classes/{c['id']}", headers=teacher)).json()
    assert detail["challenge"]["done"] == 4 and detail["challenge"]["mine"] is None
    mine = (await client.get("/api/v1/classes", headers=anya)).json()["challenges"]
    assert [(x["class_name"], x["done"], x["goal"], x["mine"]) for x in mine] == [("9А", 4, 20, 3)]
    assert "students" not in mine[0]                                            # без списка «кто сколько»

    assert (await client.delete(f"/api/v1/classes/{c['id']}/challenge", headers=teacher)).status_code == 204
    assert (await client.get("/api/v1/classes", headers=anya)).json()["challenges"] == []
