"""Журнал ошибок по карточкам занятий «Пути» (app/core/card_mistakes.py): запись в занятии, разбор, похожая карточка,
«Пятиминутка» и закрытие со следующего дня. Движок Валентины подменён, как в tests/test_lesson_cards.py."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.api.v1.daily import MODE
from app.core import ai_client, card_mistakes
from app.core.student_context import build_student_context
from app.db.session import AsyncSessionLocal
from app.models.practice import PracticeAttempt
from app.models.progress import Mistake, XpEvent
from app.models.session import LearningSession
from app.models.trainer import TrainerTask
from app.models.user import User
from app.weekly_recap import collect_recap
from tests.test_learning import _path_tasks  # noqa: F401 — пул нашего банка: им добирается «Пятиминутка»
from tests.test_lesson_cards import TARGET, answer, engine, headers, post, step_of  # noqa: F401

J = "/api/v1/mistakes"


async def training(client, headers):
    """Занятие по «Уравнениям», доведённое до первого задания тренировки (чек весь неверный)."""
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    lid = step["id"]
    while step["phase"] == "check":
        await answer(client, headers, lid, step, "1")
        step = await step_of(client, headers, lid)
    if step["phase"] == "branch":          # второе занятие продолжается прямо с тренировки
        step = await post(client, headers, f"/api/v1/lessons/{lid}/action", {"action": "intro_done"})
    return lid, step


async def journal(client, headers, status="active"):
    return (await client.get(f"{J}?status={status}", headers=headers)).json()


async def one_mistake(client, headers, days_ago=1):
    """Одна ошибка по карточке, сделанная days_ago дней назад; занятие закончено."""
    lid, step = await training(client, headers)
    out = await answer(client, headers, lid, step, "1")
    await post(client, headers, f"/api/v1/lessons/{lid}/finish")
    if days_ago:
        await age(days_ago)
    return out["mistake_id"], step["card"]


async def age(days):
    async with AsyncSessionLocal() as db:
        await db.execute(update(Mistake).values(created_at=datetime.now(timezone.utc) - timedelta(days=days), last_wrong_at=None))
        await db.commit()


async def rows(model):
    async with AsyncSessionLocal() as db:
        return (await db.scalars(select(model))).all()


# --- Запись в занятии ---------------------------------------------------------------------------------------------


async def test_check_is_scouting_and_training_opens_one_mistake_per_skill(client, headers, engine):
    lid, step = await training(client, headers)
    assert await journal(client, headers) == []                               # четыре неверных в чеке — не ошибки
    first = await answer(client, headers, lid, step, "1")
    assert first["mistake_id"]
    first_card = step["card"]
    again = await answer(client, headers, lid, step, "7", retry=True)         # «Ещё раз» после разбора не закрывает
    assert again["is_correct"] is True and again["mistakes_fixed"] == 0
    step = await step_of(client, headers, lid)
    second = await answer(client, headers, lid, step, "1")                    # другая карточка того же навыка
    assert second["mistake_id"] == first["mistake_id"]
    items = await journal(client, headers)
    assert len(items) == 1
    m = items[0]
    assert m["task_id"] is None and m["question"] == first_card["statement"] and m["submitted_answer"] == "1"
    assert m["oge_number"] == 9 and m["subtopic"] == "навык" and m["topic"] == "Уравнения" and m["status"] == "open"
    assert m["card"]["id"] == first_card["id"] and "skill_id" not in m["card"] and "ctx" not in str(m)
    summary = await post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["mistakes_opened"] == 1 and summary["mistakes_fixed"] == 0
    assert (await client.get("/api/v1/progress/me", headers=headers)).json()["open_mistakes"] == 1


async def test_same_day_answer_does_not_close_next_day_does_once(client, headers, engine):
    lid, step = await training(client, headers)
    await answer(client, headers, lid, step, "1")
    step = await step_of(client, headers, lid)
    assert (await answer(client, headers, lid, step, "7"))["mistakes_fixed"] == 0      # сегодня рано
    await age(1)
    step = await step_of(client, headers, lid)
    out = await answer(client, headers, lid, step, "7")
    assert out["mistakes_fixed"] == 1 and out["xp_awarded"] == 10 + 5 + 20
    step = await step_of(client, headers, lid)
    assert (await answer(client, headers, lid, step, "7"))["mistakes_fixed"] == 0
    summary = await post(client, headers, f"/api/v1/lessons/{lid}/finish")
    assert summary["mistakes_opened"] == 1 and summary["mistakes_fixed"] == 1
    assert [e.amount for e in await rows(XpEvent) if e.reason == "mistake_fixed"] == [20]
    assert await journal(client, headers) == [] and len(await journal(client, headers, "fixed")) == 1
    # закрыта — следующая ошибка того же навыка заводит новую запись
    lid, step = await training(client, headers)
    assert (await answer(client, headers, lid, step, "1"))["mistake_id"]
    assert len(await journal(client, headers, "all")) == 2


async def test_check_answers_do_not_close(client, headers, engine):
    await one_mistake(client, headers, days_ago=2)
    # прошлое занятие отложено — новое начинается с чека, а не продолжается с тренировки
    async with AsyncSessionLocal() as db:
        lesson = await db.scalar(select(LearningSession))
        lesson.plan = {**lesson.plan, "outcome": "stuck"}
        await db.commit()
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    assert step["phase"] == "check"
    while step["phase"] == "check":
        await answer(client, headers, step["id"], step, "7")
        step = await step_of(client, headers, step["id"])
    assert len(await journal(client, headers)) == 1


@pytest.mark.parametrize("tz,made,now,ready", [
    ("Europe/Moscow", "2026-12-30T16:00", "2026-12-31T13:00", True),       # вчера в 19:00, сегодня в 16:00 — меньше суток
    ("Europe/Moscow", "2026-12-31T06:00", "2026-12-31T20:30", False),      # тот же московский день
    ("Asia/Vladivostok", "2026-12-31T06:00", "2026-12-31T20:30", True),    # во Владивостоке уже следующий
    ("Не/Зона", "2026-12-31T06:00", "2026-12-31T20:30", False),            # сломанный пояс — как московский
])
def test_day_boundary_follows_student_timezone(tz, made, now, ready):
    made, now = (datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for x in (made, now))
    assert (made < card_mistakes.fixable_before(User(timezone=tz), now)) is ready


# --- Журнал -------------------------------------------------------------------------------------------------------


async def test_review_shows_rule_and_similar_card_and_answer_closes(client, headers, engine):
    mid, card = await one_mistake(client, headers)
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["mistake"]["status"] == "reviewed" and review["correct_answer"] == "" and review["analog_task"] is None
    assert review["theory"]["rule"] and review["example"]["explanation"] == "$x=1$" and review["unavailable"] is False
    repeat = review["analog_card"]
    assert repeat["id"] != card["id"] and "ctx" not in str(review) and "секрет" not in str(review)
    call = engine.cards()[-1]
    assert call["skill_id"] == TARGET and card["id"] in call["seen"] and any(s.startswith("w-") for s in call["seen"])
    # карточка одна и та же, пока на неё не ответили
    assert (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]["id"] == repeat["id"]
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": "kb:чужая", "answer": "7"}, expect=409)
    out = await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"})
    assert out["is_correct"] and out["mistakes_fixed"] == 1 and out["xp_awarded"] == 35
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"}, expect=409)
    fixed = (await journal(client, headers, "fixed"))[0]
    assert fixed["id"] == mid and fixed["fixed_at"]
    after = await post(client, headers, f"{J}/{mid}/review")                  # закрытую можно перечитать, но не решать
    assert after["mistake"]["status"] == "fixed" and after["analog_card"] is None


async def test_wrong_or_too_early_answer_keeps_mistake_and_gives_another_card(client, headers, engine):
    mid, _ = await one_mistake(client, headers, days_ago=0)
    first = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    early = await post(client, headers, f"{J}/{mid}/answer", {"card_id": first["id"], "answer": "7"})
    assert early["is_correct"] and early["mistakes_fixed"] == 0               # верно, но сегодня рано
    await age(1)
    second = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    assert second["id"] != first["id"]
    wrong = await post(client, headers, f"{J}/{mid}/answer", {"card_id": second["id"], "answer": "1"})
    assert not wrong["is_correct"] and wrong["verdict"] and wrong["hint"] and wrong["mistakes_fixed"] == 0
    # ошибся снова — «завтра» отсчитывается заново
    after = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    assert (await post(client, headers, f"{J}/{mid}/answer", {"card_id": after["id"], "answer": "7"}))["mistakes_fixed"] == 0
    items = await journal(client, headers)
    assert [m["id"] for m in items] == [mid]
    third = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    assert third["id"] not in (first["id"], second["id"], after["id"])


async def test_repeat_card_already_met_in_a_lesson_is_replaced(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    first = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        db.add(PracticeAttempt(user_id=user.id, number=9, task_id=first["id"], skill_id=TARGET, answer="1", assessment="incorrect"))
        await db.commit()
    assert (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]["id"] != first["id"]


async def test_card_seen_since_the_mistake_does_not_close(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        db.add(PracticeAttempt(user_id=user.id, number=9, task_id=repeat["id"], skill_id=TARGET, answer="1", assessment="incorrect"))
        await db.commit()
    out = await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"})
    assert out["is_correct"] and out["mistakes_fixed"] == 0


async def test_old_cards_come_back_when_new_ones_run_out(client, headers, engine):
    mid, card = await one_mistake(client, headers)
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        db.add_all([PracticeAttempt(user_id=user.id, number=9, task_id=f"kb:old:{i}", skill_id=TARGET, answer="1",
                                    assessment="incorrect", created_at=datetime.now(timezone.utc) - timedelta(days=9))
                    for i in range(5)])
        await db.commit()
    engine.max_seen = 11                               # невиденных нет: в запасе только пять карточек из прошлого
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["analog_card"] and "kb:old:1" not in engine.cards()[-1]["seen"] and card["id"] in engine.cards()[-1]["seen"]


async def test_engine_down_keeps_journal_and_lesson_state(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    engine.down = True
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["unavailable"] is True and review["analog_card"] is None and review["mistake"]["status"] == "open"
    engine.down = False
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    engine.down = True
    before = len(await rows(PracticeAttempt))
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"}, expect=503)
    assert len(await rows(PracticeAttempt)) == before
    engine.down = False
    assert (await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"}))["mistakes_fixed"] == 1


async def test_retired_card_is_replaced_not_stuck(client, headers, engine, monkeypatch):
    mid, _ = await one_mistake(client, headers)
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]

    async def retired(path, payload=None):
        if path == "check":
            raise ai_client.PracticeRejected("Задание не найдено")
        return await engine(path, payload)
    monkeypatch.setattr(ai_client, "practice", retired)
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"}, expect=409)
    assert (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]["id"] != repeat["id"]


async def test_foreign_mistake_is_404(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    creds = {"email": "other-cards@example.com", "password": "testpassword123"}
    await client.post("/api/v1/auth/register", json={**creds, "grade": 9, "parental_consent": True})
    token = (await client.post("/api/v1/auth/login", json=creds)).json()["access_token"]
    client.cookies.clear()
    other = {"Authorization": f"Bearer {token}"}
    await post(client, other, f"{J}/{mid}/review", expect=404)
    await post(client, other, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"}, expect=404)
    assert await journal(client, other) == []


async def test_control_group_gets_card_without_help(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).values(experiment_group="control"))
        await db.commit()
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["theory"] is None and review["example"] is None and review["analog_card"]["statement"]
    out = await post(client, headers, f"{J}/{mid}/answer", {"card_id": review["analog_card"]["id"], "answer": "1"})
    assert out["is_correct"] is False and not out["hint"] and out["lesson"] is None


# --- «Пятиминутка», итог недели, помощник, удаление -----------------------------------------------------------------


async def daily(client, headers):
    resp = await client.get("/api/v1/daily", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_daily_brings_similar_card_next_day_and_closes(client, headers, engine):
    mid, card = await one_mistake(client, headers)
    d = await daily(client, headers)
    first = d["tasks"][0]
    assert first["source"] == "card" and first["reason"] == "mistake" and first["card"]["id"] == first["id"] != card["id"]
    assert len(d["tasks"]) <= 5 and sum(t["source"] == "card" for t in d["tasks"]) == 1 and "ctx" not in str(d)
    # в журнале та же карточка: решать её дважды не придётся
    assert (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]["id"] == first["id"]
    out = await post(client, headers, "/api/v1/daily/answer", {"task_id": first["id"], "answer": "7"})
    assert out["is_correct"] and out["mistakes_fixed"] == 1 and out["xp_awarded"] == 35 and out["done"] == 1
    await post(client, headers, "/api/v1/daily/answer", {"task_id": first["id"], "answer": "7"}, expect=409)
    assert (await daily(client, headers))["tasks"][0]["answered"] is True
    assert await journal(client, headers) == []


async def test_daily_skips_todays_mistake_and_survives_engine_down(client, headers, engine):
    async with AsyncSessionLocal() as db:      # чем добрать набор без карточек; удалит _path_tasks
        db.add(TrainerTask(subject="math", topic="Уравнения", difficulty=1, question="Реши $x=1$.", correct_answer="1",
                           explanation="", source="generated", oge_number=9))
        await db.commit()
    await one_mistake(client, headers, days_ago=0)
    assert all(t["source"] != "card" for t in (await daily(client, headers))["tasks"])
    async with AsyncSessionLocal() as db:
        for s in (await db.scalars(select(LearningSession).where(LearningSession.mode == MODE))).all():
            await db.delete(s)
        await db.commit()
    await age(1)
    engine.down = True
    tasks = (await daily(client, headers))["tasks"]
    assert tasks and all(t["source"] != "card" for t in tasks)


@pytest.mark.parametrize("error", [ai_client.PracticeRejected("Задание не найдено"), ai_client.AIServiceError("down")])
async def test_daily_drops_card_that_cannot_be_checked(client, headers, engine, monkeypatch, error):
    """Карточку сняли или сервис лежит — набор короче, серия от чужого сервиса не зависит. Ошибка остаётся в журнале."""
    async with AsyncSessionLocal() as db:      # чем добрать набор без карточек; удалит _path_tasks
        db.add(TrainerTask(subject="math", topic="Уравнения", difficulty=1, question="Реши $x=1$.", correct_answer="1",
                           explanation="", source="generated", oge_number=9))
        await db.commit()
    await one_mistake(client, headers)
    d = await daily(client, headers)
    assert len(d["tasks"]) == 2

    async def retired(path, payload=None):
        raise error
    monkeypatch.setattr(ai_client, "practice", retired)
    await post(client, headers, "/api/v1/daily/answer", {"task_id": d["tasks"][0]["id"], "answer": "7"}, expect=409)
    after = await daily(client, headers)
    assert [t["id"] for t in after["tasks"]] == [t["id"] for t in d["tasks"][1:]]
    out = await post(client, headers, "/api/v1/daily/answer", {"task_id": after["tasks"][0]["id"], "answer": "1"})
    assert out["completed"] and out["streak"] == 1 and len(await journal(client, headers)) == 1


async def test_card_solved_in_journal_is_answered_in_daily(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    key = (await daily(client, headers))["tasks"][0]["id"]
    await post(client, headers, f"{J}/{mid}/review")
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": key, "answer": "7"})
    d = await daily(client, headers)
    assert d["tasks"][0]["answered"] is True and d["done"] == 1


def like_the_real_engine(engine, monkeypatch, size=40):
    """Настоящий движок выбирает детерминированно: первую карточку навыка, которой нет в seen."""
    async def call(path, payload=None):
        out = await engine(path, payload)
        if path == "lesson_card":
            free = [i for i in range(size) if f"kb:{payload['skill_id']}:{i}" not in payload["seen"]]
            if not free:
                return {"task": None}
            cid = f"kb:{payload['skill_id']}:{free[0]}"
            out["task"].update(id=cid, context_token=f"ctx-{cid}")
        return out
    monkeypatch.setattr(ai_client, "practice", call)


@pytest.mark.parametrize("fresh,value", [(False, "1"), (True, "1"), (False, "7")])      # «7» закрывает ошибку — карточка всё ещё в наборе
async def test_lesson_does_not_give_the_card_waiting_in_daily(client, headers, engine, monkeypatch, fresh, value):
    like_the_real_engine(engine, monkeypatch)
    await one_mistake(client, headers)
    waiting = (await daily(client, headers))["tasks"][0]["id"]
    if fresh:                       # прошлое занятие отложено — новое начинается с чека
        async with AsyncSessionLocal() as db:
            lesson = await db.scalar(select(LearningSession).where(LearningSession.mode == "lesson"))
            lesson.plan = {**lesson.plan, "outcome": "stuck"}
            await db.commit()
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    given = []
    while step["card"]:
        given.append(step["card"]["id"])
        await answer(client, headers, step["id"], step, value)
        step = await step_of(client, headers, step["id"])
    assert given and waiting not in given


async def test_lesson_does_not_show_the_solution_of_the_waiting_card(client, headers, engine):
    await one_mistake(client, headers)
    engine.worked_id = (await daily(client, headers))["tasks"][0]["id"]
    async with AsyncSessionLocal() as db:
        lesson = await db.scalar(select(LearningSession).where(LearningSession.mode == "lesson"))
        lesson.plan = {**lesson.plan, "outcome": "stuck"}
        await db.commit()
    step = await post(client, headers, "/api/v1/lessons", {"topic": "Уравнения"})
    while step["phase"] == "check":
        await answer(client, headers, step["id"], step, "1")
        step = await step_of(client, headers, step["id"])
    assert step["phase"] == "branch" and "theory" in str(step) and "$x=1$" not in str(step)
    engine.worked_id = "kb:другая"          # обычный пример виден и запомнен: ошибку эта карточка уже не закроет
    step = await post(client, headers, f"/api/v1/lessons/{step['id']}/action", {"action": "explain_again"})
    assert "$x=1$" in str(step)
    assert "kb:другая" in (await rows(Mistake))[0].repeat_card["shown"]


async def test_wrong_daily_card_after_the_mistake_is_closed_opens_a_new_one(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    waiting = (await daily(client, headers))["tasks"][0]["id"]
    _, step = await training(client, headers)
    assert (await answer(client, headers, step["id"], step, "7"))["mistakes_fixed"] == 1
    await post(client, headers, "/api/v1/daily/answer", {"task_id": waiting, "answer": "1"})
    items = await journal(client, headers)
    assert len(items) == 1 and items[0]["id"] != mid and items[0]["card"]["id"] == waiting


@pytest.mark.parametrize("stage", ["control", "review"])
async def test_mistake_in_control_and_review_goes_to_journal(client, headers, engine, stage):
    _, step = await training(client, headers)
    async with AsyncSessionLocal() as db:
        lesson = await db.scalar(select(LearningSession))
        lesson.plan = {**lesson.plan, "phase": stage, stage: {"results": []},
                       "pending": {**lesson.plan["pending"], "stage": stage}}
        await db.commit()
    assert (await answer(client, headers, step["id"], step, "1"))["mistake_id"]
    assert len(await journal(client, headers)) == 1


async def test_daily_does_not_take_the_card_open_in_a_lesson(client, headers, engine, monkeypatch):
    like_the_real_engine(engine, monkeypatch)
    await one_mistake(client, headers)
    _, step = await training(client, headers)
    first = (await daily(client, headers))["tasks"][0]
    assert first["source"] == "card" and first["id"] != step["card"]["id"]


@pytest.mark.parametrize("stage,value", [("training", "7"), ("training", "1"), ("check", "7")])
async def test_last_card_met_in_a_lesson_is_not_asked_again_in_daily(client, headers, engine, stage, value):
    """Других карточек не осталось, и занятие дало ту, что ждёт в «Пятиминутке»: ответ засчитан и там."""
    await one_mistake(client, headers)
    d = await daily(client, headers)
    waiting = d["tasks"][0]
    _, step = await training(client, headers)
    async with AsyncSessionLocal() as db:
        lesson = await db.scalar(select(LearningSession).where(LearningSession.id == uuid.UUID(step["id"])))
        plan = {**lesson.plan, "pending": {**lesson.plan["pending"], "task_id": waiting["id"], "stage": stage,
                                           "card": {**lesson.plan["pending"]["card"], "id": waiting["id"]}}}
        lesson.plan = {**plan, "phase": stage, "check": {"results": [], "tasks": []}}
        await db.commit()
    out = await answer(client, headers, step["id"], {"card": waiting["card"]}, value)
    after = await daily(client, headers)
    if stage == "check":        # верность ответа в чеке не раскрываем: карточки в наборе больше нет
        assert waiting["id"] not in [t["id"] for t in after["tasks"]] and out["is_correct"] is None
    else:
        assert after["tasks"][0]["answered"] is (value == "7") and out["mistakes_fixed"] == (value == "7")


async def test_wrong_card_in_daily_explains_and_keeps_mistake(client, headers, engine):
    await one_mistake(client, headers)
    key = (await daily(client, headers))["tasks"][0]["id"]
    out = await post(client, headers, "/api/v1/daily/answer", {"task_id": key, "answer": "1"})
    assert not out["is_correct"] and out["verdict"] and out["hint"] and out["lesson"]["rule"] and out["mistakes_fixed"] == 0
    assert len(await journal(client, headers)) == 1


async def test_daily_card_for_control_group_has_no_help(client, headers, engine):
    await one_mistake(client, headers)
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).values(experiment_group="control"))
        await db.commit()
    first = (await daily(client, headers))["tasks"][0]
    assert first["card"]["statement"]
    out = await post(client, headers, "/api/v1/daily/answer", {"task_id": first["id"], "answer": "1"})
    assert out["is_correct"] is False and not out["hint"] and out["lesson"] is None


async def test_todays_plan_from_the_previous_version_opens(client, headers, engine):
    """Набор, собранный до выкладки: ключа cards в плане нет."""
    async with AsyncSessionLocal() as db:
        db.add(TrainerTask(subject="math", topic="Уравнения", difficulty=1, question="Реши $x=1$.", correct_answer="1",
                           explanation="", source="generated", oge_number=9))
        await db.commit()
    before = await daily(client, headers)
    async with AsyncSessionLocal() as db:
        s = await db.scalar(select(LearningSession).where(LearningSession.mode == MODE))
        s.plan = {k: v for k, v in s.plan.items() if k != "cards"}
        await db.commit()
    assert await daily(client, headers) == before
    out = await post(client, headers, "/api/v1/daily/answer", {"task_id": before["tasks"][0]["id"], "answer": "1"})
    assert out["is_correct"] and out["completed"]


# --- Показанное решение и одновременные запросы -----------------------------------------------------------------------


async def test_card_being_solved_is_never_shown_as_example(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    key = (await daily(client, headers))["tasks"][0]["id"]
    engine.worked_id = key                                        # движок выбрал примером выданную карточку
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["example"] is None and review["theory"]["rule"] and review["analog_card"]["id"] == key


async def test_example_does_not_come_back_as_task_and_does_not_close(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    engine.worked_id = "kb:пример"
    first = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": first["id"], "answer": "1"})
    await age(1)
    await daily(client, headers)
    assert "kb:пример" in engine.cards()[-1]["seen"]             # на следующий день пример всё ещё под запретом
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        attempt = PracticeAttempt(id=uuid.uuid4(), user_id=user.id, number=9, task_id="kb:пример", skill_id=TARGET, answer="7",
                                  assessment="correct", assisted=False)
        db.add(attempt)
        assert await card_mistakes.close_mistake(db, user, attempt, datetime.now(timezone.utc), 1.0) == (0, 0)


async def test_lesson_example_is_not_given_as_similar_card(client, headers, engine):
    await one_mistake(client, headers)
    await daily(client, headers)
    assert any(s.startswith("w-") for s in engine.cards()[-1]["seen"])    # разобранная в занятии карточка


async def test_assisted_or_retried_answer_does_not_close_old_mistake(client, headers, engine):
    lid, step = await training(client, headers)
    await answer(client, headers, lid, step, "1")
    await age(2)
    out = await answer(client, headers, lid, step, "7", retry=True)
    assert out["is_correct"] and out["mistakes_fixed"] == 0
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        attempt = PracticeAttempt(id=uuid.uuid4(), user_id=user.id, number=9, task_id="kb:новая", skill_id=TARGET, answer="7",
                                  assessment="correct", assisted=True)
        db.add(attempt)
        assert await card_mistakes.close_mistake(db, user, attempt, datetime.now(timezone.utc), 1.0) == (0, 0)


async def test_slow_review_does_not_reopen_closed_mistake(client, headers, engine, monkeypatch):
    """Пока разбор ждал движок, ошибку закрыли верным ответом: разбор не возвращает её в работу."""
    mid, _ = await one_mistake(client, headers)

    async def closes_meanwhile(path, payload=None):
        if path == "lesson_card":
            async with AsyncSessionLocal() as db:
                await db.execute(update(Mistake).values(status="fixed", fixed_at=datetime.now(timezone.utc), repeat_card=None))
                await db.commit()
        return await engine(path, payload)
    monkeypatch.setattr(ai_client, "practice", closes_meanwhile)
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["mistake"]["status"] == "fixed" and review["analog_card"] is None
    assert (await rows(Mistake))[0].status == "fixed"


async def test_double_click_counts_once(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    card = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    before = len(await rows(PracticeAttempt))
    replies = await asyncio.gather(*(client.post(f"{J}/{mid}/answer", headers=headers, json={"card_id": card["id"], "answer": "7"})
                                     for _ in range(3)))
    assert sorted(r.status_code for r in replies) == [200, 409, 409]
    assert len(await rows(PracticeAttempt)) == before + 1
    assert [e.amount for e in await rows(XpEvent) if e.reason == "mistake_fixed"] == [20]


async def test_skill_gone_from_bank_is_not_a_temporary_failure(client, headers, engine, monkeypatch):
    mid, _ = await one_mistake(client, headers)

    async def gone(path, payload=None):
        raise ai_client.PracticeRejected("Этот навык недоступен для выбранного номера.")
    monkeypatch.setattr(ai_client, "practice", gone)
    review = await post(client, headers, f"{J}/{mid}/review")
    assert review["unavailable"] is False and review["analog_card"] is None


async def test_recap_and_assistant_context_know_card_mistakes(client, headers, engine):
    await one_mistake(client, headers)
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User))
        user.created_at = datetime.now(timezone.utc) - timedelta(days=30)
        recap = await collect_recap(db, user, datetime.now(timezone.utc))
        context = await build_student_context(db, user, "math")
    assert recap.mistake_topics == ["№9 · навык"]
    assert context["recent_mistakes"] == ["Уравнения: «Реши $x+3=10$.», ответил «1»"]


async def test_account_delete_removes_card_mistakes(client, headers, engine):
    mid, _ = await one_mistake(client, headers)
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "7"})
    async with AsyncSessionLocal() as db:
        await db.delete(await db.scalar(select(User)))
        await db.commit()
    assert await rows(Mistake) == [] and await rows(PracticeAttempt) == []


async def test_journal_answers_do_not_count_as_practice(client, headers, engine):
    """Уроки сопоставляют квитанции тренажёра с попытками без занятия: ответ из журнала туда не попадает."""
    mid, _ = await one_mistake(client, headers)
    repeat = (await post(client, headers, f"{J}/{mid}/review"))["analog_card"]
    await post(client, headers, f"{J}/{mid}/answer", {"card_id": repeat["id"], "answer": "1"})
    last = max(await rows(PracticeAttempt), key=lambda a: a.created_at)
    assert last.session_id is None and last.session_block == "journal" and last.skill_id == TARGET
    assert uuid.UUID(mid)
