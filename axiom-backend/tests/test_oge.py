"""«Варианты ОГЭ» (docs/architecture/valentina-ui-migration.md, фаза 1): банк Валентины в нашей БД, вариант части 1,
тренировка по номерам, проверка ответов. Банк импортируется целиком один раз на модуль и удаляется после него,
чтобы задания ОГЭ не влияли на тесты других модулей."""
import asyncio
import json
import re
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, select

import app.db.session as db_session
from app.content import oge_import
from app.core import ai_client
from app.core.answer_check import task_answer_matches
from app.core.config import settings
from app.models.progress import Mistake
from app.models.session import LearningSession
from app.models.trainer import OgeContext, OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User
from scripts import export_oge
from scripts.export_oge import DEFAULT_BANK, _fix_escapes, build, clean_signs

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
    for t in (x for x in BANK["tasks"] if x["oge_number"] < 20):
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


@pytest.mark.parametrize("raw, clean", [
    (r"\(x--1\)", r"\(x+1\)"), (r"\(x^2+-4x+3=8\)", r"\(x^2-4x+3=8\)"), (r"\(x^2+(-1)x+(-6)=0\)", r"\(x^2-x-6=0\)"),
    (r"\((3)x^2=12\)", r"\(3x^2=12\)"), (r"\(\frac{--2\pm\sqrt{64}}2\)", r"\(\frac{2\pm\sqrt{64}}2\)"),
    (r"\(D=-2^2-4\cdot1\cdot(-15)\)", r"\(D=(-2)^2-4\cdot1\cdot(-15)\)"), (r"\((x-0)^2+0\)", r"\(x^2\)"),
    (r"\(\left((x+2)^2+0\right)\)", r"\((x+2)^2\)"), (r"\[\begin{cases}x--1+3,&x<-1\end{cases}\]", r"\[\begin{cases}x+4,&x<-1\end{cases}\]"),
    ("50000·1,10 + + 5000", "50000·1,10 + 5000"),
])
def test_template_signs_become_school_notation(raw, clean):
    assert clean_signs(raw) == clean


@pytest.mark.parametrize("text", [
    r"\(-x+2\)", r"\(10x+11x\)", r"\(x+0,5\)", r"\(x-0.5\)", r"\(x-10\)", r"\(2,1x\)", r"\(2\cdot(-3)\)", r"\(5-(-2)\)",
    r"\(x+1+3\)", r"\(x+0{,}5\)", r"\(x-0{,}5=2\)", r"\(x^2+0x-4=0\)", r"\(\frac{1}{2}+0\cdot5\)", r"\(5+(-4)^2\)",
    r"\(0{,}1x\)", r"\(\left((x+2)^2\right)^2\)", "AC = √((0-0)² + (8-0)²)", "маршрут 1--2",
])
def test_normal_notation_is_left_alone(text):
    assert clean_signs(text) == text


def test_bank_texts_have_no_template_signs():
    bad = re.compile(r"--|\+\s*-|\+\s*\+|(?<![\w.,])1x|D=-\d+\^2|\+\(-?\d+\)|(?<=[x}])[+-]0(?![\d.,]\d|\d)|\^2[+-]0(?![\d.,]\d|\d)")
    for t in BANK["tasks"]:
        if t["oge_number"] < 6:
            continue
        for text in (t["question"], t["solution"], (t["grading"] or {}).get("reference_solution", "")):
            assert not bad.search(text), (t["external_id"], bad.search(text), text[:200])


def _value(tex: str, x: float) -> float:
    expr = re.sub(r"\\d?frac\{(\d+)\}\{([^{}]+)\}", r"(\1)/(\2)", tex).replace("^", "**")
    assert re.fullmatch(r"[-+*/()\dx]+", expr), tex
    return eval(expr, {"__builtins__": {}}, {"x": x})   # noqa: S307 — только цифры, x и знаки, проверено строкой выше


def test_piecewise_conditions_match_the_graph_used_for_grading():
    """Ветви в условии №22 после чистки — те же функции, с которыми сравнивается график ученика."""
    checked = 0
    for t in (x for x in BANK["tasks"] if x["oge_number"] == 22 and r"\begin{cases}" in x["question"]):
        rows = re.search(r"\\begin\{cases\}(.*?)\\end", t["question"], re.S)[1].split("\\\\")
        functions = t["grading"]["solution_graph"]["functions"]
        assert len(rows) == len(functions)
        for row, f in zip(rows, functions):
            for x in (-7.5, -0.25, 2.5, 9.0):
                assert _value(row.split(",&")[0], x) == pytest.approx(_value(f["expression"], x)), (t["external_id"], row)
        checked += 1
    assert checked == 20


@pytest.mark.skipif(not DEFAULT_BANK.exists(), reason="axiom-ai не рядом")
def test_cleaning_keeps_ids_answers_and_grading(monkeypatch):
    """id задания считается по исходному тексту Валентины: попытки и ошибки учеников остаются связаны с заданием."""
    raw = _fix_escapes(json.loads(DEFAULT_BANK.read_text(encoding="utf-8")))
    built = build(raw, BANK["bank_version"])
    assert built["tasks"] == BANK["tasks"] and built["contexts"] == BANK["contexts"]   # файл собран из текущего кода
    monkeypatch.setattr(export_oge, "clean_signs", lambda text: text)

    def kept(t: dict) -> dict:      # всё, кроме текстов, которые чистим
        grading = {k: v for k, v in (t["grading"] or {}).items() if k != "reference_solution"}
        return {**t, "question": None, "solution": None, "grading": grading}

    untouched = build(raw, BANK["bank_version"])["tasks"]
    assert [kept(t) for t in untouched] == [kept(t) for t in BANK["tasks"]]
    assert sum(a != b for a, b in zip(untouched, BANK["tasks"])) > 0
    assert "oge-9-702d3ebeb3abc339" in {t["external_id"] for t in BANK["tasks"]}     # id, который уже есть у учеников


def test_number_6_answers_are_exact_numbers():
    """Ответ, который не записать конечной десятичной дробью, на ОГЭ в №6 не бывает: такие задания сняты с выдачи."""
    hidden = {t["answer"] for t in BANK["tasks"] if t["oge_number"] == 6 and t.get("hidden")}
    assert hidden == {"1.133", "10.285", "2.433", "1.071", "4.381", "12.133", "5.704", "2.393"}
    shown = [t for t in BANK["tasks"] if t["oge_number"] == 6 and not t.get("hidden")]
    assert len(shown) == 77 and {"0.125", "8.625", "9.375"} <= {t["answer"] for t in shown}


def test_bank_has_every_number_and_complete_blocks():
    numbers = {t["oge_number"] for t in BANK["tasks"]}
    assert numbers == set(range(1, 26))
    assert sum(c["complete"] for c in BANK["contexts"]) >= 1


async def test_import_is_idempotent():
    async with db_session.AsyncSessionLocal() as db:
        stats = await oge_import.import_oge(db)
        count = await db.scalar(select(func.count()).select_from(TrainerTask).where(TrainerTask.source == "oge"))
    assert stats["added"] == 0 and stats["updated"] == 0
    assert count == len(BANK["tasks"])


async def test_import_retires_old_versions_missing_from_bank():
    """Валентина исправила ответ — у задания новое id; старая версия с ошибкой снимается с выдачи, но не удаляется."""
    async with db_session.AsyncSessionLocal() as db:
        old = TrainerTask(subject="math", topic="Четырёхугольники", difficulty=1, question="Сторона ромба равна 12…",
                          options=None, correct_answer="5", explanation="", source="oge", external_id="oge-17-old-version",
                          kb_version="old", oge_number=17)
        db.add(old)
        await db.commit()
        stats = await oge_import.import_oge(db)
        again = await oge_import.import_oge(db)
        await db.refresh(old)
        reason = old.disabled_reason
        await db.delete(old)
        await db.commit()
    assert stats["retired"] == 1 and again["retired"] == 0 and reason == oge_import.RETIRED


async def test_returned_task_survives_a_restart_until_the_bank_changes():
    """Импорт идёт при каждом запуске сервера: «Вернуть» в админке не должно сбрасываться, пока банк тот же."""
    key = next(t["external_id"] for t in BANK["tasks"] if t.get("hidden"))
    async with db_session.AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).where(TrainerTask.external_id == key))
        assert task.disabled_at is not None                       # новое задание с пометкой снято сразу
        try:
            task.disabled_at = task.disabled_reason = None        # как content.enable_task
            await db.commit()
            await oge_import.import_oge(db)
            await db.refresh(task)
            assert task.disabled_at is None

            task.kb_version = "old"                               # вышла новая версия банка, пометка в ней осталась
            await db.commit()
            await oge_import.import_oge(db)
            await db.refresh(task)
            assert task.disabled_at is not None and task.disabled_reason
        finally:
            task.kb_version = "old"
            await db.commit()
            await oge_import.import_oge(db)


# --- Изоляция от пути и практики -----------------------------------------------------------------------------------

async def test_oge_tasks_never_appear_in_free_practice(client):
    headers = await login(client)
    for _ in range(15):
        task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
        async with db_session.AsyncSessionLocal() as db:
            assert (await db.get(TrainerTask, uuid.UUID(task["id"]))).source != "oge"


# --- Каталог и тренировка по номерам -------------------------------------------------------------------------------

async def test_catalog_lists_all_numbers_with_counts(client):
    headers = await login(client)
    cat = (await client.get("/api/v1/oge/catalog", headers=headers)).json()
    assert [n["number"] for n in cat["numbers"]] == list(range(1, 26))
    expected = {n: sum(1 for t in BANK["tasks"] if t["oge_number"] == n and not t.get("hidden")) for n in range(1, 26)}
    assert {n["number"]: n["count"] for n in cat["numbers"]} == expected
    assert cat["part2_available"] is True


async def test_tasks_by_number_hide_answers(client):
    headers = await login(client)
    resp = await client.get("/api/v1/oge/numbers/13", headers=headers)
    assert resp.status_code == 200
    tasks = resp.json()["tasks"]
    assert len(tasks) == sum(1 for t in BANK["tasks"] if t["oge_number"] == 13 and not t.get("hidden"))   # нерешаемые сняты с выдачи
    text = resp.text
    assert "correct_answer" not in text and "explanation" not in text
    assert all(t["answer_format"] for t in tasks)          # №13: подсказка формата записи интервала
    assert any(t["visual"] for t in tasks)                 # координатная прямая


@pytest.mark.parametrize("number", [3, 26, 0])
async def test_numbers_outside_6_25_are_rejected(client, number):
    headers = await login(client)
    assert (await client.get(f"/api/v1/oge/numbers/{number}", headers=headers)).status_code == 422


async def test_blocks_carry_context_and_tasks(client):
    headers = await login(client)
    blocks = (await client.get("/api/v1/oge/blocks", headers=headers)).json()
    assert {b["context"]["key"] for b in blocks} == {c["key"] for c in BANK["contexts"]}
    assert all(b["context"]["text"] and b["tasks"] for b in blocks)
    assert all(t["context_key"] == b["context"]["key"] for b in blocks for t in b["tasks"])
    # как на экзамене: в блоке каждый номер по одному разу, по порядку; варианты номера разошлись по наборам, не потерялись
    assert all([t["number"] for t in b["tasks"]] == sorted({t["number"] for t in b["tasks"]}) for b in blocks)
    shown = {t["id"] for b in blocks for t in b["tasks"]}
    bank_block_tasks = [t for t in BANK["tasks"] if t.get("context_key")]
    assert len(shown) == len(bank_block_tasks)
    assert len(blocks) > len(BANK["contexts"])            # «Мобильная связь» и «Печи» дали по несколько наборов


# --- Вариант -------------------------------------------------------------------------------------------------------

async def test_variant_has_one_task_per_number_and_tasks_1_5_share_its_context(client):
    headers = await login(client)
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    assert [t["number"] for t in v["tasks"]] == list(range(1, 26))
    assert all(t["context_key"] == v["context"]["key"] for t in v["tasks"][:5])
    assert all(t["context_key"] is None for t in v["tasks"][5:])
    assert v["solved"] == [] and v["total"] == 25 and v["finished"] is False
    assert v["points"] == 0 and v["max_points"] == 31          # как на ОГЭ: 19 + 6 × 2
    assert all(t["criteria"] for t in v["tasks"][19:]) and not any(t["criteria"] for t in v["tasks"][:19])
    text = json.dumps(v)
    assert "correct_answer" not in text and "reference_solution" not in text and "solution_graph" not in text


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


async def test_mistake_on_a_withdrawn_task_can_still_be_worked_off(client):
    """Задание сняли с выдачи, а ошибка по нему осталась: журнал её показывает, аналог берётся из неснятых."""
    headers = await login(client)
    t = await oge_task(6)
    answered = await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t.id), "answer": "-99999"})
    mistake_id = answered.json()["mistake_id"]

    async def set_disabled(value):
        async with db_session.AsyncSessionLocal() as db:
            (await db.get(TrainerTask, t.id)).disabled_at = value
            await db.commit()

    await set_disabled(datetime.now(timezone.utc))
    try:
        listed = (await client.get("/api/v1/mistakes", headers=headers)).json()
        assert [m["id"] for m in listed] == [mistake_id]
        review = await client.post(f"/api/v1/mistakes/{mistake_id}/review", headers=headers)
        assert review.status_code == 200
        analog = review.json()["analog_task"]
        assert analog["oge_number"] == 6 and analog["id"] != str(t.id)
        async with db_session.AsyncSessionLocal() as db:
            assert (await db.get(TrainerTask, uuid.UUID(analog["id"]))).disabled_at is None
    finally:
        await set_disabled(None)


async def test_similar_task_shares_the_subtopic_hides_the_answer_and_records_nothing(client):
    headers = await login(client)
    t = await oge_task(9)
    resp = await client.get(f"/api/v1/oge/tasks/{t.id}/similar", headers=headers)
    assert resp.status_code == 200
    similar = resp.json()
    assert (similar["number"], similar["subtopic"]) == (9, t.subtopic_title) and similar["id"] != str(t.id)
    assert not {"correct_answer", "answer", "explanation", "solution"} & similar.keys()
    async with db_session.AsyncSessionLocal() as db:
        user_id = await db.scalar(select(User.id).where(User.email == "oge@example.com"))
        for model in (TaskAttempt, Mistake):
            assert await db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id)) == 0


async def test_similar_task_is_never_an_identical_copy(client):
    """В банке есть одинаковые задания под разными id. Оставляем непрорешанной только копию: её дать нельзя."""
    headers = await login(client)
    async with db_session.AsyncSessionLocal() as db:
        user_id = await db.scalar(select(User.id).where(User.email == "oge@example.com"))
        tasks = (await db.scalars(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.oge_number == 6))).all()
        same = lambda a, b: (a.question, a.options, a.visual) == (b.question, b.options, b.visual)
        task, copy = next((a, b) for a in tasks for b in tasks if a.id != b.id and same(a, b))
        db.add_all([TaskAttempt(id=uuid.uuid4(), user_id=user_id, task_id=x.id, submitted_answer="0", is_correct=True)
                    for x in tasks if x.id != copy.id])
        await db.commit()
        task_id, copy_id = str(task.id), str(copy.id)
    similar = (await client.get(f"/api/v1/oge/tasks/{task_id}/similar", headers=headers)).json()
    assert similar["number"] == 6 and similar["id"] not in (task_id, copy_id)


async def test_similar_task_is_absent_for_1_5_and_rejected_for_part_two_and_other_banks(client):
    headers = await login(client)
    url = "/api/v1/oge/tasks/{}/similar"
    shared = await client.get(url.format((await oge_task(2)).id), headers=headers)
    assert shared.status_code == 200 and shared.json() is None
    assert (await client.get(url.format((await oge_task(20)).id), headers=headers)).status_code == 422
    other = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    assert (await client.get(url.format(other["id"]), headers=headers)).status_code == 404
    client.cookies.clear()
    assert (await client.get(url.format((await oge_task(9)).id))).status_code == 401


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
    similar = f"/api/v1/oge/tasks/{(await oge_task(9)).id}/similar"   # задание настоящее: 404 даёт именно флаг
    monkeypatch.setattr(settings, "oge_tasks_enabled", False)
    for method, url in (("GET", "/api/v1/oge/catalog"), ("POST", "/api/v1/oge/variants"), ("GET", "/api/v1/oge/numbers/9"),
                        ("GET", similar)):
        assert (await client.request(method, url, headers=headers)).status_code == 404, url


# --- Часть 2: развёрнутое решение (фаза 2) ---------------------------------------------------------------------------

WORK = {"steps": [{"id": "s1", "latex": "x^2-4=0"}, {"id": "s2", "latex": "x=\\pm 2"}], "graph": None, "geometry": None}


def fake_grader(score, calls=None):
    async def grade_extended(task, work):
        if calls is not None:
            calls.append((task, work))
        return {"score": score, "max_score": 2, "ai_used": True, "verdict": "Проверено", "strengths": ["Верный ход"],
                "issues": [], "next_step": "Дальше", "structural_check": {"status": "ok", "findings": ["Ветви на месте"]}}
    return grade_extended


async def test_part2_task_shows_criteria_but_not_the_reference(client):
    headers = await login(client)
    resp = await client.get("/api/v1/oge/numbers/22", headers=headers)
    assert resp.status_code == 200
    tasks = resp.json()["tasks"]
    assert tasks and all(t["criteria"] for t in tasks)
    for secret in ("reference_solution", "solution_graph", "solution_diagram", "visualization", "correct_answer"):
        assert secret not in resp.text, secret


async def test_short_answer_and_extended_endpoints_do_not_mix(client):
    headers = await login(client)
    t20, t9 = await oge_task(20), await oge_task(9)
    assert (await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t20.id), "answer": "1"})).status_code == 422
    assert (await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t9.id), "work": WORK})).status_code == 422


async def test_mock_grading_saves_the_solution_and_opens_the_reference(client):
    headers = await login(client)
    t = await oge_task(21)
    resp = await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": WORK})
    assert resp.status_code == 200
    out = resp.json()
    assert out["score"] is None and out["ai_used"] is False and out["max_score"] == 2
    assert out["reference_solution"] == t.grading["reference_solution"] and out["xp_awarded"] == 0
    saved = (await client.get(f"/api/v1/oge/tasks/{t.id}/submission", headers=headers)).json()
    assert saved["work"]["steps"][1]["latex"] == "x=\\pm 2" and saved["result"]["verdict"] == out["verdict"]

    other = await login(client, "other-p2@example.com")
    assert (await client.get(f"/api/v1/oge/tasks/{t.id}/submission", headers=other)).json() is None
    async with db_session.AsyncSessionLocal() as db:   # без оценки — не попытка: ни верной, ни неверной
        assert await db.scalar(select(func.count()).select_from(TaskAttempt).where(TaskAttempt.task_id == t.id)) == 0


async def test_grader_receives_private_references(client, monkeypatch):
    headers = await login(client)
    calls = []
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(2, calls))
    t = await oge_task(22)
    graph = {"points": [[0, 0], [1, 1]]}
    assert (await client.post("/api/v1/oge/grade", headers=headers,
                              json={"task_id": str(t.id), "work": {**WORK, "graph": graph}})).status_code == 200
    task, work = calls[0]
    assert task["task_number"] == 22 and task["condition"] == t.question and task["grading_focus"]
    assert task.get("solution_graph") == t.grading.get("solution_graph")
    assert work["graph"] == graph and work["solution"]["steps"][0]["latex"] == "x^2-4=0"


async def test_variant_counts_best_part2_score_and_full_score_gives_xp(client, monkeypatch):
    headers = await login(client)
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    t23 = next(t for t in v["tasks"] if t["number"] == 23)
    body = {"task_id": t23["id"], "work": WORK, "variant_id": v["id"]}

    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1))
    partial = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert partial["score"] == 1 and partial["variant_points"] == 1 and partial["xp_awarded"] == 0

    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(2))
    full = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert full["variant_points"] == 2 and full["xp_awarded"] > 0

    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(0))
    worse = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert worse["variant_points"] == 2                     # засчитывается лучшая попытка

    current = (await client.get("/api/v1/oge/variants/current", headers=headers)).json()
    assert current["part2"] == {"23": 2} and current["points"] == 2 and 23 in current["solved"]
    assert (await client.get("/api/v1/mistakes", headers=headers)).json() == []   # 20–25 — не в журнал ошибок


async def test_grade_rejects_task_outside_the_variant(client):
    headers = await login(client)
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    t = await oge_task(24)
    if str(t.id) != next(x["id"] for x in v["tasks"] if x["number"] == 24):
        resp = await client.post("/api/v1/oge/grade", headers=headers,
                                 json={"task_id": str(t.id), "work": WORK, "variant_id": v["id"]})
        assert resp.status_code == 409


async def test_grading_errors_are_explained_without_details(client, monkeypatch):
    headers = await login(client)
    t = await oge_task(25)

    async def down(task, work):
        raise ai_client.AIServiceError("connect error to http://internal:8001")

    async def rejected(task, work):
        raise ai_client.AIGradeRejected("Сначала запишите решение или построение.")

    monkeypatch.setattr(ai_client, "grade_extended", down)
    resp = await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": WORK})
    assert resp.status_code == 503 and "internal" not in resp.text
    monkeypatch.setattr(ai_client, "grade_extended", rejected)
    resp = await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": WORK})
    assert resp.status_code == 422 and "запишите" in resp.json()["detail"]
    async with db_session.AsyncSessionLocal() as db:   # неудачная проверка не сохраняется
        assert await db.scalar(select(func.count()).select_from(OgeSubmission).where(OgeSubmission.task_id == t.id)) == 0


async def test_oversized_work_is_rejected(client):
    headers = await login(client)
    t = await oge_task(22)
    huge = {**WORK, "graph": {"junk": "x" * 250_000}}
    assert (await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": huge})).status_code == 413


async def test_submissions_are_deleted_with_the_student(client):
    headers = await login(client, "gone-p2@example.com")
    t = await oge_task(20)
    await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": WORK})
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "gone-p2@example.com"))
        user_id = user.id
        assert await db.scalar(select(func.count()).select_from(OgeSubmission).where(OgeSubmission.user_id == user_id)) == 1
        await db.delete(user)
        await db.commit()
        assert await db.scalar(select(func.count()).select_from(OgeSubmission).where(OgeSubmission.user_id == user_id)) == 0


async def test_ai_grading_switched_off_never_calls_the_ai_service(client, monkeypatch):
    """OGE_AI_GRADING_ENABLED=false: даже с настоящим ИИ-сервисом (не mock) платный вызов модели не делается."""
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "oge_ai_grading_enabled", False)

    class NoNetwork:
        def __init__(self, *a, **kw):
            raise AssertionError("запрос в ИИ-сервис при выключенной автопроверке")

    monkeypatch.setattr(ai_client.httpx, "AsyncClient", NoNetwork)
    headers = await login(client)
    t = await oge_task(21)
    out = (await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": WORK})).json()
    assert out["score"] is None and out["ai_used"] is False and "выключена" in out["verdict"]
    assert out["reference_solution"] == t.grading["reference_solution"]


async def test_part2_daily_budget_stops_paid_grading(client, monkeypatch):
    """Дневной лимит автопроверок: после него — без оценки и без вызова модели; остаток виден ученику."""
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "oge_ai_grading_enabled", True)
    monkeypatch.setattr(settings, "ai_daily_limit_oge_grade_per_user", 2)
    calls = []
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1, calls))
    headers = await login(client)
    body = {"task_id": str((await oge_task(20)).id), "work": WORK}

    first = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert first["score"] == 1 and first["ai_checks_left"] == 1
    second = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert second["ai_checks_left"] == 0
    third = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert third["score"] is None and "дневной лимит" in third["verdict"] and third["ai_checks_left"] == 0
    assert third["reference_solution"] and len(calls) == 2

    saved = (await client.get(f"/api/v1/oge/tasks/{body['task_id']}/submission", headers=headers)).json()
    assert saved["result"]["ai_checks_left"] is None             # остаток не хранится: к утру он устарел бы


async def test_part2_failed_grading_returns_the_ticket(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "oge_ai_grading_enabled", True)
    monkeypatch.setattr(settings, "ai_daily_limit_oge_grade_per_user", 1)

    async def down(task, work):
        raise ai_client.AIServiceError("down")

    headers = await login(client)
    body = {"task_id": str((await oge_task(21)).id), "work": WORK}
    monkeypatch.setattr(ai_client, "grade_extended", down)
    assert (await client.post("/api/v1/oge/grade", headers=headers, json=body)).status_code == 503
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(2))
    ok = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert ok["score"] == 2 and ok["ai_checks_left"] == 0         # единственный билет не сгорел на ошибке


# --- Подсказки 1–4 и прогноз (фаза 4) --------------------------------------------------------------------------------

async def test_local_hint_level_follows_mistakes(client):
    headers = await login(client)
    t = await oge_task(9)
    first = (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t.id)})).json()
    assert first["level"] == 1 and first["mistakes"] == 0 and first["ai_used"] is False
    for _ in range(3):
        await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t.id), "answer": "-99999"})
    third = (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t.id)})).json()
    assert third["level"] == 3 and third["mistakes"] == 3 and third["hint"] != first["hint"]
    assert t.correct_answer not in third["hint"]
    t21 = await oge_task(21)
    assert (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t21.id)})).status_code == 422


async def test_model_hint_gets_attempts_context_and_options(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    calls = []

    async def fake(task, attempts, questions, question):
        calls.append((task, attempts, questions, question))
        return {"hint": "Подумай о знаке", "level": 2, "mistakes": 2, "ai_used": True}

    monkeypatch.setattr(ai_client, "task_hint", fake)
    headers = await login(client)
    t2 = await oge_task(2)                       # из блока 1–5 — нужен общий контекст
    for _ in range(2):
        await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t2.id), "answer": "-99999"})
    out = (await client.post("/api/v1/oge/hint", headers=headers,
                             json={"task_id": str(t2.id), "question": "Почему так?", "questions": ["А это?"]})).json()
    assert out == {"hint": "Подумай о знаке", "level": 2, "mistakes": 2, "ai_used": True}
    task, attempts, questions, question = calls[0]
    assert task["task_number"] == 2 and task["_context_block"]["context"]["text"] and task["answer"] == t2.correct_answer
    assert [a["correct"] for a in attempts] == [False, False] and questions == ["А это?"] and question == "Почему так?"

    t7 = await oge_task(7)                       # с вариантами ответа — они в условии
    if t7.options:
        await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t7.id)})
        assert "Варианты ответа: 1)" in calls[1][0]["condition"]


async def test_hint_over_budget_or_on_failure_falls_back_to_templates(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_hint_per_user", 1)
    calls = []

    async def down(*a):
        calls.append(1)
        raise ai_client.AIServiceError("down")

    async def ok(*a):
        calls.append(1)
        return {"hint": "От модели", "level": 1, "mistakes": 0, "ai_used": True}

    headers = await login(client)
    t = await oge_task(10)
    monkeypatch.setattr(ai_client, "task_hint", down)
    assert (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t.id)})).json()["ai_used"] is False
    monkeypatch.setattr(ai_client, "task_hint", ok)     # билет вернулся после сбоя
    assert (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t.id)})).json()["hint"] == "От модели"
    over = (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t.id)})).json()
    assert over["ai_used"] is False and len(calls) == 2


# Настоящие подсказки GigaChat к №19 (25.12.2026): до 4-й ошибки модель оценила все утверждения, то есть назвала ответ.
REVEALING_19 = [
    "Давай разберём каждое утверждение по порядку.\n\nПервое утверждение верно — это одна из основных аксиом геометрии, "
    "известная как аксиома параллельных прямых.\n\nТеперь второе утверждение. Вспомни, диагонали какой фигуры обязательно "
    "делятся точкой пересечения пополам? Правильно, параллелограмма. Но трапеция — это не обязательно параллелограмм. "
    "Значит, второе утверждение неверно.\n\nТретье утверждение тоже неверно. Подумай, две окружности могут не иметь общих "
    "точек, если расстояние между центрами больше суммы радиусов.\n\nТаким образом, какое утверждение здесь однозначно верно?",
    "Давай разберём каждое утверждение по порядку.\n\nПервое утверждение неверно. Биссектриса угла треугольника делит "
    "противоположную сторону на части, пропорциональные прилежащим сторонам, а не всегда пополам.\n\nВторое утверждение "
    "верно. Прямоугольник по определению — четырёхугольник, у которого все углы прямые, то есть равны 90°.\n\nТретье "
    "утверждение тоже верно. Вспомни определение ромба и его свойства.\n\nТеперь ты можешь самостоятельно указать номера "
    "верных утверждений.",
]


@pytest.mark.parametrize("hint", REVEALING_19 + [
    "Первое неверно, а второе верно.", "1) Неверно.\n2) **Верно.**\n3) Верно.", "Верны утверждения 2 и 3.",
    "Утверждения 1 и 3 верны.", "Первое утверждение — верное, второе — неверное, третье — верное.",
    "Первое утверждение является верным, второе — неверным.", "Верны второе и третье утверждения.",
    "Верно только второе утверждение.", "Только второе утверждение верно.",
    "Единственное верное утверждение — третье.", "Верное утверждение: 2.", "Правильными являются 1 и 3.",
    "Верные утверждения:\n2, 3", "Ответ: 2, 3.", "**Ответ:** 23", "Все утверждения верны.",
    "Верны все три утверждения.", "Все три утверждения неверны.", "Утверждения 2 и 3 являются верными.",
    "Второе и третье утверждения являются верными.", "Утверждения 2 и 3 оба верны.",
    "Верны и второе, и третье утверждения.", "Верны утверждения №2 и №3.", "Верны 2-е и 3-е утверждения.",
    "Верны утверждения 1), 3).", "Номера верных утверждений: 2 и 3.", "Верно: 2 и 3.",
    "Верные утверждения – это 2 и 3.", "Ответ: второе и третье.", "Ответ: №2 и №3.", "Правильный ответ 23.",
    "Неверно только первое утверждение.", "Неверны первое и третье.", "Утверждения 1 и 3 неверны.",
    "Верным является только второе утверждение.", "Первое утверждение неверно: разве диагонали равны? Второе верно.",
    "Первое утверждение верно, а второе верно только для квадрата.",
])
def test_statement_verdicts_are_detected(hint):
    assert ai_client.reveals_statements(hint)


@pytest.mark.parametrize("hint", [
    "Подумай внимательно о каждом утверждении отдельно. Начни с первого: вспомни определение и подумай, возможно ли наличие двух прямых углов в одном треугольнике?",
    "Подумай, верно или неверно каждое утверждение. Верно ли первое? Верно ли второе? Проверь, верно ли третье.",
    "Первое утверждение неверно: прямой угол только один. Остальные разбери так же.",
    "Утверждение верно, если оно выполняется всегда, и неверно, если есть контрпример.",
    "Вспомни признаки равных треугольников и проверь утверждение 1.",
    "Твой ответ включает утверждение 2, проверь его ещё раз.",
    "Площадь треугольника равна 1/2 произведения основания на высоту.", "Проверь, верны ли утверждения 1, 2 и 3.",
    "Ты указал утверждения 1 и 2, но не все они верны.", "Запиши номера верных утверждений по возрастанию.",
    "Определи, какие утверждения верны, а какие неверны.", "Подумай, какие из утверждений 1, 2 и 3 верны.",
    "Не все выбранные утверждения верны. Найди неверное.", "Твой ответ: 1, 2. Проверь второе.",
    "В твоём ответе 13 проверь первое утверждение.", "Первое утверждение неверно, теперь проверь второе и третье.",
    "Второе утверждение верно: средняя линия параллельна третьей стороне.",
    "Первое утверждение верно только для квадрата. Нарисуй другой ромб.",
    "Сумма углов треугольника равна 180°. Проверь по этому правилу второе утверждение.",
    *ai_client.STATEMENT_HINTS.values(),
])
def test_statement_guidance_is_not_a_verdict(hint):
    assert not ai_client.reveals_statements(hint)


async def test_statements_hint_hides_answer_until_fourth_mistake(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)

    async def fake(task, attempts, questions, question):
        return {"hint": REVEALING_19[1], "level": min(4, max(1, len(attempts))), "mistakes": len(attempts), "ai_used": True}

    monkeypatch.setattr(ai_client, "task_hint", fake)
    headers = await login(client)
    t19, t15 = await oge_task(19), await oge_task(15)

    async def hint_after_mistakes(task, count):
        for _ in range(count):
            await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(task.id), "answer": "-99999"})
        return (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(task.id)})).json()

    assert await hint_after_mistakes(t19, 2) == {"hint": ai_client.STATEMENT_HINTS[2], "level": 2, "mistakes": 2, "ai_used": False}
    assert (await hint_after_mistakes(t19, 1))["hint"] == ai_client.STATEMENT_HINTS[3]
    full = await hint_after_mistakes(t19, 1)                     # 4-я ошибка — полный разбор разрешён
    assert full["hint"] == REVEALING_19[1] and full["level"] == 4 and full["ai_used"] is True
    assert (await hint_after_mistakes(t15, 2))["hint"] == REVEALING_19[1]     # другие номера не трогаем


async def test_replaced_statements_hint_still_spends_the_ticket(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_hint_per_user", 1)
    calls = []

    async def fake(*a):
        calls.append(1)
        return {"hint": REVEALING_19[0], "level": 1, "mistakes": 0, "ai_used": True}

    monkeypatch.setattr(ai_client, "task_hint", fake)
    headers = await login(client)
    t19 = await oge_task(19)
    for _ in range(2):
        out = (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t19.id)})).json()
        assert out["hint"] == ai_client.STATEMENT_HINTS[1] and out["ai_used"] is False
    assert len(calls) == 1                       # билет не вернулся: второй раз модель не вызвана


async def test_harmless_model_hint_for_statements_passes_unchanged(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    good = {"hint": "Начни с первого утверждения: вспомни аксиому параллельных прямых. Верно ли оно?",
            "level": 1, "mistakes": 0, "ai_used": True}

    async def fake(*a):
        return dict(good)

    monkeypatch.setattr(ai_client, "task_hint", fake)
    headers = await login(client)
    t19 = await oge_task(19)
    assert (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t19.id)})).json() == good


async def test_statements_have_their_own_local_hints(client):
    headers = await login(client)
    t19 = await oge_task(19)
    out = (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t19.id)})).json()
    assert out["hint"] == ai_client.STATEMENT_HINTS[1] and out["ai_used"] is False
    assert ai_client.local_hint({"task_number": 19}, 4)["hint"] == ai_client.LOCAL_HINTS[4]


async def test_forecast_endpoint_uses_oge_answers_and_part_two(client, monkeypatch):
    headers = await login(client)
    empty = (await client.get("/api/v1/progress/oge-forecast", headers=headers)).json()
    assert empty["forecast"] is None and empty["sample"] == 0 and empty["readiness"] == 0
    t = await oge_task(9)
    for _ in range(10):
        await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t.id), "answer": t.correct_answer})
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1))
    await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str((await oge_task(22)).id), "work": WORK})
    out = (await client.get("/api/v1/progress/oge-forecast", headers=headers)).json()
    assert out["sample"] == 11 and out["forecast"] == round(31 * 11 / 12)
    states = {n["number"]: n["state"] for n in out["numbers"]}
    assert states[9] == "mastered" and states[22] == "learning" and out["mastered_numbers"] == 1


# --- «Решаем вместе» --------------------------------------------------------------------------------------------------

async def test_together_without_model_gives_growing_template_hints(client):
    headers = await login(client)
    t = await oge_task(9)
    first = (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t.id)})).json()
    assert first["reply"].startswith("Подсказка:") and first["ai_used"] is False and first["done"] is False
    later = (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t.id), "dialog": [
        {"role": "tutor", "text": first["reply"]}, {"role": "student", "text": "2x=4"},
        {"role": "tutor", "text": "дальше"}, {"role": "student", "text": "x=2"}]})).json()
    assert later["reply"] != first["reply"]          # шаблон следующего уровня
    t21 = await oge_task(21)
    assert (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t21.id)})).status_code == 422


async def test_together_passes_dialog_and_never_reveals_the_answer(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    t = await oge_task(9)
    calls = []
    replies = iter([
        {"reply": "Что перенесёшь вправо?", "step_ok": None, "done": False},
        {"reply": f"Верно, значит x = {t.correct_answer}.", "step_ok": True, "done": False},   # проскочил ответ
        {"reply": f"Отлично, ответ {t.correct_answer}! Впиши его в поле.", "step_ok": True, "done": True},
    ])

    async def fake(task, dialog):
        calls.append((task, dialog))
        return next(replies)

    monkeypatch.setattr(ai_client, "together_turn", fake)
    headers = await login(client)
    body = {"task_id": str(t.id), "dialog": [{"role": "student", "text": "не знаю с чего начать"}]}
    first = (await client.post("/api/v1/oge/together", headers=headers, json=body)).json()
    assert first == {"reply": "Что перенесёшь вправо?", "step_ok": None, "done": False, "ai_used": True}
    assert calls[0][0]["answer"] == t.correct_answer and calls[0][1][-1]["text"] == "не знаю с чего начать"
    leaked = (await client.post("/api/v1/oge/together", headers=headers, json=body)).json()
    assert t.correct_answer not in leaked["reply"] and "почти у цели" in leaked["reply"]
    done = (await client.post("/api/v1/oge/together", headers=headers, json=body)).json()
    assert done["done"] is True                       # дошёл сам — ответ можно назвать


async def test_together_over_budget_or_on_failure_falls_back(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_service_mock", False)
    monkeypatch.setattr(settings, "ai_daily_limit_together_per_user", 1)
    calls = []

    async def down(*a):
        calls.append(1)
        raise ai_client.AIServiceError("down")

    async def ok(*a):
        calls.append(1)
        return {"reply": "Вопрос", "step_ok": None, "done": False}

    headers = await login(client)
    t = await oge_task(10)
    monkeypatch.setattr(ai_client, "together_turn", down)
    assert (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t.id)})).json()["ai_used"] is False
    monkeypatch.setattr(ai_client, "together_turn", ok)   # билет вернулся
    assert (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t.id)})).json()["ai_used"] is True
    assert (await client.post("/api/v1/oge/together", headers=headers, json={"task_id": str(t.id)})).json()["ai_used"] is False
    assert len(calls) == 2


async def test_nul_characters_from_model_or_student_do_not_break_saving(client, monkeypatch):
    """Postgres не хранит U+0000 в JSONB: 14.10 настоящая модель вернула его в проверке №22 — сохранение падало с 500."""
    headers = await login(client)
    nul = chr(0)

    async def grade_extended(task, work):
        return {"score": 2, "max_score": 2, "ai_used": True, "verdict": f"Верно{nul}", "strengths": [f"ход{nul}"],
                "issues": [], "next_step": "Дальше", "structural_check": {"status": "ok", "findings": [nul]}}

    monkeypatch.setattr(ai_client, "grade_extended", grade_extended)
    t = await oge_task(22)
    work = {**WORK, "steps": [{"id": "s1", "latex": f"x=1{nul}"}]}
    resp = await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(t.id), "work": work})
    assert resp.status_code == 200 and resp.json()["verdict"] == "Верно"
    saved = (await client.get(f"/api/v1/oge/tasks/{t.id}/submission", headers=headers)).json()
    assert saved["work"]["steps"][0]["latex"] == "x=1" and saved["result"]["strengths"] == ["ход"]


async def test_variant_history_shows_growth_between_mocks(client):
    """«Было → стало» (growth-features R2): рост баллов и новые номера между двумя последними пробниками."""
    headers = await login(client)
    assert (await client.get("/api/v1/oge/variants/history", headers=headers)).json()["mock_due"] is True

    async def solve(numbers_right):
        v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
        async with db_session.AsyncSessionLocal() as db:
            answers = {str(t.id): t.correct_answer for t in (await db.scalars(select(TrainerTask).where(
                TrainerTask.id.in_([t["id"] for t in v["tasks"]])))).all()}
        for t in v["tasks"]:
            if t["number"] in numbers_right:
                await client.post("/api/v1/oge/answer", headers=headers,
                                  json={"task_id": t["id"], "answer": answers[t["id"]], "variant_id": v["id"]})
        await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)

    await solve({6, 7, 8})
    await solve({6, 7, 9, 10})
    history = (await client.get("/api/v1/oge/variants/history", headers=headers)).json()
    assert [v["points"] for v in history["variants"]] == [4, 3]
    assert history["delta"] == 1 and history["gained"] == [9, 10] and history["lost"] == [8]
    assert history["mock_due"] is False


# --- Разбор завершённого варианта ----------------------------------------------------------------------------------

async def test_review_is_closed_while_the_variant_is_running_and_for_strangers(client):
    mine, theirs = await login(client, "review-mine@example.com"), await login(client, "review-theirs@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=mine)).json()
    url = f"/api/v1/oge/variants/{v['id']}/review"
    running = await client.get(url, headers=mine)
    assert running.status_code == 409 and "correct_answer" not in running.text
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=mine)
    assert (await client.get(url, headers=theirs)).status_code == 404

    abandoned = (await client.post("/api/v1/oge/variants", headers=mine)).json()
    await client.post("/api/v1/oge/variants", headers=mine)   # прошлый незаконченный закрыт, но не завершён
    assert (await client.get(f"/api/v1/oge/variants/{abandoned['id']}/review", headers=mine)).status_code == 409


async def test_review_shows_own_answers_statuses_and_solutions(client, monkeypatch):
    headers = await login(client, "review@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    by_number = {t["number"]: t for t in v["tasks"]}
    async with db_session.AsyncSessionLocal() as db:
        right = (await db.get(TrainerTask, uuid.UUID(by_number[10]["id"]))).correct_answer

    async def answer(number, value):
        await client.post("/api/v1/oge/answer", headers=headers,
                          json={"task_id": by_number[number]["id"], "answer": value, "variant_id": v["id"]})

    await answer(9, "-99999")
    await answer(10, "-99999")
    await answer(10, right)
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1))
    await client.post("/api/v1/oge/grade", headers=headers,
                      json={"task_id": by_number[23]["id"], "work": WORK, "variant_id": v["id"]})
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)

    review = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()
    items = {i["task"]["number"]: i for i in review["items"]}
    assert list(items) == list(range(1, 26)) and review["context"]["key"] == v["context"]["key"]
    assert (items[9]["status"], items[9]["your_answer"], items[9]["score"]) == ("wrong", "-99999", 0)
    assert (items[10]["status"], items[10]["your_answer"], items[10]["score"]) == ("correct", right, 1)
    assert (items[11]["status"], items[11]["your_answer"]) == ("skipped", None)
    assert items[11]["correct_answer"] and items[11]["explanation"]      # вариант завершён — решения открыты
    assert (items[23]["status"], items[23]["score"], items[23]["max_score"]) == ("partial", 1, 2)

    # задание сняли с выдачи после варианта: в разборе оно есть, перерешать его не предлагаем
    async def set_disabled(value):
        async with db_session.AsyncSessionLocal() as db:
            (await db.get(TrainerTask, uuid.UUID(by_number[12]["id"]))).disabled_at = value
            await db.commit()

    assert items[12]["retryable"] is True
    await set_disabled(datetime.now(timezone.utc))
    try:
        after = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()
        assert {i["task"]["number"]: i["retryable"] for i in after["items"]}[12] is False
    finally:
        await set_disabled(None)

    # перерешивание после варианта — тренировка: баллы варианта не меняются
    await client.post("/api/v1/oge/answer", headers=headers,
                      json={"task_id": by_number[11]["id"], "answer": items[11]["correct_answer"]})
    again = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()
    assert {i["task"]["number"]: i["status"] for i in again["items"]}[11] == "skipped"


async def test_review_needs_login_and_opens_only_a_variant(client):
    headers = await login(client, "review-auth@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)
    client.cookies.clear()   # вход оставляет куки — без очистки запрос не был бы анонимным
    anonymous = await client.get(f"/api/v1/oge/variants/{v['id']}/review")
    assert anonymous.status_code == 401 and "correct_answer" not in anonymous.text

    async with db_session.AsyncSessionLocal() as db:   # своя завершённая сессия другого вида — не вариант
        user_id = await db.scalar(select(User.id).where(User.email == "review-auth@example.com"))
        other = LearningSession(user_id=user_id, subject="math", mode="plan", status="completed", plan={})
        db.add(other)
        await db.commit()
    for session_id in (other.id, uuid.uuid4()):
        assert (await client.get(f"/api/v1/oge/variants/{session_id}/review", headers=headers)).status_code == 404


async def test_review_names_a_typical_mistake_and_keeps_the_counted_answer(client):
    headers = await login(client, "review-hints@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    ids = {t["number"]: uuid.UUID(t["id"]) for t in v["tasks"]}
    hint = {"error_code": "test.sign", "title": "Ошибка знака", "hint": "Проверь знак", "answer": "-99999"}

    async def set_hints(values):
        async with db_session.AsyncSessionLocal() as db:
            for task_id, value in values.items():
                (await db.get(TrainerTask, task_id)).error_hints = value
            await db.commit()

    async with db_session.AsyncSessionLocal() as db:
        before = {ids[n]: (await db.get(TrainerTask, ids[n])).error_hints for n in (9, 10, 11)}
        right = (await db.get(TrainerTask, ids[10])).correct_answer
    await set_hints({task_id: [hint] for task_id in before})
    try:
        # №9 — распознанная ошибка; №10 — верный, потом неверный; №11 — две неверные подряд: в выборе считается первая
        for number, value in ((9, "-99999"), (10, right), (10, "-99999"), (11, "-99999"), (11, "-88888")):
            resp = await client.post("/api/v1/oge/answer", headers=headers,
                                     json={"task_id": str(ids[number]), "answer": value, "variant_id": v["id"]})
            assert resp.status_code == 200
        await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)
        review = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()
    finally:
        await set_hints(before)
    items = {i["task"]["number"]: i for i in review["items"]}
    assert (items[9]["error_title"], items[9]["error_hint"]) == ("Ошибка знака", "Проверь знак")
    assert (items[10]["status"], items[10]["your_answer"], items[10]["error_title"]) == ("correct", right, None)
    assert (items[11]["your_answer"], items[11]["error_title"], items[11]["error_hint"]) == ("-99999", "Ошибка знака", "Проверь знак")


async def test_review_part2_statuses_and_reference_solution(client, monkeypatch):
    headers = await login(client, "review-part2@example.com")
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    ids = {t["number"]: t["id"] for t in v["tasks"]}

    async def grade(number):
        resp = await client.post("/api/v1/oge/grade", headers=headers,
                                 json={"task_id": ids[number], "work": WORK, "variant_id": v["id"]})
        assert resp.status_code == 200

    await grade(20)                          # без модели: решение принято, балла нет
    for number, score in ((21, 0), (22, 2)):
        monkeypatch.setattr(ai_client, "grade_extended", fake_grader(score))
        await grade(number)
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)

    review = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()
    items = {i["task"]["number"]: i for i in review["items"]}
    assert {n: (items[n]["status"], items[n]["score"]) for n in (20, 21, 22, 23)} == {
        20: ("ungraded", None), 21: ("wrong", 0), 22: ("correct", 2), 23: ("skipped", None)}
    async with db_session.AsyncSessionLocal() as db:
        task = await db.get(TrainerTask, uuid.UUID(ids[23]))
    assert task.grading["reference_solution"] and items[23]["explanation"] == task.grading["reference_solution"]


# --- Балл в варианте — только за самостоятельный ответ (app/core/oge_variant.py) ------------------------------------

async def _task_in_variant(v, number) -> TrainerTask:
    async with db_session.AsyncSessionLocal() as db:
        return await db.get(TrainerTask, uuid.UUID(next(t["id"] for t in v["tasks"] if t["number"] == number)))


async def _start(client, email):
    headers = await login(client, email)
    return headers, (await client.post("/api/v1/oge/variants", headers=headers)).json()


async def _answer(client, headers, v, task, value, **extra):
    resp = await client.post("/api/v1/oge/answer", headers={**headers, **extra},
                             json={"task_id": str(task.id), "answer": value, "variant_id": v["id"]})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _solution(client, headers, v, number):
    return await client.post(f"/api/v1/oge/variants/{v['id']}/solution", headers=headers, json={"number": number})


async def _current(client, headers):
    return (await client.get("/api/v1/oge/variants/current", headers=headers)).json()


async def _review(client, headers, v):
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)
    items = (await client.get(f"/api/v1/oge/variants/{v['id']}/review", headers=headers)).json()["items"]
    return {i["task"]["number"]: i for i in items}


async def test_answer_after_the_solution_gives_no_point(client):
    headers, v = await _start(client, "point-seen@example.com")
    t9, t10 = await _task_in_variant(v, 9), await _task_in_variant(v, 10)

    wrong = await _answer(client, headers, v, t9, "-99999")
    assert (wrong["counted"], wrong["no_point"], wrong["solution_hidden"]) == (False, None, True)
    assert wrong["correct_answer"] == "" and wrong["explanation"] == ""      # решение — только отдельным запросом

    opened = (await _solution(client, headers, v, 9)).json()
    assert opened == {"correct_answer": t9.correct_answer, "explanation": t9.explanation, "no_point": "solution"}
    late = await _answer(client, headers, v, t9, t9.correct_answer)
    assert late["is_correct"] is True and late["counted"] is False and late["variant_solved"] == 0
    assert late["no_point"] == "solution" and late["solution_hidden"] is False and late["correct_answer"] == t9.correct_answer

    # описку без просмотра исправить можно; полученный балл просмотр не отнимает
    await _answer(client, headers, v, t10, "-99999")
    fixed = await _answer(client, headers, v, t10, t10.correct_answer)
    assert fixed["counted"] is True and fixed["no_point"] is None and fixed["correct_answer"] == t10.correct_answer
    assert (await _solution(client, headers, v, 10)).json()["no_point"] is None
    assert (await _answer(client, headers, v, t10, "-99999"))["counted"] is True

    current = await _current(client, headers)
    assert current["points"] == 1 and current["solved"] == [10] and current["no_point"] == {"9": "solution"}
    items = await _review(client, headers, v)
    assert (items[9]["status"], items[9]["your_answer"], items[9]["score"]) == ("wrong", "-99999", 0)
    assert (items[10]["status"], items[10]["your_answer"]) == ("correct", t10.correct_answer)
    history = (await client.get("/api/v1/oge/variants/history", headers=headers)).json()
    assert history["variants"][0]["points"] == 1 and history["variants"][0]["solved"] == [10]


async def test_only_the_first_choice_counts(client):
    headers, v = await _start(client, "point-choice@example.com")
    t7, t11 = await _task_in_variant(v, 7), await _task_in_variant(v, 11)

    def options(task):
        numbers = [str(i) for i in range(1, len(task.options) + 1)]
        right = next(n for n in numbers if task_answer_matches(n, task.correct_answer, task.options))
        return right, next(n for n in numbers if n != right)

    right, other = options(t7)
    miss = await _answer(client, headers, v, t7, other)
    assert (miss["counted"], miss["no_point"], miss["solution_hidden"]) == (False, "choice", True)
    second = await _answer(client, headers, v, t7, right)
    assert second["is_correct"] is True and second["counted"] is False and second["no_point"] == "choice"

    right, _ = options(t11)
    assert (await _answer(client, headers, v, t11, right))["counted"] is True
    current = await _current(client, headers)
    assert current["points"] == 1 and current["no_point"] == {"7": "choice"}
    items = await _review(client, headers, v)
    assert (items[7]["status"], items[7]["your_answer"]) == ("wrong", other)


async def test_part2_score_does_not_grow_after_the_reference_is_opened(client, monkeypatch):
    headers, v = await _start(client, "point-part2@example.com")
    t21, t23 = await _task_in_variant(v, 21), await _task_in_variant(v, 23)

    async def grade(task, score):
        monkeypatch.setattr(ai_client, "grade_extended", fake_grader(score))
        resp = await client.post("/api/v1/oge/grade", headers=headers,
                                 json={"task_id": str(task.id), "work": WORK, "variant_id": v["id"]})
        assert resp.status_code == 200
        return resp.json()

    async def saved(task):
        return (await client.get(f"/api/v1/oge/tasks/{task.id}/submission", headers=headers)).json()["result"]

    first = await grade(t23, 1)
    assert first["variant_points"] == 1 and first["reference_solution"] is None and first["solution_hidden"] is True
    kept = await saved(t23)
    assert kept["reference_solution"] is None and kept["solution_hidden"] is True

    opened = (await _solution(client, headers, v, 23)).json()
    assert opened["explanation"] == t23.grading["reference_solution"] and opened["no_point"] == "solution"
    assert (await saved(t23))["reference_solution"] == t23.grading["reference_solution"]
    copied = await grade(t23, 2)
    assert copied["score"] == 2 and copied["variant_points"] == 1 and copied["no_point"] == "solution"
    assert copied["reference_solution"] == t23.grading["reference_solution"]

    full = await grade(t21, 2)       # полный балл получен — образец открыт сразу
    assert full["variant_points"] == 3 and full["reference_solution"] and full["no_point"] is None
    items = await _review(client, headers, v)
    assert (items[23]["status"], items[23]["score"]) == ("partial", 1)


async def test_solution_opens_only_for_the_owner_of_a_running_variant_after_an_answer(client):
    headers, v = await _start(client, "point-access@example.com")
    t9 = await _task_in_variant(v, 9)
    early = await _solution(client, headers, v, 9)
    assert early.status_code == 409 and "explanation" not in early.text
    assert (await _solution(client, headers, v, 0)).status_code == 422
    await _answer(client, headers, v, t9, "-99999")

    stranger = await login(client, "point-stranger@example.com")
    assert (await _solution(client, stranger, v, 9)).status_code == 404
    await client.post(f"/api/v1/oge/variants/{v['id']}/finish", headers=headers)
    assert (await _solution(client, headers, v, 9)).status_code == 409
    client.cookies.clear()
    assert (await _solution(client, {}, v, 9)).status_code == 401


async def test_solution_seen_in_the_journal_or_in_training_closes_the_point(client):
    headers, v = await _start(client, "point-elsewhere@example.com")
    t9, t10, t12 = [await _task_in_variant(v, n) for n in (9, 10, 12)]
    mistake = (await _answer(client, headers, v, t9, "-99999"))["mistake_id"]
    assert (await client.post(f"/api/v1/mistakes/{mistake}/review", headers=headers)).status_code == 200
    await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t10.id), "answer": "-99999"})
    # уже засчитанный номер тренировка не отнимает
    await _answer(client, headers, v, t12, t12.correct_answer)
    await client.post("/api/v1/oge/answer", headers=headers, json={"task_id": str(t12.id), "answer": "-99999"})

    assert (await _current(client, headers))["no_point"] == {"9": "solution", "10": "solution"}
    for task in (t9, t10):
        assert (await _answer(client, headers, v, task, task.correct_answer))["counted"] is False
    assert (await _current(client, headers))["points"] == 1
    items = await _review(client, headers, v)
    assert (items[10]["status"], items[10]["your_answer"]) == ("wrong", None)   # до просмотра ответа не было


async def test_solution_from_free_practice_closes_the_point(client):
    """Аналог из журнала отправляется через /trainer/submit и может оказаться заданием идущего варианта."""
    headers, v = await _start(client, "point-submit@example.com")
    t9 = await _task_in_variant(v, 9)
    shown = await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": str(t9.id), "answer": "-99999"})
    assert shown.status_code == 200 and shown.json()["correct_answer"] == t9.correct_answer
    late = await _answer(client, headers, v, t9, t9.correct_answer)
    assert late["counted"] is False and late["no_point"] == "solution"


async def test_reference_opened_during_grading_does_not_cancel_the_sent_work(client, monkeypatch):
    headers, v = await _start(client, "point-during@example.com")
    t23 = await _task_in_variant(v, 23)
    body = {"task_id": str(t23.id), "work": WORK, "variant_id": v["id"]}
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1))
    first = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert first["variant_score"] == 1

    async def slow_grader(task, work):       # пока модель проверяет, ученик открывает образец
        assert (await _solution(client, headers, v, 23)).status_code == 200
        return await fake_grader(2)(task, work)

    monkeypatch.setattr(ai_client, "grade_extended", slow_grader)
    sent_before = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert (sent_before["variant_score"], sent_before["variant_points"], sent_before["no_point"]) == (2, 2, None)


async def test_old_work_in_a_new_variant_hides_the_reference_until_checked_again(client):
    headers, v = await _start(client, "point-oldwork@example.com")
    t21 = await _task_in_variant(v, 21)
    async with db_session.AsyncSessionLocal() as db:        # решение из прошлой тренировки, до этого варианта
        user = await db.scalar(select(User).where(User.email == "point-oldwork@example.com"))
        db.add(OgeSubmission(user_id=user.id, task_id=t21.id, work=WORK, max_score=2, ai_used=False, result={
            "score": None, "max_score": 2, "ai_used": False, "verdict": "", "structural": {}, "reference_solution": "образец"}))
        await db.commit()
    saved = (await client.get(f"/api/v1/oge/tasks/{t21.id}/submission", headers=headers)).json()["result"]
    assert saved["reference_solution"] is None and saved["solution_hidden"] is True
    assert (await _solution(client, headers, v, 21)).status_code == 409      # в этом варианте решения ещё не было
    checked = (await client.post("/api/v1/oge/grade", headers=headers,
                                 json={"task_id": str(t21.id), "work": WORK, "variant_id": v["id"]})).json()
    assert checked["solution_hidden"] is True and checked["variant_score"] is None
    assert (await _solution(client, headers, v, 21)).status_code == 200


async def test_full_model_hint_closes_the_point_and_lower_levels_do_not(client, monkeypatch):
    headers, v = await _start(client, "point-hint@example.com")
    t9 = await _task_in_variant(v, 9)
    level = {"value": 3}

    async def model_hint(task, attempts, questions, question):
        return {"hint": "разбор", "level": level["value"], "mistakes": len(attempts), "ai_used": True}

    async def ask():
        assert (await client.post("/api/v1/oge/hint", headers=headers, json={"task_id": str(t9.id)})).status_code == 200
        return (await _current(client, headers))["no_point"]

    for i in range(3):
        await _answer(client, headers, v, t9, f"-9999{i}")
    monkeypatch.setattr(ai_client, "skills_use_model", lambda: True)
    monkeypatch.setattr(ai_client, "task_hint", model_hint)
    assert await ask() == {}
    await _answer(client, headers, v, t9, "-99994")
    monkeypatch.setattr(ai_client, "skills_use_model", lambda: False)
    assert await ask() == {}                       # шаблон четвёртого уровня решения не раскрывает
    monkeypatch.setattr(ai_client, "skills_use_model", lambda: True)
    level["value"] = 4
    assert await ask() == {"9": "solution"}


async def test_simultaneous_answers_and_solution_keep_every_mark(client):
    headers, v = await _start(client, "point-race@example.com")
    t9, t10, t12 = [await _task_in_variant(v, n) for n in (9, 10, 12)]
    await _answer(client, headers, v, t9, "-99999")
    opened, *_ = await asyncio.gather(
        _solution(client, headers, v, 9),
        _answer(client, headers, v, t10, t10.correct_answer),
        _answer(client, headers, v, t12, t12.correct_answer),
    )
    assert opened.status_code == 200
    current = await _current(client, headers)
    assert current["solved"] == [10, 12] and current["no_point"] == {"9": "solution"}


async def test_resent_variant_answer_is_the_same_and_old_variants_still_work(client):
    headers, v = await _start(client, "point-old@example.com")
    t9 = await _task_in_variant(v, 9)
    async with db_session.AsyncSessionLocal() as db:       # вариант, начатый до правила: отметок нет
        session = await db.get(LearningSession, uuid.UUID(v["id"]))
        session.plan = {k: value for k, value in session.plan.items() if k != "seen"}
        await db.commit()
    key = {"Idempotency-Key": str(uuid.uuid4())}
    first = await _answer(client, headers, v, t9, t9.correct_answer, **key)
    assert first["counted"] is True and await _answer(client, headers, v, t9, t9.correct_answer, **key) == first
    assert (await _current(client, headers))["points"] == 1


async def test_flag_off_closes_the_solution_of_a_running_variant(client, monkeypatch):
    headers, v = await _start(client, "point-flag@example.com")
    await _answer(client, headers, v, await _task_in_variant(v, 9), "-99999")
    monkeypatch.setattr(settings, "oge_tasks_enabled", False)
    closed = await _solution(client, headers, v, 9)
    assert closed.status_code == 404 and "explanation" not in closed.text
    monkeypatch.setattr(settings, "oge_tasks_enabled", True)
    assert (await _current(client, headers))["no_point"] == {}           # отказ отметку не ставит
    assert (await _solution(client, headers, v, 9)).status_code == 200   # закрывал именно флаг


async def test_part2_work_without_a_score_gets_no_point_after_the_reference(client, monkeypatch):
    headers, v = await _start(client, "point-ungraded@example.com")
    t22 = await _task_in_variant(v, 22)
    body = {"task_id": str(t22.id), "work": WORK, "variant_id": v["id"]}
    assert (await _solution(client, headers, v, 22)).status_code == 409      # до первой проверки образца нет

    ungraded = await client.post("/api/v1/oge/grade", headers=headers, json=body)   # модели нет: решение без оценки
    assert ungraded.json()["score"] is None and ungraded.json()["solution_hidden"] is True
    assert json.dumps(t22.grading["reference_solution"], ensure_ascii=False) not in ungraded.text
    assert (await _current(client, headers))["part2"] == {"22": None}

    assert (await _solution(client, headers, v, 22)).json()["no_point"] == "solution"
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(2))
    copied = (await client.post("/api/v1/oge/grade", headers=headers, json=body)).json()
    assert (copied["score"], copied["variant_points"], copied["no_point"]) == (2, 0, "solution")
    current = await _current(client, headers)
    assert current["points"] == 0 and 22 not in current["solved"] and current["no_point"] == {"22": "solution"}
    items = await _review(client, headers, v)
    assert (items[22]["status"], items[22]["score"]) == ("wrong", 0)


async def test_reference_seen_in_training_closes_the_part2_point_and_old_work_hides_it(client, monkeypatch):
    headers, old = await _start(client, "point-part2-training@example.com")
    t21, t23 = await _task_in_variant(old, 21), await _task_in_variant(old, 23)
    await client.post(f"/api/v1/oge/variants/{old['id']}/finish", headers=headers)
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(1))

    async def grade(task, **extra):
        resp = await client.post("/api/v1/oge/grade", headers=headers, json={"task_id": str(task.id), "work": WORK, **extra})
        assert resp.status_code == 200
        return resp.json()

    async def saved(task):
        return (await client.get(f"/api/v1/oge/tasks/{task.id}/submission", headers=headers)).json()["result"]

    assert (await grade(t23))["reference_solution"] and (await saved(t23))["reference_solution"]   # варианта нет — открыт
    # то же задание попало в новый вариант: сохранённое решение приходит без образца
    v = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    async with db_session.AsyncSessionLocal() as db:
        session = await db.get(LearningSession, uuid.UUID(v["id"]))
        session.plan = {**session.plan, "tasks": {**session.plan["tasks"], "21": str(t21.id), "23": str(t23.id)}}
        await db.commit()
    hidden = await saved(t23)
    assert hidden["reference_solution"] is None and hidden["solution_hidden"] is True

    assert (await grade(t21, variant_id=v["id"]))["variant_points"] == 1
    for task in (t21, t23):                                                # образец показан в тренировке по номерам
        assert (await grade(task))["reference_solution"]
    assert (await _current(client, headers))["no_point"] == {"21": "solution", "23": "solution"}
    monkeypatch.setattr(ai_client, "grade_extended", fake_grader(2))
    for task in (t21, t23):
        assert (await grade(task, variant_id=v["id"]))["variant_points"] == 1    # балл до просмотра остался, новых нет


async def test_review_keeps_the_last_answer_before_the_solution_and_the_first_choice(client):
    headers, v = await _start(client, "point-review@example.com")
    t7, t9 = await _task_in_variant(v, 7), await _task_in_variant(v, 9)
    for value in ("-99991", "-99992"):
        await _answer(client, headers, v, t9, value)
    wrong = [n for n in map(str, range(1, len(t7.options) + 1)) if not task_answer_matches(n, t7.correct_answer, t7.options)]
    right = next(n for n in map(str, range(1, len(t7.options) + 1)) if n not in wrong)
    await _answer(client, headers, v, t7, wrong[0])
    for number in (7, 9):
        assert (await _solution(client, headers, v, number)).json()["no_point"] == "solution"
    await _answer(client, headers, v, t9, "-99993")
    for value in (wrong[1], right):
        assert (await _answer(client, headers, v, t7, value))["counted"] is False
    items = await _review(client, headers, v)
    assert (items[9]["status"], items[9]["your_answer"]) == ("wrong", "-99992")
    assert (items[7]["status"], items[7]["your_answer"]) == ("wrong", wrong[0])


async def test_solution_is_closed_in_an_abandoned_variant_and_opens_in_an_old_one(client):
    headers, v = await _start(client, "point-abandoned@example.com")
    await _answer(client, headers, v, await _task_in_variant(v, 9), "-99999")
    fresh = (await client.post("/api/v1/oge/variants", headers=headers)).json()
    assert (await _solution(client, headers, v, 9)).status_code == 409        # прошлый вариант закрыт новым

    async with db_session.AsyncSessionLocal() as db:   # начат до правила и до части 2: отметок нет, номера 1–19
        session = await db.get(LearningSession, uuid.UUID(fresh["id"]))
        session.plan = {"context": session.plan["context"], "answers": {},
                        "tasks": {n: i for n, i in session.plan["tasks"].items() if int(n) < 20}}
        await db.commit()
    assert (await _solution(client, headers, fresh, 20)).status_code == 404
    await _answer(client, headers, fresh, await _task_in_variant(fresh, 9), "-99999")
    assert (await _solution(client, headers, fresh, 9)).status_code == 200
    assert (await _current(client, headers))["no_point"] == {"9": "solution"}


async def test_answer_racing_with_its_own_solution_has_one_outcome(client):
    headers, v = await _start(client, "point-same-race@example.com")
    tasks = [await _task_in_variant(v, n) for n in (6, 8, 9, 10)]
    for task in tasks:
        await _answer(client, headers, v, task, "-99999")
    counted = []
    for task in tasks:
        out, opened = await asyncio.gather(_answer(client, headers, v, task, task.correct_answer),
                                           _solution(client, headers, v, task.oge_number))
        assert opened.status_code == 200
        assert out["counted"] is (out["no_point"] is None)
        # решение открылось без потери балла, только если ответ уже был засчитан
        assert (opened.json()["no_point"] is None) is out["counted"]
        if out["counted"]:
            counted.append(task.oge_number)
    current = await _current(client, headers)
    assert current["solved"] == counted and current["points"] == len(counted)
    assert set(current["no_point"]) == {str(t.oge_number) for t in tasks} - {str(n) for n in counted}


async def test_resent_answer_keeps_its_point_after_the_solution_is_opened(client):
    headers, v = await _start(client, "point-resend@example.com")
    t9 = await _task_in_variant(v, 9)
    key = {"Idempotency-Key": str(uuid.uuid4())}
    first = await _answer(client, headers, v, t9, t9.correct_answer, **key)
    assert (await _solution(client, headers, v, 9)).json()["no_point"] is None
    assert await _answer(client, headers, v, t9, t9.correct_answer, **key) == first and first["counted"] is True
    assert (await _current(client, headers))["points"] == 1


# --- Ключ повтора (гипотеза E3, docs/qa/e3-answers-bad-network.md) -------------------------------------------------

async def _attempts(task_id) -> int:
    async with db_session.AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(TaskAttempt).where(TaskAttempt.task_id == task_id))


async def test_resent_answer_with_the_same_key_is_recorded_once(client):
    headers = await login(client, "e3-repeat@example.com")
    t = await oge_task(9)
    key = {**headers, "Idempotency-Key": str(uuid.uuid4())}
    body = {"task_id": str(t.id), "answer": t.correct_answer}
    before = await _attempts(t.id)
    first = await client.post("/api/v1/oge/answer", headers=key, json=body)
    again = await client.post("/api/v1/oge/answer", headers=key, json=body)
    assert first.status_code == again.status_code == 200
    assert again.json() == first.json() and first.json()["xp_awarded"] > 0   # тот же вердикт и те же XP, без нового начисления
    assert await _attempts(t.id) == before + 1


async def test_simultaneous_requests_with_one_key_make_one_attempt(client):
    """Первый запрос задержан обрывом и приходит вместе с повтором: уникальный индекс держит второй до конца первого."""
    headers = await login(client, "e3-race@example.com")
    t = await oge_task(10)
    key = {**headers, "Idempotency-Key": str(uuid.uuid4())}
    body = {"task_id": str(t.id), "answer": "12345"}
    before = await _attempts(t.id)
    a, b = await asyncio.gather(*(client.post("/api/v1/oge/answer", headers=key, json=body) for _ in range(2)))
    assert a.status_code == b.status_code == 200 and a.json() == b.json()
    assert await _attempts(t.id) == before + 1


async def test_new_key_or_no_key_is_a_new_attempt_and_keys_are_per_student(client):
    t = await oge_task(11)
    body = {"task_id": str(t.id), "answer": "1"}
    shared = str(uuid.uuid4())
    before = await _attempts(t.id)
    for email in ("e3-one@example.com", "e3-two@example.com"):     # тот же ключ у другого ученика — его собственный
        headers = await login(client, email)
        assert (await client.post("/api/v1/oge/answer", headers={**headers, "Idempotency-Key": shared}, json=body)).status_code == 200
    headers = await login(client, "e3-one@example.com")
    assert (await client.post("/api/v1/oge/answer", headers={**headers, "Idempotency-Key": str(uuid.uuid4())}, json=body)).status_code == 200
    assert (await client.post("/api/v1/oge/answer", headers=headers, json=body)).status_code == 200     # старый клиент без ключа
    assert (await client.post("/api/v1/oge/answer", headers=headers, json=body)).status_code == 200
    assert await _attempts(t.id) == before + 5


async def test_failed_request_does_not_use_up_the_key_and_bad_key_is_rejected(client):
    headers = await login(client, "e3-fail@example.com")
    t20, t9 = await oge_task(20), await oge_task(9)
    key = {**headers, "Idempotency-Key": str(uuid.uuid4())}
    assert (await client.post("/api/v1/oge/answer", headers=key, json={"task_id": str(t20.id), "answer": "1"})).status_code == 422
    before = await _attempts(t9.id)
    assert (await client.post("/api/v1/oge/answer", headers=key, json={"task_id": str(t9.id), "answer": "1"})).status_code == 200
    assert await _attempts(t9.id) == before + 1
    bad = {**headers, "Idempotency-Key": "not-a-uuid"}
    assert (await client.post("/api/v1/oge/answer", headers=bad, json={"task_id": str(t9.id), "answer": "1"})).status_code == 422


async def test_old_keys_are_purged():
    from datetime import datetime, timedelta, timezone
    from app.core.idempotency import purge_old_keys
    from app.models.idempotency import IdempotencyKey
    async with db_session.AsyncSessionLocal() as db:
        user = User(email="e3-purge@example.com", password_hash="x", grade=9)
        db.add(user)
        await db.flush()
        db.add(IdempotencyKey(user_id=user.id, key=uuid.uuid4(), scope="oge_answer", response={},
                              created_at=datetime.now(timezone.utc) - timedelta(hours=25)))
        db.add(IdempotencyKey(user_id=user.id, key=uuid.uuid4(), scope="oge_answer", response={}))
        await db.commit()
    assert await purge_old_keys() == 1
