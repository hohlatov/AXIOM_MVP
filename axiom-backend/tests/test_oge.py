"""«Варианты ОГЭ» (docs/architecture/valentina-ui-migration.md, фаза 1): банк Валентины в нашей БД, вариант части 1,
тренировка по номерам, проверка ответов. Банк импортируется целиком один раз на модуль и удаляется после него,
чтобы задания ОГЭ не влияли на тесты других модулей."""
import asyncio
import json
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select

import app.db.session as db_session
from app.content import oge_import
from app.core.answer_check import task_answer_matches
from app.core.config import settings
from app.models.trainer import OgeContext, TrainerTask

PASSWORD = "testpassword123"
BANK = oge_import.load_bank()


@pytest_asyncio.fixture(autouse=True)
async def oge_bank(_setup_database):
    """Импорт идемпотентен: первый тест загружает банк, остальные только сверяют версии. Фикстура функциональная:
    в pytest-asyncio 0.23 асинхронная фикстура модуля живёт в своём цикле событий, а не в общем цикле сессии."""
    async with db_session.AsyncSessionLocal() as db:
        await oge_import.import_oge(db)


async def _drop_bank():
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source == "oge"))
        await db.execute(delete(OgeContext))
        await db.commit()


def teardown_module():
    """Банк ОГЭ не должен оставаться для других модулей: у его заданий есть темы пути («Уравнения», «Прогрессии»)."""
    # Общий цикл сессии (conftest.event_loop), а не asyncio.run: тот сбросил бы текущий цикл для следующих модулей.
    asyncio.get_event_loop().run_until_complete(_drop_bank())


async def login(client, email="oge@example.com"):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def oge_task(number: int) -> TrainerTask:
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == number)
                               .order_by(TrainerTask.external_id).limit(1))


# --- Банк и проверка ответов (без HTTP) ----------------------------------------------------------------------------

def test_every_bank_answer_is_accepted_and_a_wrong_one_is_not():
    for t in BANK["tasks"]:
        assert task_answer_matches(t["answer"], t["answer"], t["options"]), (t["oge_number"], t["answer"])
        assert not task_answer_matches("-99999", t["answer"], t["options"]), (t["oge_number"], t["answer"])


def test_option_tasks_accept_number_and_text_of_the_right_option_only():
    checked = 0
    for t in (x for x in BANK["tasks"] if x["options"]):
        right = [i for i, o in enumerate(t["options"], 1) if task_answer_matches(str(i), t["answer"], t["options"])]
        assert len(right) == 1, (t["oge_number"], t["answer"], t["options"])   # ровно один верный вариант
        i = right[0]
        assert task_answer_matches(t["options"][i - 1], t["answer"], t["options"])   # и его текст тоже засчитан
        wrong = 1 if i != 1 else 2
        assert not task_answer_matches(str(wrong), t["answer"], t["options"])
        checked += 1
    assert checked == sum(1 for x in BANK["tasks"] if x["options"]) > 100


def test_bank_has_every_number_of_part_one_and_complete_blocks():
    numbers = {t["oge_number"] for t in BANK["tasks"]}
    assert numbers == set(range(1, 20))
    assert sum(c["complete"] for c in BANK["contexts"]) >= 1


async def test_import_is_idempotent():
    async with db_session.AsyncSessionLocal() as db:
        stats = await oge_import.import_oge(db)
        count = await db.scalar(select(func.count()).select_from(TrainerTask).where(TrainerTask.source == "oge"))
    assert stats["added"] == 0 and stats["updated"] == 0
    assert count == len(BANK["tasks"])


# --- Изоляция от пути и практики -----------------------------------------------------------------------------------

async def test_oge_tasks_never_appear_in_free_practice(client):
    headers = await login(client)
    for _ in range(15):
        task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
        async with db_session.AsyncSessionLocal() as db:
            assert (await db.get(TrainerTask, uuid.UUID(task["id"]))).source != "oge"


# --- Каталог и тренировка по номерам -------------------------------------------------------------------------------

async def test_catalog_lists_part_one_with_counts(client):
    headers = await login(client)
    cat = (await client.get("/api/v1/oge/catalog", headers=headers)).json()
    assert [n["number"] for n in cat["numbers"]] == list(range(1, 20))
    expected = {n: sum(1 for t in BANK["tasks"] if t["oge_number"] == n) for n in range(1, 20)}
    assert {n["number"]: n["count"] for n in cat["numbers"]} == expected
    assert cat["part2_available"] is False


async def test_tasks_by_number_hide_answers(client):
    headers = await login(client)
    resp = await client.get("/api/v1/oge/numbers/13", headers=headers)
    assert resp.status_code == 200
    tasks = resp.json()["tasks"]
    assert len(tasks) == sum(1 for t in BANK["tasks"] if t["oge_number"] == 13)
    text = resp.text
    assert "correct_answer" not in text and "explanation" not in text
    assert all(t["answer_format"] for t in tasks)          # №13: подсказка формата записи интервала
    assert any(t["visual"] for t in tasks)                 # координатная прямая


@pytest.mark.parametrize("number", [3, 20, 25, 0])
async def test_numbers_outside_6_19_are_rejected(client, number):
    headers = await login(client)
    assert (await client.get(f"/api/v1/oge/numbers/{number}", headers=headers)).status_code == 422


async def test_blocks_carry_context_and_tasks(client):
    headers = await login(client)
    blocks = (await client.get("/api/v1/oge/blocks", headers=headers)).json()
    assert len(blocks) == len(BANK["contexts"])
    assert all(b["context"]["text"] and b["tasks"] for b in blocks)
    assert all(t["context_key"] == b["context"]["key"] for b in blocks for t in b["tasks"])


# --- Вариант -------------------------------------------------------------------------------------------------------

async def test_variant_has_one_task_per_number_and_tasks_1_5_share_its_context(client):
    headers = await login(client)
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    assert [t["number"] for t in v["tasks"]] == list(range(1, 20))
    assert all(t["context_key"] == v["context"]["key"] for t in v["tasks"][:5])
    assert all(t["context_key"] is None for t in v["tasks"][5:])
    assert v["solved"] == [] and v["total"] == 19 and v["finished"] is False
    assert "correct_answer" not in json.dumps(v)


async def test_variant_progress_is_kept_on_the_server(client):
    headers = await login(client)
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    t9 = next(t for t in v["tasks"] if t["number"] == 9)
    async with db_session.AsyncSessionLocal() as db:
        right = (await db.get(TrainerTask, uuid.UUID(t9["id"]))).correct_answer

    wrong = (await client.post("/api/v1/oge/answer", headers=headers,
                               json={"task_id": t9["id"], "answer": "-99999", "variant_id": v["id"]})).json()
    assert wrong["is_correct"] is False and wrong["mistake_id"] and wrong["variant_solved"] == 0
    ok = (await client.post("/api/v1/oge/answer", headers=headers,
                            json={"task_id": t9["id"], "answer": right, "variant_id": v["id"]})).json()
    assert ok["is_correct"] is True and ok["variant_solved"] == 1 and ok["correct_answer"] == right

    current = (await client.get("/api/v1/oge/variants/current", headers=headers)).json()
    assert current["id"] == v["id"] and current["solved"] == [9] and current["answered"] == [9]

    done = (await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)).json()
    assert done["finished"] is True
    assert (await client.get("/api/v1/oge/variants/current", headers=headers)).json() is None


async def test_new_variant_closes_the_previous_one(client):
    headers = await login(client)
    first = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    second = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    assert (await client.get("/api/v1/oge/variants/current", headers=headers)).json()["id"] == second["id"] != first["id"]
    t = first["tasks"][8]
    resp = await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": t["id"], "answer": "1", "variant_id": first["id"]})
    assert resp.status_code == 409


async def test_task_from_another_variant_or_another_student_is_rejected(client):
    mine = await login(client, "mine@example.com")
    theirs = await login(client, "theirs@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=theirs)).json()
    resp = await client.post("/api/v1/oge/answer", headers=mine,
                             json={"task_id": v["tasks"][8]["id"], "answer": "1", "variant_id": v["id"]})
    assert resp.status_code == 409
    other = await oge_task(9)
    v_mine = (await client.post("/api/v1/oge/variants", headers=mine)).json()
    if str(other.id) != v_mine["tasks"][8]["id"]:
        resp = await client.post("/api/v1/oge/answer", headers=mine,
                                 json={"task_id": str(other.id), "answer": "1", "variant_id": v_mine["id"]})
        assert resp.status_code == 409
    assert (await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=mine)).status_code == 404


async def test_answer_by_option_number_in_training(client):
    headers = await login(client)
    for number in (7, 11):
        t = await oge_task(number)
        right = next(i for i in range(1, 5) if task_answer_matches(str(i), t.correct_answer, t.options))
        resp = (await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t.id), "answer": str(right)})).json()
        assert resp["is_correct"] is True, number


async def test_non_oge_task_is_not_answerable_here(client):
    headers = await login(client)
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    assert (await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": task["id"], "answer": "4"})).status_code == 404


# --- Журнал ошибок -------------------------------------------------------------------------------------------------

async def test_mistake_analog_is_the_same_oge_number(client):
    headers = await login(client)
    t = await oge_task(14)
    mistake_id = (await client.post("/api/v1/oge/answer", headers=headers,
                                    json={"task_id": str(t.id), "answer": "-99999"})).json()["mistake_id"]
    review = (await client.post(f"/api/v1/mistakes/{mistake_id}/review", headers=headers)).json()
    analog = review["analog_task"]
    assert analog["oge_number"] == 14 and analog["id"] != str(t.id)


async def test_tasks_1_5_have_no_analog_without_their_context(client):
    headers = await login(client)
    t = await oge_task(2)
    mistake_id = (await client.post("/api/v1/oge/answer", headers=headers,
                                    json={"task_id": str(t.id), "answer": "-99999"})).json()["mistake_id"]
    review = (await client.post(f"/api/v1/mistakes/{mistake_id}/review", headers=headers)).json()
    assert review["analog_task"] is None


# --- Флаг ----------------------------------------------------------------------------------------------------------

async def test_flag_off_hides_oge(client, monkeypatch):
    headers = await login(client)
    monkeypatch.setattr(settings, "oge_tasks_enabled", False)
    for method, url in (("GET", "/api/v1/oge/catalog"), ("POST", "/api/v1/oge/variants"), ("GET", "/api/v1/oge/numbers/9")):
        assert (await client.request(method, url, headers=headers)).status_code == 404, url
